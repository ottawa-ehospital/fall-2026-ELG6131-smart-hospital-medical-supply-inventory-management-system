// Clinician feedback: thumbs up / down on each answer.
// Each click is appended as one JSON line to backend/data/feedback.jsonl.
// We cannot write to the course database (it is read-only and shared), so feedback
// is kept in a local file. If a clinician changes their rating, the latest one counts.

import { appendFile, mkdir, readFile } from 'fs/promises';
import path from 'path';

const DATA_DIR = path.resolve('data');
const FEEDBACK_FILE = path.join(DATA_DIR, 'feedback.jsonl');

function shortText(value, max) {
  return typeof value === 'string' ? value.slice(0, max) : '';
}

async function readFeedback() {
  let raw = '';
  try {
    raw = await readFile(FEEDBACK_FILE, 'utf8');
  } catch {
    return [];
  }
  const latest = new Map();
  for (const line of raw.split('\n')) {
    if (!line.trim()) continue;
    try {
      const record = JSON.parse(line);
      // Keep only the latest rating for each answer.
      latest.set(record.feedback_id || `${record.time}-${Math.random()}`, record);
    } catch {
      // Skip a damaged line.
    }
  }
  return [...latest.values()];
}

export function registerFeedbackRoutes(app, requireAuth) {
  app.post('/feedback', requireAuth, async (req, res) => {
    const rating = req.body?.rating;
    if (rating !== 'up' && rating !== 'down') {
      return res.status(400).json({ error: 'rating must be "up" or "down".' });
    }
    const record = {
      time: new Date().toISOString(),
      feedback_id: shortText(req.body?.feedback_id, 100),
      rating,
      mode: req.body?.mode === 'voice' ? 'voice' : 'text',
      language: req.body?.language === 'fr' ? 'fr' : 'en',
      question: shortText(req.body?.question, 1000),
      answer: shortText(req.body?.answer, 2000),
      sources: Array.isArray(req.body?.sources)
        ? req.body.sources.slice(0, 10).map((s) => shortText(s, 300))
        : [],
      response_id: shortText(req.body?.response_id, 100),
      user: req.user || 'anonymous',
    };
    try {
      await mkdir(DATA_DIR, { recursive: true });
      await appendFile(FEEDBACK_FILE, `${JSON.stringify(record)}\n`, 'utf8');
      console.log(`[Feedback] ${rating} (${record.mode}, ${record.language})`);
      res.json({ ok: true });
    } catch (error) {
      console.error('[Feedback] Could not save feedback:', error?.message);
      res.status(500).json({ error: 'Could not save feedback.' });
    }
  });

  // Totals for the summary page.
  app.get('/feedback/summary', requireAuth, async (_req, res) => {
    const records = await readFeedback();
    const count = (list, rating) => list.filter((r) => r.rating === rating).length;
    const group = (key) => {
      const out = {};
      for (const r of records) {
        const k = r[key] || 'unknown';
        out[k] = out[k] || { up: 0, down: 0 };
        out[k][r.rating] += 1;
      }
      return out;
    };
    const up = count(records, 'up');
    const down = count(records, 'down');
    const total = up + down;
    const recentDown = records
      .filter((r) => r.rating === 'down')
      .sort((a, b) => (a.time < b.time ? 1 : -1))
      .slice(0, 10)
      .map(({ time, question, answer, mode, language, sources }) => ({
        time,
        question,
        answer,
        mode,
        language,
        sources,
      }));
    res.json({
      total,
      up,
      down,
      satisfaction: total ? Math.round((up / total) * 100) : null,
      byMode: group('mode'),
      byLanguage: group('language'),
      recentDown,
    });
  });
}
