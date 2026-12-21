#!/usr/bin/env node
// Browser end-to-end check of the office (Playwright + Chromium, software WebGL).
//   node test/e2e.js [--static dist/office-demo.html] [--shots dir]
// Live mode starts the server on a free port with the fake Claude CLI, so nothing touches a real login.
// Checks: page loads with no errors, all 14 staff are built, arrow keys move the camera, walk mode reaches a desk
// and opens its chat, Gaizka's chat streams steps and a reply, NEXT desks cannot chat, Demo Mode runs, phone layout.
'use strict';
const path = require('path');
const { spawn } = require('child_process');
let chromium;
try { ({ chromium } = require('playwright')); } catch { console.log('e2e: playwright not installed, skipped'); process.exit(0); }

const HERE = path.resolve(__dirname, '..');
const arg = (k) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : null; };
const STATIC = arg('--static');
const SHOTS = arg('--shots');
const QUALITY = arg('--quality') || process.env.E2E_QUALITY || '';   // CI runners have no GPU: 'low' keeps frames fast
const results = [];
const check = (name, ok, extra = '') => { results.push([name, !!ok]); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${extra ? '  ' + extra : ''}`); };

async function startServer() {
  const port = 3300 + Math.floor(Math.random() * 500);
  const env = { ...process.env, PORT: String(port), OFFICE_PORT: String(port), CLAUDE_BIN: path.join(HERE, 'test/fixtures/fake-claude.js'), OFFICE_NO_RUNTIME: '1' };
  const srv = spawn(process.execPath, ['server.js'], { cwd: HERE, env, stdio: ['ignore', 'pipe', 'pipe'] });
  await new Promise((res, rej) => {
    const to = setTimeout(() => rej(new Error('server did not start')), 15000);
    srv.stdout.on('data', (d) => { if (String(d).includes('http://')) { clearTimeout(to); res(); } });
    srv.on('exit', (c) => rej(new Error('server exited ' + c)));
  });
  return { srv, url: `http://127.0.0.1:${port}/` };
}

(async () => {
  let server = null;
  const url = STATIC ? 'file://' + path.resolve(STATIC) : (server = await startServer()).url;
  const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  try {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    ctx.setDefaultTimeout(120000);
    if (QUALITY) await ctx.addInitScript((q) => { try { localStorage.setItem('est-office-quality', q); } catch { /* none */ } }, QUALITY);
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('requestfailed', (r) => errors.push('request failed ' + r.url().slice(0, 80)));
    const t0 = Date.now();
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 120000 });
    await page.waitForFunction(() => window.__office && Object.keys(window.__office.avatars).length === 14, null, { timeout: 120000 });
    check('loads and builds 14 staff', true, `${((Date.now() - t0) / 1000).toFixed(1)} s`);
    await page.waitForTimeout(1500);
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, (STATIC ? 'static-' : '') + 'overview.png') });

    // animation sanity: posed bones stay near their rest pose (no spinning or stacking arms), sampled over time
    const spin = await page.evaluate(async () => {
      let worst = 0, who = '';
      for (let i = 0; i < 12; i++) {
        for (const [id, a] of Object.entries(window.__office.avatars)) {
          for (const [b, q0] of a.ch.rest) { const ang = b.quaternion.angleTo(q0); if (ang > worst) { worst = ang; who = id + ':' + b.name; } }
        }
        await new Promise((r) => setTimeout(r, 300));
      }
      return { worst: +worst.toFixed(2), who };
    });
    check('animations stay bounded (no spinning arms)', spin.worst < 2.4, JSON.stringify(spin));

    // keyboard: arrows move the camera target, Q turns it
    await page.mouse.click(720, 700);   // focus the page (floor click does nothing)
    await page.keyboard.press('Escape');
    const before = await page.evaluate(() => { const c = window.__office.cam; return [c.target.x, c.target.z, c.theta]; });
    await page.keyboard.down('ArrowRight'); await page.keyboard.down('ArrowUp'); await page.waitForTimeout(900);
    await page.keyboard.up('ArrowRight'); await page.keyboard.up('ArrowUp');
    await page.keyboard.down('q'); await page.waitForTimeout(1500); await page.keyboard.up('q');
    const after = await page.evaluate(() => { const c = window.__office.cam; return [c.target.x, c.target.z, c.theta]; });
    check('arrow keys move the camera', after[0] - before[0] > 0.3 && before[1] - after[1] > 0.3, JSON.stringify(after.map((v) => +v.toFixed(2))));
    check('Q turns the camera', Math.abs(after[2] - before[2]) > 0.03, after[2].toFixed(3));

    // Gaizka close-up
    await page.evaluate(() => window.__office.setCam('gm', true)); await page.waitForTimeout(1500);
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, (STATIC ? 'static-' : '') + 'gaizka.png') });
    await page.evaluate(() => window.__office.setCam('overview', true));

    // walk mode: M, walk up to a desk, Enter opens that desk's chat
    await page.keyboard.press('m'); await page.waitForTimeout(400);
    const walking = await page.evaluate(() => document.body.classList.contains('walking'));
    check('M starts walk mode', walking);
    // put the visitor just in front of the Bid Desk and step forward into its talk range
    const reached = await page.evaluate(async () => {
      const o = window.__office; const v = o.controls.visitor(); const d = o.desks.bid_desk.group.position;
      v.root.position.set(d.x, 0, d.z + 2.6);
      return new Promise((res) => setTimeout(() => res(o.controls.nearDesk()), 400));
    });
    await page.keyboard.down('ArrowUp'); await page.waitForTimeout(500); await page.keyboard.up('ArrowUp');
    const near = await page.evaluate(() => window.__office.controls.nearDesk());
    check('walk mode reaches a desk', near === 'bid_desk', String(near || reached));
    await page.keyboard.press('Enter'); await page.waitForTimeout(300);
    check('Enter at a desk opens the RPG dialogue box', await page.evaluate(() => !document.getElementById('rpg').hidden && window.__chatAgent === 'bid_desk'));
    await page.keyboard.press('Escape'); await page.keyboard.press('m');

    // NEXT desk: chat input disabled
    await page.evaluate(() => window.__office.openChat('safety'));
    check('NEXT desks cannot chat', await page.evaluate(() => document.getElementById('rpgInput').disabled));

    // Gaizka chat (live only: streams through the fake CLI)
    await page.evaluate(() => window.__office.openChat('gm'));
    await page.waitForFunction(() => /Gaizka/.test(document.getElementById('rpgText').textContent), null, { timeout: 30000 });
    const box = await page.evaluate(() => ({ name: document.getElementById('rpgName').textContent, shown: !document.getElementById('rpg').hidden }));
    check('clicking Gaizka opens the RPG box with his nameplate', box.shown && box.name === 'GM: GAIZKA');
    // the portrait rectangle shows the live 3D bust (not the flat clear colour)
    await page.waitForTimeout(800);
    const r = await page.evaluate(() => { const b = document.getElementById('rpgPortrait').getBoundingClientRect(); return { x: b.left + 8, y: b.top + 8, width: b.width - 16, height: b.height - 16 }; });
    const shot = await page.screenshot({ clip: r });
    check('portrait shows a rendered bust', shot.length > 6000, `${shot.length} bytes`);
    if (!STATIC) {
      await page.fill('#rpgInput', 'What version is the engine on?');
      await page.keyboard.press('Enter');
      await page.waitForFunction(() => document.getElementById('rpg').dataset.state !== 'idle' || /all clear/.test(document.getElementById('rpgText').textContent), null, { timeout: 20000 });
      check('box shows thinking, then types the reply', true);
      await page.waitForFunction(() => /Gaizka here, all clear\./.test(document.getElementById('rpgText').textContent) && document.getElementById('rpg').dataset.state === 'idle', null, { timeout: 60000 });
      check('reply typed into the box; View full reply offered', await page.evaluate(() => !document.getElementById('rpgFull').hidden && !document.getElementById('rpgResume').hidden));
      if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'chat.png') });
      await page.click('#rpgChat');
      check('full chat keeps the streamed tool steps', await page.evaluate(() => document.querySelectorAll('#chatLog .tool').length > 0 && !document.getElementById('chat').hidden));
    } else {
      check('hosted page explains where live chat runs', await page.evaluate(() => /Codespace/i.test(document.body.textContent)));
    }
    await page.keyboard.press('Escape'); await page.waitForTimeout(500);
    check('Esc closes the box', await page.evaluate(() => document.getElementById('rpg').hidden && document.getElementById('chat').hidden));
    await page.waitForFunction(() => window.__brandWall >= 4, null, { timeout: 30000 }).catch(() => {});
    check('site fonts loaded (Montserrat, Roboto)', await page.evaluate(() => document.fonts.check('700 20px Montserrat') && document.fonts.check('400 16px Roboto')));
    // engine feed: desks' latest work notes, job board, Gaizka's briefing (hosted page = baked snapshot)
    const snap = await page.evaluate(() => !!window.OFFICE_SNAPSHOT);
    if (STATIC && snap) {
      const notes = await page.evaluate(() => Object.values(window.__office.desks).filter((d) => d.note).length);
      check('desks show their latest-work notes from the snapshot', notes >= 2, `${notes} notes`);
      await page.evaluate(() => window.__office.openChat('estimating'));
      await page.waitForFunction(() => /On my last job/.test(document.getElementById('rpgText').textContent), null, { timeout: 30000 });
      check('agents introduce their role, then their last job', true);
      await page.evaluate(() => window.__office.openBoard());
      check('job board panel lists the snapshot job', await page.evaluate(() => /Last released job/.test(document.getElementById('inBody').textContent)));
      await page.evaluate(() => { document.getElementById('inspect').hidden = true; window.__office.openBriefing(); });
      await page.waitForFunction(() => /Today's briefing/.test(document.getElementById('rpgText').textContent) && !document.getElementById('rpgFull').hidden, null, { timeout: 30000 });
      check('Gaizka reads the daily briefing in the box, full text one click away', true);
      if (SHOTS) await page.screenshot({ path: path.join(SHOTS, 'static-briefing.png') });
      await page.keyboard.press('Escape');
    }

    // Demo Mode: starts, moves people, can be stopped
    await page.click('#demoBtn'); await page.waitForTimeout(6000);
    const moving = await page.evaluate(() => Object.values(window.__office.avatars).some((a) => a.state !== 'idle'));
    check('Demo Mode runs', moving);
    await page.click('#demoBtn');
    check('no page errors', errors.length === 0, errors.slice(0, 3).join(' | '));

    // phone layout
    pctx.setDefaultTimeout(120000);
    const phone = await pctx.newPage();
    const perr = []; phone.on('pageerror', (e) => perr.push(e.message));
    await phone.goto(url, { waitUntil: 'domcontentloaded', timeout: 120000 });
    await phone.waitForFunction(() => window.__office && Object.keys(window.__office.avatars).length === 14, null, { timeout: 120000 });
    await phone.waitForTimeout(1500);
    const overflow = await phone.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
    check('phone layout fits, no errors', !overflow && perr.length === 0, perr.join(' | '));
    if (SHOTS) await phone.screenshot({ path: path.join(SHOTS, (STATIC ? 'static-' : '') + 'phone.png') });
  } catch (e) {
    check('run completed', false, e.message);
  } finally {
    await browser.close();
    if (server) server.srv.kill();
  }
  const failed = results.filter(([, ok]) => !ok).length;
  console.log(`\ne2e: ${results.length - failed}/${results.length} passed`);
  process.exit(failed ? 1 : 0);
})();
