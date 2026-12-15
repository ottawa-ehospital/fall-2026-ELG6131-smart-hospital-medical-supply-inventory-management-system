// Simple sign-in for the course prototype.
//
// Accounts come from the APP_USERS line in backend/.env, for example:
//   APP_USERS=ziqi:choose-a-password,member1:another-password
// After signing in, the browser gets a random session token (valid for 8 hours)
// and sends it with every request. The backend refuses requests without one.
//
// This shows where access control sits in the design. It is not production
// security: a real deployment would use the hospital's identity system.

import { randomUUID, timingSafeEqual, createHash } from 'crypto';
import { logAuditEvent } from './audit.js';

const SESSION_HOURS = 8;
const sessions = new Map(); // token -> { username, expiresAt }

function loadUsers() {
  const users = new Map();
  for (const entry of (process.env.APP_USERS || '').split(',')) {
    const i = entry.indexOf(':');
    if (i <= 0) continue;
    const username = entry.slice(0, i).trim();
    const password = entry.slice(i + 1).trim();
    if (username && password) users.set(username.toLowerCase(), { username, password });
  }
  return users;
}

// Read lazily: server.js loads .env after the imports have run.
let USERS = null;
function users() {
  if (!USERS) {
    USERS = loadUsers();
    if (USERS.size === 0) {
      console.warn('[Auth] No APP_USERS in .env: sign-in is turned off and everyone is "anonymous".');
    } else {
      console.log(`[Auth] Sign-in is on (${USERS.size} account${USERS.size === 1 ? '' : 's'}).`);
    }
  }
  return USERS;
}

export function authEnabled() {
  return users().size > 0;
}

// Compare passwords without leaking timing information.
function samePassword(a, b) {
  const ha = createHash('sha256').update(String(a)).digest();
  const hb = createHash('sha256').update(String(b)).digest();
  return timingSafeEqual(ha, hb);
}

function readToken(req) {
  const header = req.headers.authorization || '';
  return header.startsWith('Bearer ') ? header.slice(7).trim() : '';
}

function currentUser(req) {
  if (!authEnabled()) return 'anonymous';
  const token = readToken(req);
  const session = token ? sessions.get(token) : null;
  if (!session) return null;
  if (session.expiresAt < Date.now()) {
    sessions.delete(token);
    return null;
  }
  return session.username;
}

// Middleware: only signed-in users get through; sets req.user.
export function requireAuth(req, res, next) {
  const user = currentUser(req);
  if (!user) return res.status(401).json({ error: 'Please sign in.' });
  req.user = user;
  next();
}

export function registerAuthRoutes(app) {
  app.get('/auth/me', (req, res) => {
    const user = currentUser(req);
    res.json({ authEnabled: authEnabled(), user: user || null });
  });

  app.post('/auth/login', (req, res) => {
    const username = typeof req.body?.username === 'string' ? req.body.username.trim() : '';
    const password = typeof req.body?.password === 'string' ? req.body.password : '';
    if (!authEnabled()) return res.json({ token: null, user: 'anonymous' });
    const account = users().get(username.toLowerCase());
    if (!account || !samePassword(password, account.password)) {
      logAuditEvent({ event: 'login_failed', user: username.slice(0, 100) || '(empty)' });
      return res.status(401).json({ error: 'Wrong username or password.' });
    }
    const token = randomUUID();
    sessions.set(token, { username: account.username, expiresAt: Date.now() + SESSION_HOURS * 3600 * 1000 });
    logAuditEvent({ event: 'login', user: account.username });
    res.json({ token, user: account.username });
  });

  app.post('/auth/logout', (req, res) => {
    const token = readToken(req);
    const session = token ? sessions.get(token) : null;
    if (session) {
      sessions.delete(token);
      logAuditEvent({ event: 'logout', user: session.username });
    }
    res.json({ ok: true });
  });
}
