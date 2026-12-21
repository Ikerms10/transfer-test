#!/usr/bin/env node
'use strict';
// Take a read-only snapshot of the engine feed (desks' latest work, job board, Gaizka's briefing) for the hosted page.
// It runs engine/office_feed.py with the current environment (EST_JOBS_DIR / EST_COMPANY_DIR pick the jobs), passes
// everything through the confidential filter and writes one JSON file. build-static.js bakes it into the page.
//   npm run snapshot [-- --out dist/snapshot.json]
const fs = require('fs');
const path = require('path');
const { py } = require('../lib/feed');
const { cleanDeep, redact } = require('../lib/redact');

const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const out = arg('--out', path.resolve(__dirname, '..', 'dist', 'snapshot.json'));

(async () => {
  const snap = { at: new Date().toISOString().slice(0, 10) };
  for (const k of ['work', 'board', 'briefing']) {
    const r = await py(['office_feed.py', k], { timeout: 600000 });
    if (r.error) { console.error(`snapshot: ${k}: ${r.error}`); process.exit(1); }
    snap[k] = cleanDeep(r);
  }
  // the hosted page shows no machine paths or container user names
  for (const r of snap.board.runs || []) { delete r.out; if (/^(root|runner|codespace|node)$/.test(r.who || '')) r.who = 'cloud run'; }
  if (snap.briefing.markdown) snap.briefing.markdown = snap.briefing.markdown.replace(/(\d\d:\d\d) (root|runner|codespace|node):/g, '$1 cloud run:');
  if (/\/tmp\/|\/home\/|\/mnt\//.test(JSON.stringify(snap))) { console.error('snapshot: a machine path is left in the feed; nothing written'); process.exit(1); }
  if (!snap.work.job) { console.error('snapshot: no released job in the engine feed (set EST_JOBS_DIR to a jobs folder with a release)'); process.exit(1); }
  const txt = JSON.stringify(snap, null, 1);
  if (redact(txt).hits) { console.error('snapshot: confidential filter matched; nothing written'); process.exit(1); }
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, txt);
  const n = Object.values(snap.work.desks || {}).reduce((k, v) => k + v.length, 0);
  console.log(`Wrote ${path.relative(process.cwd(), out)} · job ${snap.work.job} · ${snap.work.release} · ${n} desk items · board ${snap.board.runs?.length || 0} runs · confidential filter: PASS`);
})();
