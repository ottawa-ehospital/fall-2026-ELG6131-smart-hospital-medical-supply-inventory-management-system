// Audit log: one JSON line per event in backend/data/audit.jsonl.
// Records who asked what and when, whether patient records were looked up
// (and which), whether the crisis check fired, and which sources were cited.

import { appendFile, mkdir, readFile } from 'fs/promises';
import path from 'path';

const DATA_DIR = path.resolve('data');
const AUDIT_FILE = path.join(DATA_DIR, 'audit.jsonl');

function shortText(value, max) {
  return typeof value === 'string' ? value.slice(0, max) : '';
}

// Never throws: logging must not break the chatbot.
export async function logAuditEvent(entry) {
  const record = { time: new Date().toISOString(), ...entry };
  try {
    await mkdir(DATA_DIR, { recursive: true });
    await appendFile(AUDIT_FILE, `${JSON.stringify(record)}\n`, 'utf8');
  } catch (error) {
    console.error('[Audit] Could not write audit log:', error?.message);
  }
}

// One question to the chatbot and what happened.
export function logQuestion({ user, mode, language, question, outcome, answer, dbQueries, usedKnowledgeBase, sources, scopeNote, responseId, error }) {
  return logAuditEvent({
    event: 'question',
    user: user || 'anonymous',
    mode: mode === 'voice' ? 'voice' : 'text',
    language: language === 'fr' ? 'fr' : 'en',
    question: shortText(question, 1000),
    outcome, // "answered" | "crisis" | "error"
    answer_preview: shortText(answer, 300),
    patient_lookups: Array.isArray(dbQueries) ? dbQueries : [],
    used_knowledge_base: Boolean(usedKnowledgeBase),
    sources: Array.isArray(sources) ? sources.slice(0, 10) : [],
    scope_note: Boolean(scopeNote),
    response_id: shortText(responseId, 100),
    ...(error ? { error: shortText(error, 300) } : {}),
  });
}

export function registerAuditRoutes(app, requireAuth) {
  // Latest entries first.
  app.get('/audit', requireAuth, async (req, res) => {
    const limit = Math.min(parseInt(req.query.limit, 10) || 100, 500);
    let raw = '';
    try {
      raw = await readFile(AUDIT_FILE, 'utf8');
    } catch {
      return res.json({ entries: [] });
    }
    const entries = [];
    for (const line of raw.split('\n')) {
      if (!line.trim()) continue;
      try {
        entries.push(JSON.parse(line));
      } catch {
        // Skip a damaged line.
      }
    }
    res.json({ entries: entries.reverse().slice(0, limit) });
  });
}
