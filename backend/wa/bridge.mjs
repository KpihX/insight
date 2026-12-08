/**
 * Multi-session WhatsApp bridge for sapient-ai.
 *
 * One Baileys socket per authenticated user. Each session keeps its own auth
 * directory under WA_AUTH_PATH/<safe_login>, publishes its own QR PNG data URL
 * and tags every inbound message with owner_login before forwarding it to the
 * configured n8n webhook. The HTTP surface is intentionally small so the
 * FastAPI service can proxy it behind bearer authentication.
 */

import { createServer } from 'node:http';
import { existsSync, mkdirSync, rmSync } from 'node:fs';
import { join, resolve } from 'node:path';
import makeWASocket, {
  DisconnectReason,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import QRCode from 'qrcode';
import pino from 'pino';

const API_URL = (process.env.SAPIENT_API_URL || 'http://api:8000').replace(/\/$/, '');
const WEBHOOK =
  process.env.SAPIENT_WA_WEBHOOK || `${API_URL}${process.env.SAPIENT_WA_WEBHOOK_PATH || '/webhooks/whatsapp'}`;
const STATE_DIR = resolve(process.env.WA_AUTH_PATH || './wa-auth');
const PORT = Number(process.env.WA_BRIDGE_PORT || 3001);
const PHONE = (process.env.WA_PHONE || '').replace(/\D/g, '');

mkdirSync(STATE_DIR, { recursive: true });

/** @type {Map<string, any>} */
const sessions = new Map();
let versionPromise = null;

function safeLogin(login) {
  const clean = String(login || 'admin')
    .replace(/[^A-Za-z0-9._-]/g, '_')
    .slice(0, 64);
  return clean || 'admin';
}

function stateFor(login) {
  const key = safeLogin(login);
  let state = sessions.get(key);
  if (!state) {
    state = {
      login: key,
      authDir: join(STATE_DIR, key),
      sock: null,
      status: 'disconnected',
      phone: '',
      qr: null,
      qrReady: false,
      lastError: '',
      seen: new Set(),
      starting: false,
      stopped: false,
      reconnectDelay: 1000,
      reconnectTimer: null,
    };
    sessions.set(key, state);
  }
  return state;
}

function snapshot(state) {
  const status = ['connected', 'qr_pending'].includes(state.status) ? state.status : 'disconnected';
  return {
    login: state.login,
    status,
    phone: state.phone || '',
    qr_ready: status === 'qr_pending' && Boolean(state.qr),
    lastError: state.lastError || '',
  };
}

function canonical(value) {
  return String(value || '')
    .split('@')[0]
    .split(':')[0]
    .replace(/\D/g, '');
}

async function resolvePhone(state, jid) {
  if (!jid) return '';
  if (jid.endsWith('@lid')) {
    try {
      const pn = await state.sock?.signalRepository?.lidMapping?.getPNForLID?.(jid);
      if (typeof pn === 'string' && pn.trim()) return canonical(pn);
    } catch {
      /* LID mapping is best-effort. */
    }
  }
  return canonical(jid);
}

async function latestVersion() {
  if (!versionPromise) versionPromise = fetchLatestBaileysVersion();
  return versionPromise;
}

async function startSession(login) {
  const state = stateFor(login);
  if (state.starting || state.status === 'connected' || state.status === 'qr_pending') {
    return snapshot(state);
  }
  state.starting = true;
  state.stopped = false;
  state.status = 'qr_pending';
  state.lastError = '';
  mkdirSync(state.authDir, { recursive: true });

  try {
    const { version } = await latestVersion();
    const { state: auth, saveCreds } = await useMultiFileAuthState(state.authDir);
    const sock = makeWASocket({
      version,
      auth,
      browser: ['Sapient-AI', 'Chrome', '22.04'],
      logger: pino({ level: 'silent' }),
    });
    state.sock = sock;
    sock.ev.on('creds.update', saveCreds);

    sock.ev.on('connection.update', ({ connection, lastDisconnect, qr }) => {
      if (qr) {
        QRCode.toDataURL(qr, {
          errorCorrectionLevel: 'M',
          margin: 1,
          width: 320,
          color: { dark: '#1a1917', light: '#ffffff' },
        })
          .then((url) => {
            if (state.stopped) return;
            state.qr = url;
            state.qrReady = true;
            state.status = 'qr_pending';
            console.log(`[wa-bridge] QR ready for ${state.login}`);
          })
          .catch((error) => {
            state.lastError = error.message;
          });
      }

      if (connection === 'open') {
        state.status = 'connected';
        state.qr = null;
        state.qrReady = false;
        state.reconnectDelay = 1000;
        state.lastError = '';
        state.phone = canonical(sock.authState?.creds?.me?.id || '') || state.phone;
        console.log(`[wa-bridge] ${state.login} connected — forwarding to ${WEBHOOK}`);
      }

      if (connection === 'close') {
        const code = lastDisconnect?.error?.output?.statusCode;
        state.qr = null;
        state.qrReady = false;
        if (state.stopped) return;
        state.status = 'disconnected';
        if (code === DisconnectReason.loggedOut) {
          state.lastError = 'logged out; reconnect to generate a new QR code';
          rmSync(state.authDir, { recursive: true, force: true });
          return;
        }
        state.lastError = String(lastDisconnect?.error?.message || 'connection closed');
        clearTimeout(state.reconnectTimer);
        state.reconnectTimer = setTimeout(() => {
          state.reconnectDelay = Math.min(state.reconnectDelay * 2, 30000);
          startSession(state.login).catch((error) => {
            state.lastError = error.message;
          });
        }, state.reconnectDelay);
      }
    });

    sock.ev.on('messages.upsert', async ({ messages, type }) => {
      if (type !== 'notify' || state.stopped) return;
      for (const message of messages) {
        if (!message.message || message.key.fromMe) continue;
        const id = message.key.id;
        if (!id || state.seen.has(id)) continue;
        state.seen.add(id);
        const body =
          message.message.conversation ??
          message.message.extendedTextMessage?.text ??
          null;
        if (!body) continue;
        const from = await resolvePhone(state, message.key.remoteJidAlt || message.key.remoteJid);
        const groupId = String(message.key.remoteJid || '').includes('@g.us')
          ? message.key.remoteJid
          : null;
        const payload = {
          source: 'whatsapp',
          messageId: id,
          from,
          fromName: message.pushName || 'Unknown',
          groupId,
          body,
          timestamp: Number(message.messageTimestamp || Math.floor(Date.now() / 1000)),
          type: 'text',
          owner_login: state.login,
        };
        try {
          const response = await fetch(WEBHOOK, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });
          console.log(`[wa-bridge] ${state.login} forwarded ${id}: HTTP ${response.status}`);
        } catch (error) {
          console.error(`[wa-bridge] ${state.login} forward failed: ${error.message}`);
        }
      }
    });
  } catch (error) {
    state.status = 'disconnected';
    state.lastError = error.message;
    throw error;
  } finally {
    state.starting = false;
  }
  return snapshot(state);
}

async function disconnectSession(login) {
  const state = stateFor(login);
  state.stopped = true;
  clearTimeout(state.reconnectTimer);
  const sock = state.sock;
  state.sock = null;
  if (sock) {
    try {
      // Never let a stalled logout block the HTTP request.
      await Promise.race([
        sock.logout(),
        new Promise((_, reject) => setTimeout(() => reject(new Error('logout timeout')), 5000)),
      ]);
    } catch {
      /* Already logged out or stalled: clearing the directory is enough. */
    }
    try {
      sock.end();
    } catch {
      /* Ignore teardown errors. */
    }
  }
  rmSync(state.authDir, { recursive: true, force: true });
  state.status = 'disconnected';
  state.phone = '';
  state.qr = null;
  state.qrReady = false;
  state.seen.clear();
  state.lastError = '';
  return snapshot(state);
}

async function requestPair(login, phone) {
  const state = stateFor(login);
  if (!state.sock) throw new Error('Connect the session first');
  const target = String(phone || PHONE || '').replace(/\D/g, '');
  if (!target) throw new Error('Phone number is required to request a pairing code');
  const code = await state.sock.requestPairingCode(target);
  const formatted = String(code).match(/.{1,4}/g)?.join('-') || code;
  console.log(`[wa-bridge] ${state.login} pairing code: ${formatted}`);
  return { success: true, phone: target, code: formatted };
}

async function sendMessage(login, jid, text) {
  const state = stateFor(login);
  if (!state.sock || state.status !== 'connected') {
    throw new Error('WhatsApp session is not connected');
  }
  await state.sock.sendMessage(jid, { text: String(text) });
  return { success: true, jid, owner_login: state.login };
}

function readBody(req) {
  return new Promise((resolveBody, reject) => {
    let raw = '';
    req.on('data', (chunk) => {
      raw += chunk;
      if (raw.length > 1e6) reject(new Error('payload too large'));
    });
    req.on('end', () => {
      try {
        resolveBody(raw ? JSON.parse(raw) : {});
      } catch (error) {
        reject(error);
      }
    });
  });
}

function json(res, status, body) {
  res.writeHead(status, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(body));
}

createServer(async (req, res) => {
  const path = (req.url || '').split('?')[0];
  const method = req.method || 'GET';
  try {
    // Liveness, not pairing state: an unpaired bridge is still healthy.
    if (method === 'GET' && path === '/health') {
      const connected = Array.from(sessions.values()).filter((s) => s.status === 'connected').length;
      return json(res, 200, {
        status: 'ok',
        sessions: sessions.size,
        connected,
        lastError: Array.from(sessions.values()).map((s) => s.lastError).filter(Boolean).join('; '),
      });
    }

    const match = path.match(/^\/sessions\/([^/]+)\/(status|connect|qr|disconnect|send|pair)$/);
    if (match) {
      const login = decodeURIComponent(match[1]);
      const action = match[2];
      if (action === 'status' && method === 'GET') return json(res, 200, snapshot(stateFor(login)));
      if (action === 'connect' && method === 'POST') {
        return json(res, 200, await startSession(login));
      }
      if (action === 'qr' && method === 'GET') {
        const state = stateFor(login);
        return json(res, 200, { qr: state.qr || null });
      }
      if (action === 'disconnect' && method === 'POST') {
        return json(res, 200, await disconnectSession(login));
      }
      if (action === 'pair' && method === 'POST') {
        const body = await readBody(req);
        return json(res, 200, await requestPair(login, body.phone));
      }
      if (action === 'send' && method === 'POST') {
        const body = await readBody(req);
        if (!body.jid || !body.text) {
          return json(res, 400, { success: false, error: 'jid and text required' });
        }
        return json(res, 200, await sendMessage(login, body.jid, body.text));
      }
      return json(res, 405, { error: 'method not allowed' });
    }

    // Backwards-compatible single-session aliases (the bootstrap admin).
    if (method === 'GET' && path === '/status') {
      const state = stateFor('admin');
      return json(res, 200, { ...snapshot(state), webhook: WEBHOOK, stateDir: state.authDir });
    }
    if (method === 'POST' && path === '/pair') {
      const body = await readBody(req);
      await startSession('admin');
      return json(res, 200, await requestPair('admin', body.phone));
    }
    if (method === 'POST' && path === '/send') {
      const body = await readBody(req);
      if (!body.jid || !body.text) return json(res, 400, { success: false, error: 'jid and text required' });
      return json(res, 200, await sendMessage('admin', body.jid, body.text));
    }
    return json(res, 404, { error: 'not found' });
  } catch (error) {
    return json(res, 500, { success: false, error: error.message });
  }
}).listen(PORT, '0.0.0.0', () => {
  console.log(`[wa-bridge] multi-session surface on :${PORT}, webhook ${WEBHOOK}`);
});

process.on('uncaughtException', (error) => console.error('[wa-bridge] uncaught:', error));
process.on('unhandledRejection', (reason) => console.error('[wa-bridge] rejection:', reason));

// Optional legacy auto-pair for local development only.
if (PHONE && existsSync(STATE_DIR)) {
  startSession('admin').catch((error) => {
    console.error(`[wa-bridge] startup failed: ${error.message}`);
  });
}
