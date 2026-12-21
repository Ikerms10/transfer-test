#!/usr/bin/env node
'use strict';
// Claude Code hook -> office event. Reads the hook JSON on stdin, posts one event to the running office, never blocks:
// 1 s timeout, every error swallowed, always exit 0. Does nothing when the office is not running.
const fs = require('fs');
const path = require('path');
const http = require('http');

const done = () => process.exit(0);
setTimeout(done, 1500).unref();
let rt;
try { rt = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '.runtime', 'office.json'), 'utf8')); } catch { done(); }
let raw = '';
process.stdin.on('data', (c) => { raw += c; if (raw.length > 1e6) done(); });
process.stdin.on('end', () => {
  try {
    const ev = require('../lib/roles').hookToEvent(JSON.parse(raw));
    if (!ev) return done();
    const body = JSON.stringify(ev);
    const req = http.request({ host: '127.0.0.1', port: rt.port, path: '/event', method: 'POST', timeout: 1000,
      headers: { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body), 'X-Office-Token': rt.token,
        Host: `localhost:${rt.port}` } }, (res) => { res.resume(); res.on('end', done); });
    req.on('error', done); req.on('timeout', () => { req.destroy(); done(); });
    req.end(body);
  } catch { done(); }
});
