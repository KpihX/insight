/**
 * WhatsApp bridge for sapient-ai — adapted from the stock-ai bridge pattern.
 *
 * Responsibilities (single source of truth = environment / root .env):
 *  - persist Baileys auth state on a mounted volume (useMultiFileAuthState)
 *  - forward inbound text messages to the FastAPI webhook
 *  - expose a tiny HTTP surface: GET /health, GET /status, POST /send, POST /pair
 *  - request a pairing code non-interactively when WA_PHONE is provided
 *
 * The bridge owns the WhatsApp protocol. Nothing else in the stack imports
 * Baileys, so protocol changes stay inside this one adapter.
 */

import { createServer } from 'node:http';
import { mkdirSync } from 'node:fs';
import { resolve } from 'node:path';
import makeWASocket, {
  DisconnectReason,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import pino from 'pino';

const API_URL = (process.env.SAPIENT_API_URL || 'http://api:8000').replace(/\/$/, '');
const WEBHOOK =
  process.env.SAPIENT_WA_WEBHOOK || `${API_URL}${process.env.SAPIENT_WA_WEBHOOK_PATH || '/webhooks/whatsapp'}`;
const STATE_DIR = resolve(process.env.WA_AUTH_PATH || './wa-auth');
const PORT = Number(process.env.WA_BRIDGE_PORT || 3001);
const PHONE = (process.env.WA_PHONE || '').replace(/\D/g, '');

mkdirSync(STATE_DIR, { recursive: true });

let sock = null;
let status = 'disconnected';
let reconnectDelay = 1000;
let pairingRequested = false;
let lastError = '';
const seen = new Set();

function canonical(value) {
  return String(value || '')
    .split('@')[0]
    .split(':')[0]
    .replace(/\D/g, '');
}

async function resolvePhone(jid) {
  if (!jid) return '';
  if (jid.endsWith('@lid')) {
    try {
      const pn = await sock?.signalRepository?.lidMapping?.getPNForLID?.(jid);
      if (typeof pn === 'string' && pn.trim()) return canonical(pn);
    } catch {
      /* LID mapping is best-effort; keep the canonical LID below. */
    }
  }
  return canonical(jid);
}

async function requestPair(phone) {
  const target = String(phone || PHONE || '').replace(/\D/g, '');
  if (!target || !sock) throw new Error('WA_PHONE is required to request a pairing code');
  const code = await sock.requestPairingCode(target);
  const formatted = String(code).match(/.{1,4}/g)?.join('-') || code;
  status = 'pairing';
  console.log(`[wa-bridge] pairing code: ${formatted}`);
  return { success: true, phone: target, code: formatted };
}

async function start() {
  const { version } = await fetchLatestBaileysVersion();
  const { state, saveCreds } = await useMultiFileAuthState(STATE_DIR);
  sock = makeWASocket({
    version,
    auth: state,
    browser: ['Sapient-AI', 'Chrome', '22.04'],
    logger: pino({ level: 'silent' }),
  });
  sock.ev.on('creds.update', saveCreds);

  if (!sock.authState.creds.registered && PHONE && !pairingRequested) {
    pairingRequested = true;
    try {
      await requestPair(PHONE);
    } catch (error) {
      lastError = error.message;
      console.error(`[wa-bridge] pairing failed: ${lastError}`);
    }
  }

  sock.ev.on('connection.update', ({ connection, lastDisconnect }) => {
    if (connection === 'open') {
      status = 'connected';
      reconnectDelay = 1000;
      lastError = '';
      pairingRequested = false;
      console.log(`[wa-bridge] connected — forwarding to ${WEBHOOK}`);
    }
    if (connection === 'close') {
      const code = lastDisconnect?.error?.output?.statusCode;
      status = 'disconnected';
      if (code === DisconnectReason.loggedOut) {
        lastError = 'logged out; reset the auth state volume and pair again';
        console.error(`[wa-bridge] ${lastError}`);
        return;
      }
      lastError = String(lastDisconnect?.error?.message || 'connection closed');
      setTimeout(start, reconnectDelay);
      reconnectDelay = Math.min(reconnectDelay * 2, 30000);
    }
  });

  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    if (type !== 'notify' || !sock) return;
    for (const message of messages) {
      if (!message.message || message.key.fromMe) continue;
      const id = message.key.id;
      if (!id || seen.has(id)) continue;
      seen.add(id);
      const body =
        message.message.conversation ??
        message.message.extendedTextMessage?.text ??
        null;
      if (!body) continue;
      const from = await resolvePhone(message.key.remoteJidAlt || message.key.remoteJid);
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
      };
      try {
        const response = await fetch(WEBHOOK, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        console.log(`[wa-bridge] forwarded ${id}: HTTP ${response.status}`);
      } catch (error) {
        console.error(`[wa-bridge] forward failed: ${error.message}`);
      }
    }
  });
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
  try {
    if (req.method === 'GET' && path === '/health') {
      // Liveness, not pairing state: an unpaired bridge is still healthy.
      return json(res, 200, { status: 'ok', connection: status, paired: status === 'connected', lastError });
    }
    if (req.method === 'GET' && path === '/status') {
      return json(res, 200, { status, webhook: WEBHOOK, stateDir: STATE_DIR, lastError });
    }
    if (req.method === 'POST' && path === '/pair') {
      const body = await readBody(req);
      return json(res, 200, await requestPair(body.phone));
    }
    if (req.method === 'POST' && path === '/send') {
      const body = await readBody(req);
      if (!body.jid || !body.text) return json(res, 400, { success: false, error: 'jid and text required' });
      if (!sock || status !== 'connected') return json(res, 503, { success: false, error: 'not connected' });
      await sock.sendMessage(body.jid, { text: String(body.text) });
      return json(res, 200, { success: true, jid: body.jid });
    }
    return json(res, 404, { error: 'not found' });
  } catch (error) {
    return json(res, 500, { success: false, error: error.message });
  }
}).listen(PORT, '0.0.0.0', () => {
  console.log(`[wa-bridge] HTTP surface on :${PORT}, webhook ${WEBHOOK}`);
});

process.on('uncaughtException', (error) => console.error('[wa-bridge] uncaught:', error));
process.on('unhandledRejection', (reason) => console.error('[wa-bridge] rejection:', reason));

start().catch((error) => {
  lastError = error.message;
  console.error(`[wa-bridge] startup failed: ${lastError}`);
  setTimeout(start, reconnectDelay);
});
