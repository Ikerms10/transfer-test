#!/usr/bin/env node
'use strict';
// Company AI Office — local server. Node built-ins only (http, fs, path, child_process, crypto); the page itself is
// bundled at build time (npm run build).
//   npm start            -> builds if needed, then http://localhost:3000
// Security: listens on 127.0.0.1 only; every POST needs the per-start token the page receives (and the hook reads
// from .runtime/office.json); Host and Origin are checked (no DNS rebinding, no cross-site posts); Claude runs on
// the user's own login at the permission level picked in the chat (read by default), capped by OFFICE_MAX_LEVEL;
// everything shown passes the engine's confidential filter.
const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { spawn, execFile } = require('child_process');

const { roster, STATUSES } = require('./lib/roles');
const { clean, cleanDeep, selftest } = require('./lib/redact');
const stats = require('./lib/stats');
const claude = require('./lib/claude');
const feedLib = require('./lib/feed');

const HERE = __dirname;
const REPO = path.resolve(HERE, '..');
const PUBLIC = path.join(HERE, 'public');
const RUNTIME = path.join(HERE, '.runtime');

function config(env = process.env) {
  return {
    host: env.OFFICE_HOST || '127.0.0.1',
    port: Number(env.OFFICE_PORT || env.PORT || 3000),
    claudeBin: env.CLAUDE_BIN || 'claude',
    allowWrite: env.OFFICE_ALLOW_WRITE === '1',
    maxLevel: claude.levelOf(env.OFFICE_MAX_LEVEL || (env.OFFICE_ALLOW_WRITE === '1' ? 'edit' : 'push')),
    brain: env.OFFICE_NO_BRAIN !== '1',
    chatTimeoutMs: Number(env.OFFICE_CHAT_TIMEOUT_MS || 10 * 60 * 1000),
    maxChats: Number(env.OFFICE_MAX_CHATS || 2),
    writeRuntime: env.OFFICE_NO_RUNTIME !== '1',
  };
}

const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json', '.png': 'image/png', '.svg': 'image/svg+xml', '.txt': 'text/plain; charset=utf-8', '.ico': 'image/x-icon',
  '.glb': 'model/gltf-binary', '.map': 'application/json', '.jpg': 'image/jpeg', '.woff2': 'font/woff2' };
const ALLOWED_HOST = /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$|^[a-z0-9-]+-\d+\.app\.github\.dev$|^[a-z0-9-]+-\d+\.preview\.app\.github\.dev$/i;

function createOffice(cfgIn = {}) {
  const cfg = { ...config(), ...cfgIn };
  const token = crypto.randomBytes(24).toString('hex');
  const R = roster();
  const agents = Object.fromEntries(R.agents.map((a) => [a.id, { ...a, state: 'idle', task: '', updated: null }]));
  const events = [];
  const clients = new Set();
  const SESS_FILE = path.join(RUNTIME, 'sessions.json');
  let sessions = {};            // agent id -> Claude session id (kept across restarts)
  if (cfg.writeRuntime) { try { sessions = JSON.parse(fs.readFileSync(SESS_FILE, 'utf8')) || {}; } catch { /* first start */ } }
  function saveSessions() { if (cfg.writeRuntime) { try { fs.mkdirSync(RUNTIME, { recursive: true }); fs.writeFileSync(SESS_FILE, JSON.stringify(sessions), { mode: 0o600 }); } catch { /* best effort */ } } }
  const running = new Map();    // pid -> {child, agent}
  const recentFiles = [];
  let figures = stats.collect();
  const filterOk = selftest().ok;
  if (!filterOk) throw new Error('confidential filter self-test failed: refusing to start');

  function emit(e) {
    const ev = cleanDeep({ id: crypto.randomUUID(), at: new Date().toISOString(), ...e });
    events.push(ev);
    while (events.length > 100) events.shift();
    const a = agents[ev.agent];
    if (a) { a.state = ev.status; a.task = ev.message || ''; a.updated = ev.at; }
    for (const f of ev.files || []) {
      const rel = path.isAbsolute(f) ? path.relative(REPO, f) : f;
      if (!rel.startsWith('..')) { recentFiles.unshift({ file: clean(rel), agent: ev.agent, at: ev.at }); }
    }
    recentFiles.splice(20);
    const line = `data: ${JSON.stringify(ev)}\n\n`;
    for (const res of clients) res.write(line);
    return ev;
  }
  function emitChat(msg) {   // live chat steps (text, tool calls) for the chat panel, filtered like everything else
    const line = `event: chat\ndata: ${JSON.stringify(cleanDeep(msg))}\n\n`;
    for (const res of clients) res.write(line);
  }

  function gitStatus() {
    return new Promise((resolve) => {
      execFile('git', ['-C', REPO, 'status', '--short'], { timeout: 5000 }, (err, out) => {
        resolve(err ? 'git status unavailable' : clean(out.split('\n').slice(0, 40).join('\n')));
      });
    });
  }

  function send(res, code, body, headers = {}) {
    const json = typeof body !== 'string';
    res.writeHead(code, { 'Content-Type': json ? 'application/json' : 'text/plain; charset=utf-8',
      'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', ...headers });
    res.end(json ? JSON.stringify(body) : body);
  }

  function readBody(req, limit = 64 * 1024) {
    return new Promise((resolve, reject) => {
      let n = 0; const chunks = [];
      req.on('data', (c) => { n += c.length; if (n > limit) { reject(new Error('too large')); req.destroy(); } else chunks.push(c); });
      req.on('end', () => { try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}')); } catch { reject(new Error('bad json')); } });
      req.on('error', reject);
    });
  }

  function guard(req) {
    const host = req.headers.host || '';
    if (!ALLOWED_HOST.test(host)) return 'host not allowed';
    if (req.method === 'POST') {
      const origin = req.headers.origin;
      if (origin) {
        let oh = '';
        try { oh = new URL(origin).host; } catch { return 'bad origin'; }
        if (oh !== host && !ALLOWED_HOST.test(oh)) return 'cross-site request refused';
      }
      const t = req.headers['x-office-token'] || '';
      if (t.length !== token.length || !crypto.timingSafeEqual(Buffer.from(t), Buffer.from(token))) return 'missing or wrong office token';
    }
    return null;
  }

  function serveStatic(req, res, urlPath) {
    let rel = decodeURIComponent(urlPath === '/' ? '/index.html' : urlPath);
    const file = path.normalize(path.join(PUBLIC, rel));
    if (!file.startsWith(PUBLIC + path.sep)) return send(res, 403, 'forbidden');
    fs.readFile(file, (err, data) => {
      if (err) return send(res, 404, 'not found');
      const ext = path.extname(file);
      const headers = { 'Content-Type': TYPES[ext] || 'application/octet-stream', 'X-Content-Type-Options': 'nosniff',
        'Cache-Control': 'no-cache', 'Referrer-Policy': 'no-referrer' };
      if (ext === '.html') {
        data = Buffer.from(String(data).replace('__OFFICE_TOKEN__', token));
        headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' data: blob:; frame-ancestors 'none'";
      }
      res.writeHead(200, headers);
      res.end(data);
    });
  }

  async function chat(body) {
    const agent = agents[body.agent || 'gm'];
    if (!agent) return [400, { error: 'unknown agent' }];
    if (!agent.chat || agent.status !== 'ACTIVE') {
      return [403, { error: `${agent.name} is NEXT: no engine module yet, so chat is off (it would only invent answers).` }];
    }
    const message = String(body.message || '').trim().slice(0, 8000);
    if (!message) return [400, { error: 'empty message' }];
    if (running.size >= cfg.maxChats) return [429, { error: 'Two tasks are already running. Wait or press Stop.' }];
    const level = claude.capLevel(body.level || (cfg.allowWrite ? 'edit' : 'read'), cfg.maxLevel);
    const clientId = /^[a-z0-9-]{6,40}$/i.test(body.clientId || '') ? body.clientId : null;
    const files = Array.isArray(body.files) ? body.files.filter((f) => typeof f === 'string' && /^office-ui\/\.runtime\/uploads\/[\w.-]+$/.test(f)).slice(0, 8) : [];
    const sessionId = body.newSession ? null : (/^[0-9a-f-]{36}$/i.test(body.sessionId || '') ? body.sessionId : sessions[agent.id]);
    const args = claude.buildArgs({ agent, message, stats: figures, sessionId, level, files, brain: cfg.brain });
    emit({ agent: agent.id, status: 'active', message: `Working on: ${message.slice(0, 120)}` });
    return new Promise((resolve) => {
      let out = '', err = '', buf = '';
      let child;
      try {
        child = spawn(cfg.claudeBin, args, { cwd: REPO, env: { ...process.env, EST_OFFICE_CHILD: '1', EST_OFFICE_LEVEL: level }, stdio: ['ignore', 'pipe', 'pipe'] });
      } catch (e) {
        emit({ agent: agent.id, status: 'error', message: 'Claude Code CLI not found' });
        return resolve([503, { error: 'Claude Code CLI not found. Install it and sign in (see office-ui/README.md).' }]);
      }
      running.set(child.pid, { child, agent: agent.id });
      const timer = setTimeout(() => child.kill('SIGTERM'), cfg.chatTimeoutMs);
      child.stdout.on('data', (c) => {
        out += c; if (out.length > 8e6) child.kill('SIGTERM');
        buf += c; const lines = buf.split('\n'); buf = lines.pop();
        for (const line of lines) {
          const steps = claude.streamStep(line); if (!steps || !steps.length) continue;
          for (const st of steps) if (st.kind === 'tool') emit({ agent: agent.id, status: 'active', message: st.summary.slice(0, 200) });
          emitChat({ clientId, agent: agent.id, steps });
        }
      });
      child.stderr.on('data', (c) => { err += c; if (err.length > 1e5) err = err.slice(-1e5); });
      child.on('error', () => {
        clearTimeout(timer); running.delete(child.pid);
        emit({ agent: agent.id, status: 'error', message: 'Claude Code CLI not found' });
        resolve([503, { error: 'Claude Code CLI not found. Install it and sign in (see office-ui/README.md).' }]);
      });
      child.on('close', (code, signal) => {
        clearTimeout(timer);
        const stoppedByUser = !running.has(child.pid);   // /stop removes it first and reports it
        running.delete(child.pid);
        if (signal) {
          if (!stoppedByUser) emit({ agent: agent.id, status: 'error', message: 'Timed out or cut off' });
          return resolve([499, { error: stoppedByUser ? 'Task stopped.' : 'Task timed out.' }]);
        }
        const r = claude.parseResult(out);
        if (!r.sessionId && code !== 0) {
          emit({ agent: agent.id, status: 'error', message: 'Claude Code failed' });
          const hint = /log ?in|auth|credential|api key/i.test(err + out) ? ' Run `claude` once in a terminal to sign in.' : '';
          return resolve([502, { error: clean('Claude Code failed: ' + (err || out).slice(-600)) + hint }]);
        }
        if (r.sessionId) { sessions[agent.id] = r.sessionId; saveSessions(); }
        const brief = clean(r.brief), full = clean(r.full);
        emit({ agent: agent.id, status: r.isError ? 'error' : 'done', message: brief });
        resolve([r.isError ? 502 : 200, { agent: agent.id, sessionId: r.sessionId, brief, full, level,
          resumeCommand: r.sessionId ? `claude --resume ${r.sessionId}` : null, readOnly: level === 'read' }]);
      });
    });
  }

  function upload(body) {
    const name = String(body.name || 'file').replace(/[^\w.-]+/g, '_').replace(/\.{2,}/g, '_').replace(/^[._]+/, '').slice(0, 80) || 'file';
    const data = Buffer.from(String(body.data || ''), 'base64');
    if (!data.length) return [400, { error: 'empty file' }];
    const dir = path.join(HERE, '.runtime', 'uploads');
    fs.mkdirSync(dir, { recursive: true });
    const fname = `${Date.now().toString(36)}-${name}`;
    fs.writeFileSync(path.join(dir, fname), data);
    return [200, { path: `office-ui/.runtime/uploads/${fname}`, bytes: data.length }];
  }

  function stop(body) {
    let n = 0;
    for (const [pid, r] of running) {
      if (body.agent && body.agent !== r.agent) continue;
      running.delete(pid);
      try { r.child.kill('SIGTERM'); n++; } catch { /* already gone */ }
      emit({ agent: r.agent, status: 'idle', message: 'Stopped by user' });
    }
    return { stopped: n };
  }

  async function handle(req, res) {
    const url = new URL(req.url, 'http://x');
    const bad = guard(req);
    if (bad) return send(res, 403, { error: bad });
    try {
      if (req.method === 'GET' && url.pathname === '/events') {
        res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-store', Connection: 'keep-alive' });
        res.write(': connected\n\n');
        for (const e of events) res.write(`data: ${JSON.stringify(e)}\n\n`);
        clients.add(res);
        const ping = setInterval(() => res.write(': ping\n\n'), 20000);
        req.on('close', () => { clearInterval(ping); clients.delete(res); });
        return;
      }
      if (req.method === 'GET' && url.pathname === '/state') {
        return send(res, 200, cleanDeep({
          agents: Object.values(agents).map(({ id, name, title, dept, status, chat: c, role, files, sign, cards, state, task, updated }) =>
            ({ id, name, title, dept, status, chat: c, role, files, sign, cards, state, task, updated })),
          departments: R.departments,
          sessions: { ...sessions },
          maxLevel: cfg.maxLevel,
          running: [...running.values()].map((r) => r.agent),
          recentFiles: recentFiles.slice(0, 20),
          git: await gitStatus(),
          stats: figures,
          readOnly: !cfg.allowWrite,
          claudeBin: path.basename(cfg.claudeBin),
        }));
      }
      if (req.method === 'GET' && ['/work', '/board', '/briefing', '/whoami'].includes(url.pathname)) {   // 2.5 engine feed
        return send(res, 200, cleanDeep(await feedLib.feed(url.pathname.slice(1))));
      }
      if (req.method === 'GET' && url.pathname === '/review') return send(res, 200, cleanDeep(await feedLib.reviewShow(url.searchParams.get('slug'))));
      if (req.method === 'GET' && url.pathname === '/review/picture') {
        const roots = await feedLib.py(['-c', 'import json, est_paths; print(json.dumps({"root": str(est_paths.projects_root())}))']);
        const f = roots.root && feedLib.reviewPicture(roots.root, url.searchParams.get('slug'), url.searchParams.get('name'));
        if (!f) return send(res, 404, 'not found');
        res.writeHead(200, { 'Content-Type': 'image/png', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' });
        return fs.createReadStream(f).pipe(res);
      }
      if (req.method === 'POST' && url.pathname === '/review') {
        const b = await readBody(req);
        const r = await feedLib.reviewApply(b.slug, b.decisions);
        if (r.status === 'SAVED') emit({ agent: 'estimating', status: 'done', message: `Roof review saved for ${b.slug}: ${(r.roofs || []).join(', ')}` });
        return send(res, r.status === 'SAVED' ? 200 : 400, cleanDeep(r));
      }
      if (req.method === 'GET' && url.pathname === '/stats') return send(res, 200, cleanDeep(figures));
      if (req.method === 'GET' && url.pathname === '/health') return send(res, 200, { ok: true });
      if (req.method === 'POST' && url.pathname === '/event') {
        const b = await readBody(req);
        if (!agents[b.agent]) return send(res, 400, { error: 'unknown agent' });
        if (!STATUSES.includes(b.status)) return send(res, 400, { error: 'unknown status' });
        if (b.target && !agents[b.target]) return send(res, 400, { error: 'unknown target' });
        const ev = emit({ agent: b.agent, status: b.status, target: b.target || null,
          message: String(b.message || '').slice(0, 500),
          files: Array.isArray(b.files) ? b.files.filter((f) => typeof f === 'string').slice(0, 20).map((f) => f.slice(0, 300)) : [] });
        return send(res, 200, { ok: true, id: ev.id });
      }
      if (req.method === 'POST' && url.pathname === '/chat') {
        const [code, body] = await chat(await readBody(req));
        return send(res, code, body);
      }
      if (req.method === 'POST' && url.pathname === '/stop') return send(res, 200, stop(await readBody(req)));
      if (req.method === 'POST' && url.pathname === '/upload') { const [c, b] = upload(await readBody(req, 12 * 1024 * 1024)); return send(res, c, b); }
      if (req.method === 'POST' && url.pathname === '/session/new') { const b = await readBody(req); if (agents[b.agent]) { delete sessions[b.agent]; saveSessions(); } return send(res, 200, { ok: true }); }
      if (req.method === 'POST' && url.pathname === '/stats/refresh') { figures = stats.collect(); return send(res, 200, cleanDeep(figures)); }
      if (req.method === 'GET') return serveStatic(req, res, url.pathname);
      return send(res, 405, { error: 'method not allowed' });
    } catch (e) {
      return send(res, 400, { error: e.message });
    }
  }

  const server = http.createServer((req, res) => { handle(req, res); });

  function listen() {
    return new Promise((resolve) => server.listen(cfg.port, cfg.host, () => {
      const addr = server.address();
      if (cfg.writeRuntime) {
        fs.mkdirSync(RUNTIME, { recursive: true });
        fs.writeFileSync(path.join(RUNTIME, 'office.json'), JSON.stringify({ port: addr.port, token, pid: process.pid }), { mode: 0o600 });
      }
      resolve(addr);
    }));
  }

  function close() {
    stop({});
    for (const c of clients) c.end();
    if (cfg.writeRuntime) { try { fs.unlinkSync(path.join(RUNTIME, 'office.json')); } catch { /* fine */ } }
    return new Promise((r) => server.close(() => r()));
  }

  return { server, listen, close, emit, token, cfg, agents };
}

module.exports = { createOffice, config, ALLOWED_HOST };

if (require.main === module) {
  const office = createOffice();
  office.listen().then((a) => {
    console.log(`Company AI Office: http://localhost:${a.port}  (bound to ${a.address} only; chat on your Claude login, read-only by default, up to "${office.cfg.maxLevel}" when you switch it in the chat)`);
  });
  const bye = () => office.close().then(() => process.exit(0));
  process.on('SIGINT', bye);
  process.on('SIGTERM', bye);
}
