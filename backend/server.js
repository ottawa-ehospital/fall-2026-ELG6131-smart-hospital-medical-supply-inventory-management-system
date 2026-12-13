import { createServer } from 'http';
import path from 'path';
import express from 'express';
import dotenv from 'dotenv';
import OpenAI from 'openai';
import cors from 'cors';

import { RealtimeRelay } from './lib/relay.js';
import { syncVectorStore } from './lib/file-sync.js';
import { databaseTools, runDatabaseTool } from './lib/database-tools.js';
import { isCrisisMessage, CRISIS_RESPONSE, CRISIS_RESPONSE_FR } from './lib/safety.js';
import { readFileSync } from 'fs';
import { randomUUID } from 'crypto';
import { Readable } from 'stream';
import { registerFeedbackRoutes } from './lib/feedback.js';
import { requireAuth, registerAuthRoutes } from './lib/auth.js';
import { logQuestion, registerAuditRoutes } from './lib/audit.js';
import { registerPatientSummaryRoute } from './lib/patient-summary.js';

// Evidence ID -> title/year, so citations show the paper instead of a raw file name.
let SOURCE_MAP = {};
try {
  SOURCE_MAP = JSON.parse(readFileSync(new URL('./lib/sources-map.json', import.meta.url), 'utf8'));
} catch {
  console.warn('[Sources] lib/sources-map.json not found; citations will show file names.');
}

function lookupSource(filename) {
  const match = /^(E\d{3})/i.exec(filename || '');
  const info = match ? SOURCE_MAP[match[1].toUpperCase()] : null;
  if (!info) return { label: filename, url: null };
  return { label: `${match[1].toUpperCase()}: ${info.title} (${info.year})`, url: info.url || null };
}


dotenv.config({ override: true });

const OPENAI_API_KEY = process.env.OPENAI_API_KEY;
const OPENAI_RESPONSES_MODEL = process.env.OPENAI_RESPONSES_MODEL || 'gpt-4.1';
const OPENAI_VECTOR_STORE_ID = process.env.OPENAI_VECTOR_STORE_ID;
const OPENAI_FILES_DIRECTORY = process.env.OPENAI_FILES_DIRECTORY || path.resolve('files');
const ENABLE_VECTOR_STORE_SYNC = (process.env.ENABLE_VECTOR_STORE_SYNC || 'true').toLowerCase() !== 'false';
const MAX_TOOL_ROUNDS = 4;

// The knowledge base covers adults only. When a question is about children or
// adolescents, this note is always added to evidence answers (not left to the model).
const YOUNG_POPULATION =
  /\b(child|children|childhood|kids?|adolescen\w*|teen\w*|youth|pediatric\w*|paediatric\w*|young people|minors?|under[-\s]?18|enfants?|ados?|jeunes?|pédiatrique\w*|mineur\w*)(?![\wÀ-ÿ])/i;
const ADULT_SCOPE_NOTE = {
  en: 'Note: The evidence in our knowledge base comes from studies in adults and may not apply to children or adolescents.',
  fr: "Remarque : les données probantes de notre base de connaissances proviennent d'études menées chez des adultes et pourraient ne pas s'appliquer aux enfants ou aux adolescents.",
};

function usedKnowledgeBase(response) {
  return (response?.output || []).some((item) => item?.type === 'file_search_call');
}

if (!OPENAI_API_KEY) {
  console.error('Environment variable "OPENAI_API_KEY" is required.');
  process.exit(1);
}

const openai = new OpenAI({ apiKey: OPENAI_API_KEY });
const PORT = parseInt(process.env.PORT ?? '', 10) || 8080;
const CORS_ALLOW_ORIGINS = (process.env.CORS_ALLOW_ORIGINS || '*')
  .split(',')
  .map((origin) => origin.trim())
  .filter(Boolean);

const app = express();
app.use(
  cors({
    origin: CORS_ALLOW_ORIGINS.includes('*') ? '*' : CORS_ALLOW_ORIGINS,
    methods: ['GET', 'POST', 'OPTIONS'],
    allowedHeaders: ['Content-Type', 'Authorization'],
  })
);
app.use(express.json());

app.get('/health', (_req, res) => {
  res.json({ status: 'ok' });
});

// Sign-in (accounts from APP_USERS in .env) and the audit log.
registerAuthRoutes(app);
registerAuditRoutes(app, requireAuth);

// Text-to-speech: turns an answer into natural-sounding audio (MP3) with OpenAI's
// speech model. The voice page falls back to the browser's built-in voice if this fails.
const OPENAI_TTS_MODEL = process.env.OPENAI_TTS_MODEL || 'gpt-4o-mini-tts';
const OPENAI_TTS_VOICE = process.env.OPENAI_TTS_VOICE || 'coral';
const TTS_STYLE =
  'Speak in a calm, warm and professional tone, like a clinician explaining evidence to a colleague. Moderate pace. Speak in the language of the text (English or Canadian French).';

async function createSpeech(text) {
  try {
    return await openai.audio.speech.create({
      model: OPENAI_TTS_MODEL,
      voice: OPENAI_TTS_VOICE,
      input: text,
      instructions: TTS_STYLE,
      response_format: 'mp3',
    });
  } catch (err) {
    // Older speech model as a backup (it does not take style instructions).
    console.warn('[TTS] Primary model failed, trying tts-1:', err?.message);
    return openai.audio.speech.create({
      model: 'tts-1',
      voice: 'alloy',
      input: text,
      response_format: 'mp3',
    });
  }
}

// Send the audio to the browser piece by piece as OpenAI produces it,
// so playback can start before the whole answer has been turned into speech.
async function sendSpeech(speech, res) {
  res.set('Content-Type', 'audio/mpeg');
  res.set('Cache-Control', 'no-store');
  const body = speech.body;
  if (body && typeof body.pipe === 'function') {
    body.pipe(res);
  } else if (body && typeof body.getReader === 'function') {
    Readable.fromWeb(body).pipe(res);
  } else {
    res.send(Buffer.from(await speech.arrayBuffer()));
  }
}

function readTtsText(req) {
  return typeof req.body?.text === 'string' ? req.body.text.trim().slice(0, 4000) : '';
}

// Whole answer in one request (kept for simple use).
app.post('/tts', requireAuth, async (req, res) => {
  const text = readTtsText(req);
  if (!text) return res.status(400).json({ error: 'Property "text" is required.' });
  try {
    await sendSpeech(await createSpeech(text), res);
  } catch (error) {
    console.error('[TTS] Failed to create speech:', error?.message);
    if (!res.headersSent) res.status(500).json({ error: 'Text-to-speech failed' });
  }
});

// Streaming playback: the page first sends the text here and gets a short-lived ID,
// then plays /tts/stream/<id> directly. The text itself never goes in a URL.
const TTS_JOB_TTL_MS = 5 * 60 * 1000;
const ttsJobs = new Map();

app.post('/tts/prepare', requireAuth, (req, res) => {
  const text = readTtsText(req);
  if (!text) return res.status(400).json({ error: 'Property "text" is required.' });
  const now = Date.now();
  for (const [id, job] of ttsJobs) {
    if (now - job.createdAt > TTS_JOB_TTL_MS) ttsJobs.delete(id);
  }
  const id = randomUUID();
  ttsJobs.set(id, { text, createdAt: now });
  res.json({ id });
});

app.get('/tts/stream/:id', async (req, res) => {
  // Kept until it expires, in case the browser asks for the same audio twice.
  const job = ttsJobs.get(req.params.id);
  if (!job) return res.status(404).json({ error: 'Unknown or expired audio request.' });
  try {
    await sendSpeech(await createSpeech(job.text), res);
  } catch (error) {
    console.error('[TTS] Failed to stream speech:', error?.message);
    if (!res.headersSent) res.status(500).json({ error: 'Text-to-speech failed' });
  }
});

// Tools available to the model: the evidence knowledge base (file_search)
// plus read-only lookups in the existing eHospital database.
function buildTools() {
  const tools = [...databaseTools];
  if (OPENAI_VECTOR_STORE_ID) {
    tools.unshift({
      type: 'file_search',
      vector_store_ids: [OPENAI_VECTOR_STORE_ID],
    });
  }
  return tools;
}

// Clinician feedback (thumbs up / down) and its summary.
registerFeedbackRoutes(app, requireAuth);

// Evidence-linked patient summary: database record + knowledge-base evidence.
registerPatientSummaryRoute(app, {
  openai,
  model: OPENAI_RESPONSES_MODEL,
  vectorStoreId: OPENAI_VECTOR_STORE_ID,
  requireAuth,
  extractResponseText,
  extractSourceLinks,
});

app.post('/chatbot', requireAuth, async (req, res) => {
  const message = req.body?.message;
  const instructions = req.body?.instructions;
  const language = req.body?.language === 'fr' ? 'fr' : 'en';
  const mode = req.body?.mode === 'voice' ? 'voice' : 'text';
  const audit = { user: req.user, mode, language, question: message };
  // ID of the previous answer in this conversation, so follow-up questions keep context.
  const previousResponseId =
    typeof req.body?.previous_response_id === 'string' && req.body.previous_response_id.startsWith('resp_')
      ? req.body.previous_response_id
      : undefined;
  if (!message || typeof message !== 'string') {
    return res.status(400).json({ error: 'Property "message" is required.' });
  }

  // Safety net: crisis messages get a fixed response with crisis resources,
  // without depending on the model.
  if (isCrisisMessage(message)) {
    console.log('[Safety] Crisis message detected; returning crisis resources.');
    const crisisText = language === 'fr' ? CRISIS_RESPONSE_FR : CRISIS_RESPONSE;
    logQuestion({ ...audit, outcome: 'crisis', answer: crisisText });
    return res.json({ response: crisisText, sources: [], crisis: true });
  }

  const dbQueries = [];
  let kbUsed = false;
  try {
    const tools = buildTools();
    const firstRequest = {
      model: OPENAI_RESPONSES_MODEL,
      input: message,
      ...(instructions ? { instructions } : {}),
      tools,
    };
    let response;
    try {
      response = await openai.responses.create({
        ...firstRequest,
        ...(previousResponseId ? { previous_response_id: previousResponseId } : {}),
      });
    } catch (err) {
      // If the earlier conversation can no longer be found, answer without it.
      if (!previousResponseId) throw err;
      console.warn('[Memory] Previous response unavailable; continuing without context:', err?.message);
      response = await openai.responses.create(firstRequest);
    }

    // If the model asks for database lookups, run them and send the results back.
    for (let round = 0; round < MAX_TOOL_ROUNDS; round++) {
      kbUsed = kbUsed || usedKnowledgeBase(response);
      const calls = (response.output || []).filter((item) => item.type === 'function_call');
      if (!calls.length) break;

      const outputs = [];
      for (const call of calls) {
        console.log(`[Database] Tool call: ${call.name} ${call.arguments}`);
        let args = {};
        try {
          args = JSON.parse(call.arguments || '{}');
        } catch {
          args = { raw: String(call.arguments).slice(0, 200) };
        }
        dbQueries.push({ tool: call.name, args });
        const result = await runDatabaseTool(call.name, call.arguments);
        outputs.push({
          type: 'function_call_output',
          call_id: call.call_id,
          output: JSON.stringify(result),
        });
      }

      response = await openai.responses.create({
        model: OPENAI_RESPONSES_MODEL,
        previous_response_id: response.id,
        input: outputs,
        ...(instructions ? { instructions } : {}),
        tools,
      });
    }

    kbUsed = kbUsed || usedKnowledgeBase(response);
    let text = extractResponseText(response);
    const sourceLinks = extractSourceLinks(response);
    const needsScopeNote =
      YOUNG_POPULATION.test(message) && (kbUsed || sourceLinks.length > 0);
    if (needsScopeNote) {
      console.log('[Scope] Question about a younger population; adding adult-evidence note.');
      text = `${text}\n\n${ADULT_SCOPE_NOTE[language]}`;
    }
    logQuestion({
      ...audit,
      outcome: 'answered',
      answer: text,
      dbQueries,
      usedKnowledgeBase: kbUsed,
      sources: sourceLinks.map((s) => s.label),
      scopeNote: needsScopeNote,
      responseId: response.id,
    });
    res.json({
      response: text,
      scope_note: needsScopeNote,
      sources: sourceLinks.map((s) => s.label),
      source_links: sourceLinks,
      response_id: response.id,
      vector_store_id: OPENAI_VECTOR_STORE_ID ?? null,
    });
  } catch (error) {
    console.error('Error handling /chatbot request:', error);
    const errorMessage = error?.message || 'Failed to process request';
    logQuestion({ ...audit, outcome: 'error', dbQueries, usedKnowledgeBase: kbUsed, error: errorMessage });
    res.status(500).json({ error: errorMessage });
  }
});

const server = createServer(app);

const relay = new RealtimeRelay(OPENAI_API_KEY);
relay.listen(server);

server.listen(PORT, async () => {
  console.log(`HTTP/WS server listening on http://localhost:${PORT}`);

  if (!ENABLE_VECTOR_STORE_SYNC) {
    console.log('[FileSync] Skipping vector store sync (ENABLE_VECTOR_STORE_SYNC=false)');
    return;
  }

  try {
    const updatedStoreId = await syncVectorStore({
      openai,
      vectorStoreId: OPENAI_VECTOR_STORE_ID,
      sourceDirectory: OPENAI_FILES_DIRECTORY,
    });

    if (!OPENAI_VECTOR_STORE_ID && updatedStoreId) {
      console.log(`[FileSync] Using vector store ${updatedStoreId}. Set OPENAI_VECTOR_STORE_ID to reuse.`);
    }
  } catch (err) {
    console.error('[FileSync] Failed to sync vector store:', err);
  }
});

// Collect the knowledge-base sources the answer cited, with a link to the original paper.
function extractSourceLinks(response) {
  const byLabel = new Map();
  for (const item of response?.output || []) {
    if (item?.type !== 'message') continue;
    for (const content of item.content || []) {
      for (const annotation of content?.annotations || []) {
        if (annotation?.type === 'file_citation' && annotation.filename) {
          const source = lookupSource(annotation.filename);
          if (!byLabel.has(source.label)) byLabel.set(source.label, source);
        }
      }
    }
  }
  return [...byLabel.values()];
}

function extractResponseText(response) {
  if (!response) {
    throw new Error('Empty response from OpenAI');
  }

  if (typeof response.output_text === 'string' && response.output_text.trim()) {
    return response.output_text.trim();
  }

  const outputs = Array.isArray(response.output) ? response.output : [];
  for (const item of outputs) {
    if (item?.type === 'output_text') {
      if (typeof item.text === 'string' && item.text.trim()) {
        return item.text.trim();
      }
      if (item.text && typeof item.text.value === 'string' && item.text.value.trim()) {
        return item.text.value.trim();
      }
    }

    if (item?.type === 'message') {
      const contentItems = Array.isArray(item.content) ? item.content : [];
      for (const content of contentItems) {
        if (content?.type === 'output_text') {
          const value = content.text?.value ?? content.text;
          if (typeof value === 'string' && value.trim()) {
            return value.trim();
          }
        }
      }
    }
  }

  throw new Error('No text output returned from OpenAI response');
}
