'use strict';
const test = require('node:test');
const assert = require('node:assert');
const path = require('path');
const fs = require('fs');
const http = require('http');
const { spawnSync } = require('child_process');
const { createOffice } = require('../server');
const { redact, selftest, load } = require('../lib/redact');
const { hookToEvent, inferRole, roster } = require('../lib/roles');
const claude = require('../lib/claude');
const crypto = require('crypto');

const FAKE = path.join(__dirname, 'fixtures', 'fake-claude.js');

function req(port, method, p, body, headers = {}) {
  return new Promise((resolve, reject) => {
    const data = body === undefined ? null : JSON.stringify(body);
    const r = http.request({ host: '127.0.0.1', port, path: p, method,
      headers: { Host: `localhost:${port}`, ...(data ? { 'Content-Type': 'application/json' } : {}), ...headers } }, (res) => {
      let s = ''; res.on('data', (c) => { s += c; }); res.on('end', () => {
        let j = null; try { j = JSON.parse(s); } catch { /* text */ }
        resolve({ status: res.statusCode, body: j, text: s, headers: res.headers });
      });
    });
    r.on('error', reject); if (data) r.write(data); r.end();
  });
}

async function withOffice(cfg, fn) {
  const o = createOffice({ port: 0, claudeBin: FAKE, writeRuntime: false, ...cfg });
  const { port } = await o.listen();
  try { await fn(o, port); } finally { await o.close(); }
}

// A planted confidential amount, found the same way as confidential_gate.selftest (never written in the repo).
function plantedAmount() {
  const c = load();
  for (let k = 100000; k < 1000000; k += 500) {
    if (c.fps.has(crypto.createHash('sha256').update(c.salt + k.toFixed(2)).digest('hex').slice(0, 24))) return `$${k.toLocaleString('en-US')}`;
  }
  return null;
}

test('roster: 14 agents, 12 ACTIVE with chat, 2 NEXT with chat off, engine files exist', () => {
  const R = roster();
  assert.strictEqual(R.agents.length, 14);
  const next = R.agents.filter((a) => a.status === 'NEXT').map((a) => a.id).sort();
  assert.deepStrictEqual(next, ['safety', 'warranty']);
  for (const a of R.agents) {
    assert.strictEqual(a.chat, a.status === 'ACTIVE', a.id);
    for (const f of a.files) assert.ok(fs.existsSync(path.join(__dirname, '..', '..', f)), `${a.id}: ${f} missing`);
  }
});

test('confidential filter: reads the engine list, masks a planted amount, keeps the released bid price', () => {
  assert.ok(selftest().ok);
  const p = plantedAmount();
  assert.ok(p, 'a fingerprinted amount exists');
  const r = redact(`bid ${p}.00 and ${p}`);
  assert.strictEqual(r.hits, 2);
  assert.ok(!r.text.includes(p));
});

test('no file of the office contains a confidential amount or wording', () => {
  const root = path.join(__dirname, '..');
  const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(d, e.name);
    if (e.isDirectory()) return ['.runtime', 'node_modules', 'vendor'].includes(e.name) ? [] : walk(p);
    return /\.(js|json|html|css|md|sh)$/.test(e.name) ? [p] : [];
  });
  for (const f of [...walk(root), path.join(root, '..', '.claude', 'settings.json'), path.join(root, '..', '.claude', 'hooks', 'notify-office.sh')]) {
    assert.strictEqual(redact(fs.readFileSync(f, 'utf8')).hits, 0, f);
  }
});

test('server: localhost only, token on every POST, host and origin checks', async () => {
  await withOffice({}, async (o, port) => {
    assert.strictEqual(o.server.address().address, '127.0.0.1');
    const page = await req(port, 'GET', '/');
    assert.strictEqual(page.status, 200);
    assert.ok(page.text.includes(o.token) && !page.text.includes('__OFFICE_TOKEN__'));
    assert.match(page.headers['content-security-policy'], /default-src 'self'/);
    assert.strictEqual((await req(port, 'POST', '/event', { agent: 'gm', status: 'active' })).status, 403);
    assert.strictEqual((await req(port, 'GET', '/state', undefined, { Host: 'evil.example:3000' })).status, 403);
    assert.strictEqual((await req(port, 'POST', '/event', { agent: 'gm', status: 'active' },
      { 'X-Office-Token': o.token, Origin: 'https://evil.example' })).status, 403);
    for (const p of ['/../server.js', '/%2e%2e/server.js', '/..%2fserver.js', '/vendor/..%2f..%2fserver.js']) {
      const r = await req(port, 'GET', p);
      assert.notStrictEqual(r.status, 200, p);
      assert.ok(!r.text.includes('createOffice'), p);
    }
  });
});

test('GET /state + POST /event collab gm -> estimating (smoke test from the spec)', async () => {
  await withOffice({}, async (o, port) => {
    const st = await req(port, 'GET', '/state');
    assert.strictEqual(st.status, 200);
    assert.strictEqual(st.body.agents.length, 14);
    assert.ok(st.body.stats.engine_version);
    assert.strictEqual(st.body.readOnly, true);
    assert.strictEqual(typeof st.body.git, 'string');
    const ev = await req(port, 'POST', '/event', { agent: 'gm', status: 'collab', target: 'estimating', message: 'Takeoff review' },
      { 'X-Office-Token': o.token });
    assert.strictEqual(ev.status, 200);
    const st2 = await req(port, 'GET', '/state');
    assert.strictEqual(st2.body.agents.find((a) => a.id === 'gm').state, 'collab');
    assert.strictEqual((await req(port, 'POST', '/event', { agent: 'nobody', status: 'active' }, { 'X-Office-Token': o.token })).status, 400);
    assert.strictEqual((await req(port, 'POST', '/event', { agent: 'gm', status: 'dancing' }, { 'X-Office-Token': o.token })).status, 400);
  });
});

test('SSE /events replays and streams events, already filtered', async () => {
  const p = plantedAmount();
  await withOffice({}, async (o, port) => {
    await req(port, 'POST', '/event', { agent: 'qa', status: 'qa_fail', message: `flag on ${p}` }, { 'X-Office-Token': o.token });
    const text = await new Promise((resolve) => {
      const r = http.get({ host: '127.0.0.1', port, path: '/events', headers: { Host: `localhost:${port}` } }, (res) => {
        let s = ''; res.on('data', (c) => { s += c; if (s.includes('qa_fail')) { r.destroy(); resolve(s); } });
      });
    });
    assert.ok(text.includes('[confidential]') && !text.includes(p));
  });
});

test('POST /chat: Gaizka answers read-only over stream-json with brief, full, session and resume command', async () => {
  await withOffice({}, async (o, port) => {
    const r = await req(port, 'POST', '/chat', { agent: 'gm', message: 'Status?' }, { 'X-Office-Token': o.token });
    assert.strictEqual(r.status, 200, r.text);
    assert.strictEqual(r.body.brief, 'Gaizka here, all clear.');
    assert.match(r.body.full, /## Answer/);
    assert.strictEqual(r.body.resumeCommand, 'claude --resume 11111111-2222-3333-4444-555555555555');
    const args = JSON.parse(r.body.full.match(/ARGS=(.*)$/m)[1]);
    assert.ok(args.includes('--output-format') && args.includes('stream-json') && args.includes('--verbose'));
    assert.ok(args.includes('--append-system-prompt'), 'project brain is passed to Claude');
    const dis = args.slice(args.indexOf('--disallowedTools') + 1);
    for (const t of ['Edit', 'Write', 'WebFetch', 'Task']) assert.ok(dis.includes(t), `${t} must be blocked`);
    const allowed = args.slice(args.indexOf('--allowedTools') + 1, args.indexOf('--disallowedTools'));
    assert.ok(!allowed.includes('Edit') && !allowed.includes('Write') && !allowed.some((a) => a === 'Bash'));
    // second call resumes the same session
    const r2 = await req(port, 'POST', '/chat', { agent: 'gm', message: 'And now?' }, { 'X-Office-Token': o.token });
    assert.ok(JSON.parse(r2.body.full.match(/ARGS=(.*)$/m)[1]).includes('--resume'));
  });
});

test('POST /chat: NEXT agents refused, replies are filtered, missing CLI handled', async () => {
  const p = plantedAmount();
  await withOffice({}, async (o, port) => {
    for (const id of ['safety', 'warranty']) {
      assert.strictEqual((await req(port, 'POST', '/chat', { agent: id, message: 'hi' }, { 'X-Office-Token': o.token })).status, 403);
    }
    process.env.FAKE_LEAK = p;
    const r = await req(port, 'POST', '/chat', { agent: 'gm', message: 'LEAK please' }, { 'X-Office-Token': o.token });
    delete process.env.FAKE_LEAK;
    assert.ok(r.body.full.includes('[confidential]') && !JSON.stringify(r.body).includes(p));
  });
  await withOffice({ claudeBin: '/nonexistent/claude' }, async (o, port) => {
    const r = await req(port, 'POST', '/chat', { agent: 'gm', message: 'hi' }, { 'X-Office-Token': o.token });
    assert.strictEqual(r.status, 503);
  });
});

test('POST /stop kills a running Claude task and resets the agent', async () => {
  await withOffice({}, async (o, port) => {
    const pending = req(port, 'POST', '/chat', { agent: 'qa', message: 'SLOW job' }, { 'X-Office-Token': o.token });
    await new Promise((r) => setTimeout(r, 400));
    const s = await req(port, 'POST', '/stop', {}, { 'X-Office-Token': o.token });
    assert.strictEqual(s.body.stopped, 1);
    const done = await pending;
    assert.strictEqual(done.status, 499);
    const st = await req(port, 'GET', '/state');
    assert.strictEqual(st.body.agents.find((a) => a.id === 'qa').state, 'idle');
    assert.deepStrictEqual(st.body.running, []);
  });
});

test('write mode only with OFFICE_ALLOW_WRITE: read-only args by default', () => {
  const ro = claude.toolArgs('gm', false), rw = claude.toolArgs('gm', true);
  assert.ok(ro.includes('Edit') && ro.indexOf('Edit') > ro.indexOf('--disallowedTools'));
  assert.ok(rw.indexOf('Edit') < rw.indexOf('--disallowedTools'));
  assert.ok(claude.toolArgs('qa', false).includes('Bash(python3 engine/qa_suite.py:*)'));
  assert.ok(!claude.toolArgs('gm', false).includes('Bash(python3 engine/qa_suite.py:*)'));
});

test('parseResult: brief/full split, fallback, errors', () => {
  const a = claude.parseResult(JSON.stringify({ result: 'BRIEF: Short.\nFULL:\nLong body', session_id: 'x' }));
  assert.deepStrictEqual([a.brief, a.full], ['Short.', 'Long body']);
  const b = claude.parseResult(JSON.stringify({ result: 'No format here. Second sentence. Third.', session_id: 'x' }));
  assert.strictEqual(b.brief, 'No format here.');
  const c = claude.parseResult(JSON.stringify({ result: '## Status\n\nAll **green** today. More detail.\n\nNext paragraph.', session_id: 'x' }));
  assert.strictEqual(c.brief, 'Status');
  assert.match(c.full, /Next paragraph/);
  assert.ok(claude.parseResult('garbage').isError);
});

test('hook: role inference and event mapping', () => {
  assert.strictEqual(inferRole({ tool_input: { file_path: '/repo/engine/qa_suite.py' } }), 'qa');
  assert.strictEqual(inferRole({ tool_input: { file_path: 'engine/rfq.py' } }), 'procurement');
  assert.strictEqual(inferRole({ tool_input: { command: 'python3 engine/roofing_estimator.py' } }), 'estimating');
  assert.strictEqual(inferRole({ tool_input: { file_path: 'README.md' } }), 'gm');
  assert.deepStrictEqual(hookToEvent({ hook_event_name: 'SubagentStart', agent_type: 'Explore' }).status, 'collab');
  assert.strictEqual(hookToEvent({ hook_event_name: 'PreToolUse', tool_name: 'Read', tool_input: { file_path: 'engine/rfq.py' } }).status, 'active');
  assert.strictEqual(hookToEvent({ hook_event_name: 'Stop' }).status, 'done');
  assert.strictEqual(hookToEvent({ hook_event_name: 'Notification' }), null);
});

test('hook script: silent no-op when the office is off, posts an event when it is on', async () => {
  const sh = path.join(__dirname, '..', '..', '.claude', 'hooks', 'notify-office.sh');
  const rt = path.join(__dirname, '..', '.runtime', 'office.json');
  const had = fs.existsSync(rt);
  if (!had) {
    const off = spawnSync(sh, [], { input: '{"hook_event_name":"Stop"}', timeout: 5000 });
    assert.strictEqual(off.status, 0);
  }
  const o = createOffice({ port: 0, claudeBin: FAKE, writeRuntime: true });
  const { port } = await o.listen();
  try {
    const t0 = Date.now();
    const on = spawnSync(sh, [], { input: JSON.stringify({ hook_event_name: 'PreToolUse', tool_name: 'Edit', tool_input: { file_path: 'engine/penny_audit.py' } }), timeout: 5000 });
    assert.strictEqual(on.status, 0);
    assert.ok(Date.now() - t0 < 3000);
    const st = await req(port, 'GET', '/state');
    const qa = st.body.agents.find((a) => a.id === 'qa');
    assert.strictEqual(qa.state, 'active');
    assert.ok(st.body.recentFiles.some((f) => f.file.endsWith('penny_audit.py')));
    const bad = spawnSync(sh, [], { input: 'not json', timeout: 5000 });
    assert.strictEqual(bad.status, 0);
  } finally { await o.close(); }
});

test('static build: one self-contained page, no token placeholder, passes the filter', () => {
  const out = path.join(require('os').tmpdir(), `office-demo-${process.pid}.html`);
  const r = spawnSync(process.execPath, [path.join(__dirname, '..', 'tools', 'build-static.js'), '--out', out], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stderr);
  const html = fs.readFileSync(out, 'utf8');
  assert.ok(html.startsWith('<!DOCTYPE html>'));
  assert.ok(html.includes('window.OFFICE_STATIC=true') && html.includes('window.OFFICE_ASSETS='));
  for (const o of ['Male_Suit', 'Male_Casual_2', 'Male_Worker', 'Female_Suit', 'Female_Casual']) assert.ok(html.includes(`"${o}":"`), `${o} model inlined`);
  assert.ok(!/__OFFICE_TOKEN__|src="build\/app\.js"|src="logo\.png"/.test(html));
  assert.ok(!/(src|href)="https?:|from\s*["']https?:/.test(html), 'the hosted page loads nothing from the network');
  assert.strictEqual(redact(html).hits, 0);
  fs.unlinkSync(out);
});

test('static build bakes an engine snapshot when given one (desks, board, briefing), still through the filter', () => {
  const out = path.join(require('os').tmpdir(), `office-demo-snap-${process.pid}.html`);
  const snap = path.join(__dirname, 'fixtures', 'snapshot.json');
  const r = spawnSync(process.execPath, [path.join(__dirname, '..', 'tools', 'build-static.js'), '--out', out, '--snapshot', snap], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stderr);
  const html = fs.readFileSync(out, 'utf8');
  const m = html.match(/window\.OFFICE_SNAPSHOT=(\{.*?\});/);
  assert.ok(m, 'snapshot injected');
  const S = JSON.parse(m[1]);
  assert.ok(S.work.desks.estimating.length && S.board && S.briefing.markdown);
  assert.strictEqual(redact(html).hits, 0);
  fs.unlinkSync(out);
});

test('permission levels: read by default, capped by the server, push only on claude/ branches', () => {
  assert.strictEqual(claude.levelOf(undefined), 'read');
  assert.strictEqual(claude.levelOf(true), 'edit');
  assert.strictEqual(claude.levelOf('sudo'), 'read');
  assert.strictEqual(claude.capLevel('push', 'edit'), 'edit');
  assert.strictEqual(claude.capLevel('edit', 'push'), 'edit');
  const read = claude.toolArgs('gm', 'read');
  const allowedRead = read.slice(read.indexOf('--allowedTools') + 1, read.indexOf('--disallowedTools'));
  assert.ok(!allowedRead.includes('Edit') && !allowedRead.some((t) => /git push|git commit/.test(t)));
  const push = claude.toolArgs('gm', 'push');
  const allowedPush = push.slice(push.indexOf('--allowedTools') + 1, push.indexOf('--disallowedTools'));
  assert.ok(allowedPush.includes('Edit') && allowedPush.some((t) => /git push origin claude\//.test(t)));
  assert.ok(!allowedPush.some((t) => /push origin main|push --force|push -f/.test(t)));
  const blocked = push.slice(push.indexOf('--disallowedTools') + 1);
  assert.ok(blocked.some((t) => /main/.test(t)) && blocked.some((t) => /force/.test(t)) && blocked.includes('WebFetch'));
  const edit = claude.toolArgs('gm', 'edit');
  assert.ok(!edit.slice(edit.indexOf('--allowedTools') + 1, edit.indexOf('--disallowedTools')).some((t) => /git (push|commit)/.test(t)), 'edit level cannot commit or push');
});

test('server caps the chat level at OFFICE_MAX_LEVEL', async () => {
  await withOffice({ maxLevel: 'read' }, async (o, port) => {
    const r = await req(port, 'POST', '/chat', { agent: 'gm', message: 'Status?', level: 'push' }, { 'X-Office-Token': o.token });
    assert.strictEqual(r.status, 200, r.text);
    const args = JSON.parse(r.body.full.match(/ARGS=(.*)$/m)[1]);
    assert.ok(args.slice(args.indexOf('--disallowedTools') + 1).includes('Edit'), 'read level blocks Edit');
  });
});

test('streamStep: stream-json lines become chat steps', () => {
  const st = (o) => claude.streamStep(JSON.stringify(o));
  assert.deepStrictEqual(st({ type: 'system', subtype: 'init', session_id: 's1' }), [{ kind: 'init', sessionId: 's1' }]);
  const t = st({ type: 'assistant', message: { content: [{ type: 'text', text: 'hi' }, { type: 'tool_use', name: 'Bash', input: { command: 'git status' } }] } });
  assert.strictEqual(t[0].kind, 'text'); assert.strictEqual(t[1].kind, 'tool'); assert.match(t[1].summary, /git status/);
  assert.strictEqual(claude.streamStep('not json'), null);
});

test('POST /chat streams steps to the page over SSE', async () => {
  await withOffice({}, async (o, port) => {
    const seen = [];
    const es = http.get({ host: '127.0.0.1', port, path: '/events', headers: { Host: `localhost:${port}` } }, (res) => {
      res.on('data', (c) => { const s = String(c); if (s.includes('event: chat')) seen.push(s); });
    });
    await new Promise((r) => setTimeout(r, 150));
    const r = await req(port, 'POST', '/chat', { agent: 'gm', message: 'Status?', clientId: 'cTEST1' }, { 'X-Office-Token': o.token });
    assert.strictEqual(r.status, 200);
    await new Promise((r2) => setTimeout(r2, 150));
    es.destroy();
    const all = seen.join('');
    assert.ok(all.includes('cTEST1') && all.includes('"tool"') && all.includes('git status'), 'tool step streamed with the client id');
  });
});

test('POST /upload stores a file for the chat, needs the token, refuses empty files', async () => {
  await withOffice({}, async (o, port) => {
    assert.strictEqual((await req(port, 'POST', '/upload', { name: 'x.txt', data: 'aGk=' })).status, 403);
    const r = await req(port, 'POST', '/upload', { name: '../../evil name.txt', data: Buffer.from('roof').toString('base64') }, { 'X-Office-Token': o.token });
    assert.strictEqual(r.status, 200, r.text);
    assert.match(r.body.path, /^office-ui\/\.runtime\/uploads\/[\w-]+evil_name\.txt$/);
    const abs = path.join(__dirname, '..', r.body.path.replace(/^office-ui\//, ''));
    assert.strictEqual(fs.readFileSync(abs, 'utf8'), 'roof'); fs.unlinkSync(abs);
    assert.strictEqual((await req(port, 'POST', '/upload', { name: 'e.txt', data: '' }, { 'X-Office-Token': o.token })).status, 400);
  });
});

test('guard hook: blocks push to main, force push, and pushes below the push level', () => {
  const hook = path.join(__dirname, '..', '..', '.claude', 'hooks', 'guard-office.sh');
  const run = (cmd, env = {}) => spawnSync('bash', [hook], { input: JSON.stringify({ tool_name: 'Bash', tool_input: { command: cmd } }), encoding: 'utf8', env: { ...process.env, EST_OFFICE_CHILD: '1', EST_OFFICE_LEVEL: 'push', ...env } }).status;
  assert.strictEqual(run('git push origin main', { EST_OFFICE_CHILD: '' }), 0, 'no-op outside office sessions');
  assert.strictEqual(run('git push origin main'), 2);
  assert.strictEqual(run('git push -u origin HEAD:master'), 2);
  assert.strictEqual(run('git push --force origin claude/office-x'), 2);
  assert.strictEqual(run('git push -u origin claude/office-x'), 0);
  assert.strictEqual(run('git status'), 0);
  assert.strictEqual(run('git push -u origin claude/office-x', { EST_OFFICE_LEVEL: 'edit' }), 2);
});

// ---- 2.5 engine feed: desks' work, job board, briefing, roof review ----------------------------------------------
const feedLib = require('../lib/feed');
test('feed: review picture path is confined to the job map folder', () => {
  const root = fs.mkdtempSync(path.join(require('os').tmpdir(), 'jobs-'));
  fs.mkdirSync(path.join(root, 'J1', 'map', 'map_assist'), { recursive: true });
  fs.writeFileSync(path.join(root, 'J1', 'map', 'map_assist', 'A190-AUTO.png'), 'x');
  assert.ok(feedLib.reviewPicture(root, 'J1', 'A190-AUTO.png'));
  for (const [s, n] of [['J1', '../x-AUTO.png'], ['../J1', 'A190-AUTO.png'], ['J1', 'A190.png'], ['J1', 'B1-AUTO.png']]) {
    assert.strictEqual(feedLib.reviewPicture(root, s, n), null, `${s} ${n}`);
  }
});

test('feed routes: GET work/board/whoami answer JSON, review refuses a bad slug, POST review needs the token', async () => {
  const jobs = fs.mkdtempSync(path.join(require('os').tmpdir(), 'jobs-'));
  const comp = fs.mkdtempSync(path.join(require('os').tmpdir(), 'comp-'));
  Object.assign(process.env, { EST_JOBS_DIR: jobs, EST_COMPANY_DIR: comp, EST_USER: 'tester' });
  try {
    await withOffice({}, async (o, port) => {
      const w = await req(port, 'GET', '/work');
      assert.strictEqual(w.status, 200); assert.ok(w.body && (w.body.desks || w.body.error), w.text);
      const who = await req(port, 'GET', '/whoami');
      assert.strictEqual(who.body.role, 'chief');   // no roles file = solo mode
      const b = await req(port, 'GET', '/board');
      assert.deepStrictEqual(b.body.bids, []);
      assert.strictEqual((await req(port, 'GET', '/review?slug=../etc')).body.error, 'bad job slug');
      assert.strictEqual((await req(port, 'POST', '/review', { slug: 'X', decisions: [] })).status, 403);
      const r = await req(port, 'POST', '/review', { slug: 'NOPE', decisions: [] }, { 'X-Office-Token': o.token });
      assert.strictEqual(r.status, 400);
    });
  } finally { delete process.env.EST_JOBS_DIR; delete process.env.EST_COMPANY_DIR; delete process.env.EST_USER; }
});
