#!/usr/bin/env node
'use strict';
// Build the hosted, no-server version of the office: one self-contained HTML file (Demo Mode, inspect, camera,
// walk mode; chat points to the Codespace). Everything is inlined: the esbuild bundle (three.js included), the logo
// and the five character models (base64). It runs offline from file:// and loads nothing from the network.
//   npm run build:static   ->  office-ui/dist/office-demo.html  (runs `npm run build` first)
// The build refuses to write a file that the engine's confidential filter would change.
const fs = require('fs');
const path = require('path');
const { collect } = require('../lib/stats');
const { redact, cleanDeep } = require('../lib/redact');

const HERE = path.resolve(__dirname, '..');
const PUB = path.join(HERE, 'public');
const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const codespace = arg('--codespace', process.env.OFFICE_CODESPACE_URL ||
  'https://github.com/codespaces/new?hide_repo_select=true&ref=main&repo=1502353828');
const out = arg('--out', path.join(HERE, 'dist', 'office-demo.html'));
// engine snapshot (desks' latest work, job board, briefing) from tools/snapshot.js; optional
const snapFile = arg('--snapshot', path.join(HERE, 'dist', 'snapshot.json'));
const snapshot = fs.existsSync(snapFile) ? cleanDeep(JSON.parse(fs.readFileSync(snapFile, 'utf8'))) : null;

const roster = JSON.parse(fs.readFileSync(path.join(HERE, 'agents.json'), 'utf8'));
const agents = roster.agents.map((a) => ({ ...a, state: 'idle' }));
const stats = cleanDeep(collect());
let html = fs.readFileSync(path.join(PUB, 'index.html'), 'utf8');
const css = fs.readFileSync(path.join(PUB, 'office.css'), 'utf8')
  .replace(/url\(fonts\/([A-Za-z0-9_-]+\.woff2)\)/g, (m, f) => `url(data:font/woff2;base64,${fs.readFileSync(path.join(PUB, 'fonts', f)).toString('base64')})`);
const photos = {};
const photoDir = path.join(PUB, 'assets', 'photos');
for (const f of fs.existsSync(photoDir) ? fs.readdirSync(photoDir).filter((f) => f.endsWith('.jpg')) : []) photos[f] = `data:image/jpeg;base64,${fs.readFileSync(path.join(photoDir, f)).toString('base64')}`;
const bundle = path.join(PUB, 'build', 'app.js');
if (!fs.existsSync(bundle)) throw new Error('public/build/app.js missing: run `npm run build` first');
const js = fs.readFileSync(bundle, 'utf8').replace(/\n\/\/# sourceMappingURL=.*$/, '').replace(/<\/script/gi, '<\\/script');
if (/\bfrom\s*['"]https?:|import\(\s*['"]https?:/.test(js)) throw new Error('bundle still imports from the network');
const assets = {};
const charDir = path.join(PUB, 'assets', 'chars');
for (const f of fs.readdirSync(charDir).filter((f) => f.endsWith('.glb'))) assets[f.replace(/\.glb$/, '')] = fs.readFileSync(path.join(charDir, f)).toString('base64');
const safeJson = (v) => JSON.stringify(v).replace(/</g, '\\u003c');
const cfg = `window.OFFICE_STATIC=true;window.OFFICE_ROSTER=${safeJson({ agents, departments: roster.departments })};` +
  `window.OFFICE_STATS=${safeJson(stats)};window.OFFICE_CODESPACE=${safeJson(codespace)};window.OFFICE_ASSETS=${safeJson(assets)};window.OFFICE_PHOTOS=${safeJson(photos)};` +
  (snapshot ? `window.OFFICE_SNAPSHOT=${safeJson(snapshot)};` : '');

html = html
  .replace(/\s*<meta name="office-token"[^>]*>/, '')
  .replace(/src="logo.png"/g, () => `src="data:image/png;base64,${fs.readFileSync(path.join(PUB, 'logo.png')).toString('base64')}"`)
  .replace('<link rel="stylesheet" href="office.css">', () => `<style>\n${css}</style>`)
  .replace('<script type="module" src="build/app.js"></script>', () => `<script>${cfg}</script>\n<script type="module">\n${js}</script>`);
if (/__OFFICE_TOKEN__|src="build\/app\.js"|href="office\.css"|src="logo\.png"|url\(fonts\//.test(html)) throw new Error('static build: a placeholder was left in the page');
const r = redact(html);
if (r.hits) throw new Error(`static build: confidential filter matched ${r.hits} item(s); nothing written`);
fs.mkdirSync(path.dirname(out), { recursive: true });
fs.writeFileSync(out, html);
console.log(`Wrote ${path.relative(process.cwd(), out)} (${(html.length / 1024).toFixed(0)} KB) · engine ${stats.engine_version} · QA ${stats.qa ? stats.qa.passed + '/' + stats.qa.total : '?'} · snapshot ${snapshot ? snapshot.at + ' (' + snapshot.work.job + ')' : 'none'} · confidential filter: PASS`);
