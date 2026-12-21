// keyboard/mouse movement and walk mode, streaming chat with Gaizka on the user's own Claude Code login.
// Bundled with esbuild (npm run build). Three.js r170 (MIT). Characters: Quaternius, CC0 (see ASSETS.md).
import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/examples/jsm/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { SMAAPass } from 'three/examples/jsm/postprocessing/SMAAPass.js';
import { prepare, makeCharacter, overlay, play, animate } from './chars.js';
import { initControls } from './controls.js';

const STATIC = !!window.OFFICE_STATIC;              // hosted demo build: no server, Demo Mode only
const TOKEN = document.querySelector('meta[name=office-token]')?.content || '';
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

// ------------------------------------------------------------------ data
let ROSTER, STATS, LIVE = !STATIC;
async function loadData() {
  if (STATIC) { ROSTER = window.OFFICE_ROSTER; STATS = window.OFFICE_STATS; return; }
  try {
    const s = await (await fetch('/state')).json();
    ROSTER = { agents: s.agents, departments: s.departments }; STATS = s.stats; window.__state = s;
  } catch {
    LIVE = false; ROSTER = { agents: [], departments: {} }; STATS = {};
  }
}

// ------------------------------------------------------------------ layout (x right, z towards the viewer)
// Rows follow the reference board: back row, middle row, front row; Code & Compliance on the stage at the back,
// Gaizka's command desk at the front centre.
const DESKS = {
  accounting: [-16, -10], procurement: [-8.5, -10], admin: [8.5, -10], data_tracking: [16, -10],
  pm: [-16, -3], scheduling: [-8.5, -3], improvement: [8.5, -3], warranty: [16, -3],
  estimating: [-16, 4.2], bid_desk: [-8.5, 4.2], qa: [8.5, 4.2], safety: [16, 4.2],
  compliance: [0, -11.3], gm: [0, 6.6],
};
const STAGE = { x: 0, z: -12, r: 3.4, h: 0.4 };
const HUDDLE = [0, -2.4], LOUNGE = [-23.2, -2.5];
const AISLES_Z = [-6.6, 0.9], AISLES_X = [-20.5, -12.3, -4.4, 4.4, 12.3, 20.5];
const SEAT_BACK = 0.95;   // agent sits this far behind the desk centre (desk units)
const S = 1.3;            // staff + desks drawn 1.3x so people read at overview distance, as on the reference board
const STATE_COLOR = { idle: 0x22c55e, active: 0x22d3ee, collab: 0xE0A526, qa_fail: 0xf59e0b, done: 0x22c55e, error: 0xef4444 };
const NAVY = 0x13275e, GOLD = 0xE0A526;

// ------------------------------------------------------------------ renderer + scene
const stage = $('stage');
const renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.VSMShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.92;
stage.appendChild(renderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 400);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.55;
// post: render -> ambient occlusion -> bloom (screens, holograms, data lines) -> tone map -> SMAA
let QUALITY = 'high';
try { QUALITY = localStorage.getItem('est-office-quality') || (matchMedia('(max-width: 820px)').matches ? 'low' : 'high'); } catch { /* private mode */ }
const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const gtao = new GTAOPass(scene, camera, 1, 1);
gtao.updateGtaoMaterial({ radius: 0.6, distanceExponent: 1.4, thickness: 1.2, scale: 1.0 });
gtao.blendIntensity = 0.85;
composer.addPass(gtao);
const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), 0.22, 0.18, 1.3);
composer.addPass(bloom);
composer.addPass(new OutputPass());
const smaa = new SMAAPass(1, 1);
composer.addPass(smaa);
function applyQuality() { gtao.enabled = QUALITY === 'high'; bloom.enabled = QUALITY !== 'low'; renderer.shadowMap.enabled = QUALITY !== 'low'; }
applyQuality();

function canvasTex(w, h, draw) {
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
  draw(cv.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}
scene.background = canvasTex(4, 256, (g, w, h) => {
  const gr = g.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, '#7fb3e6'); gr.addColorStop(0.5, '#cfe3f6'); gr.addColorStop(1, '#f1f6fb');
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
});
scene.fog = new THREE.Fog(0xdbe8f5, 60, 150);

scene.add(new THREE.HemisphereLight(0xeef4ff, 0x46536a, 0.75));
const sun = new THREE.DirectionalLight(0xfff4e6, 2.6);
sun.position.set(-14, 30, 18); sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -0.0005; sun.shadow.normalBias = 0.03; sun.shadow.radius = 6; sun.shadow.blurSamples = 12;
Object.assign(sun.shadow.camera, { left: -32, right: 32, top: 24, bottom: -24, near: 1, far: 90 });
scene.add(sun);
// soft fill from the windows
const fill = new THREE.DirectionalLight(0xdbe9ff, 0.7); fill.position.set(16, 12, -20); scene.add(fill);

// materials: physically based, soft and clean (the reference board's look, rendered with modern lighting)
const matCache = new Map();
function toon(color, extra = {}) {
  const key = color + JSON.stringify(extra);
  if (matCache.has(key)) return matCache.get(key);
  const m = new THREE.MeshStandardMaterial({ color, roughness: 0.55, metalness: 0.02, ...extra });
  matCache.set(key, m);
  return m;
}
function ink(m) { return m; }   // v1 drew ink outlines; v2 relies on AO + shadows instead
function mesh(geo, mat, x = 0, y = 0, z = 0, parent = scene, { outline = false, shadow = true, t, round } = {}) {
  const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z);
  m.castShadow = shadow; m.receiveShadow = true; parent.add(m);
  if (outline) ink(m, t);
  return m;
}
const box = (w, h, d, m, x, y, z, p, o) => mesh(o && o.round ? new RoundedBoxGeometry(w, h, d, 3, Math.min(o.round, w / 2, h / 2, d / 2)) : new THREE.BoxGeometry(w, h, d), m, x, y, z, p, o);
const cyl = (rt, rb, h, m, x, y, z, p, o, seg = 24) => mesh(new THREE.CylinderGeometry(rt, rb, h, seg), m, x, y, z, p, o);
const sph = (r, m, x, y, z, p, o, ws = 18, hs = 14) => mesh(new THREE.SphereGeometry(r, ws, hs), m, x, y, z, p, o);
const cap = (r, len, m, x, y, z, p, o) => mesh(new THREE.CapsuleGeometry(r, len, 6, 14), m, x, y, z, p, o);

// ------------------------------------------------------------------ building: floor, windows, skyline
const W = 27, BACK = -16.5, FRONT = 14;
const floorTex = canvasTex(512, 512, (g, w, h) => {
  g.fillStyle = '#56657d'; g.fillRect(0, 0, w, h);
  for (let y = 0; y < 4; y++) for (let x = 0; x < 4; x++) { const v = 104 + ((x * 7 + y * 13) % 5) * 4; g.fillStyle = `rgb(${v - 6},${v + 8},${v + 30})`; g.fillRect(x * 128 + 2, y * 128 + 2, 124, 124); }
  g.strokeStyle = 'rgba(200,215,235,.28)'; g.lineWidth = 2; for (let i = 0; i <= 4; i++) { g.beginPath(); g.moveTo(i * 128, 0); g.lineTo(i * 128, h); g.moveTo(0, i * 128); g.lineTo(w, i * 128); g.stroke(); }
});
floorTex.wrapS = floorTex.wrapT = THREE.RepeatWrapping; floorTex.repeat.set(W / 4, (FRONT + 30 - BACK) / 8);
const floor = new THREE.Mesh(new THREE.PlaneGeometry(W * 2, FRONT + 30 - BACK), new THREE.MeshStandardMaterial({ map: floorTex, roughness: 0.22, metalness: 0.12 }));
floor.rotation.x = -Math.PI / 2; floor.position.z = (FRONT + 30 + BACK) / 2; floor.receiveShadow = true; scene.add(floor);

const frameM = toon(0x5d6878, { metalness: 0.6, roughness: 0.35 }), wallM = toon(0xf4f6fa), glassM = new THREE.MeshPhysicalMaterial({ color: 0xd6e8fa, transparent: true, opacity: 0.18, roughness: 0.04, metalness: 0.0, depthWrite: false });
function windowWall(len, axis, at, from, to) {
  const H = 7;
  const g = new THREE.Group(); scene.add(g);
  const along = (p) => (axis === 'x' ? [p, at] : [at, p]);
  const mid = (from + to) / 2;
  const span = (w, h, d, y, o) => (axis === 'x' ? box(len, h, d, w, mid, y, at, g, o) : box(d, h, len, w, at, y, mid, g, o));
  span(wallM, 0.5, 0.3, 0.25);
  span(frameM, 0.4, 0.35, H);
  span(frameM, 0.12, 0.1, 2.6, { outline: false });
  const n = Math.round(len / 3.6);
  for (let i = 0; i <= n; i++) { const [x, z] = along(from + (to - from) * i / n); box(0.18, H, 0.18, frameM, x, H / 2, z, g); }
  const gl = new THREE.Mesh(new THREE.PlaneGeometry(len, H), glassM);
  if (axis === 'x') gl.position.set(mid, H / 2, at); else { gl.rotation.y = Math.PI / 2; gl.position.set(at, H / 2, mid); }
  scene.add(gl);
}
windowWall(W * 2, 'x', BACK, -W, W);
windowWall(FRONT - BACK, 'z', -W, BACK, FRONT);
windowWall(FRONT - BACK, 'z', W, BACK, FRONT);

// skyline outside the windows
let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const winTex = canvasTex(64, 128, (g, w, h) => {
  g.fillStyle = '#fff'; g.fillRect(0, 0, w, h);
  for (let y = 6; y < h; y += 12) for (let x = 6; x < w; x += 14) { g.fillStyle = rnd() < 0.25 ? '#c9dcef' : '#9fb7d1'; g.fillRect(x, y, 8, 7); }
});
winTex.wrapS = winTex.wrapT = THREE.RepeatWrapping;
const cityCols = [0xb9cbe0, 0xc8d3e2, 0xa9bfd8, 0xd7dde8, 0xc4b8a8];
function building(x, z, w, d, h) {
  const t = winTex.clone(); t.needsUpdate = true; t.repeat.set(Math.max(1, w / 2.5), Math.max(1, h / 5));
  const m = new THREE.MeshLambertMaterial({ color: cityCols[Math.floor(rnd() * cityCols.length)], map: t });
  const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); b.position.set(x, h / 2 - 2, z); scene.add(b);
}
for (let i = 0; i < 26; i++) building(-60 + i * 4.8 + rnd() * 2, -30 - rnd() * 22, 3 + rnd() * 3, 3 + rnd() * 3, 8 + rnd() * 26);
for (const s of [-1, 1]) for (let i = 0; i < 9; i++) building(s * (36 + rnd() * 14), -22 + i * 5.2, 3 + rnd() * 3, 3 + rnd() * 3, 6 + rnd() * 18);
const lawn = new THREE.Mesh(new THREE.PlaneGeometry(260, 160), new THREE.MeshLambertMaterial({ color: 0xc9dcc4 })); lawn.rotation.x = -Math.PI / 2; lawn.position.set(0, -0.05, -40); scene.add(lawn);
for (let i = 0; i < 18; i++) { const tr = new THREE.Mesh(new THREE.SphereGeometry(1.2 + rnd(), 10, 8), new THREE.MeshLambertMaterial({ color: 0x8fb886 })); tr.position.set(-45 + i * 5.2, 1.2, -19.5 - rnd() * 3); scene.add(tr); }

function plant(x, z, s = 1, parent = scene) {
  const g = new THREE.Group(); g.position.set(x, 0, z); g.scale.setScalar(s); parent.add(g);
  cyl(0.28, 0.22, 0.55, toon(0xeeeeee), 0, 0.27, 0, g);
  for (let i = 0; i < 7; i++) {
    const a = i / 7 * Math.PI * 2, l = new THREE.Mesh(new THREE.ConeGeometry(0.12, 1.0, 6), toon(i % 2 ? 0x3f9d4f : 0x2f8a42));
    l.position.set(Math.cos(a) * 0.15, 1.0, Math.sin(a) * 0.15); l.rotation.set(Math.sin(a) * 0.5, 0, -Math.cos(a) * 0.5); l.castShadow = true; ink(l, 0.012); g.add(l);
  }
  return g;
}

// ------------------------------------------------------------------ documents, screens, plaques (canvas art)
function drawCard(type, title) {
  return canvasTex(256, 320, (g, w, h) => {
    g.fillStyle = '#ffffff'; g.fillRect(0, 0, w, h);
    g.strokeStyle = '#1b2233'; g.lineWidth = 6; g.strokeRect(3, 3, w - 6, h - 6);
    g.fillStyle = '#13275e'; g.font = 'bold 24px Montserrat, Arial'; g.textAlign = 'center';
    let line = '', y = 40; const lines = [];
    for (const wd of title.split(' ')) { if (line && g.measureText(line + wd).width > w - 30) { lines.push(line); line = ''; } line += wd + ' '; } lines.push(line);
    lines.slice(0, 2).forEach((l) => { g.fillText(l.trim(), w / 2, y); y += 28; });
    const top = y + 6, L = 22, R = w - 22;
    g.lineWidth = 2; g.strokeStyle = '#9aa6bd'; g.fillStyle = '#c8d1e0';
    const textLines = (n, y0) => { for (let i = 0; i < n; i++) g.fillRect(L, y0 + i * 18, (R - L) * (0.55 + ((i * 37) % 40) / 100), 6); };
    if (type === 'table') { for (let r = 0; r < 9; r++) g.strokeRect(L, top + r * 22, R - L, 22); g.beginPath(); g.moveTo(L + 90, top); g.lineTo(L + 90, top + 198); g.moveTo(L + 150, top); g.lineTo(L + 150, top + 198); g.stroke(); }
    else if (type === 'chart') { const c = ['#3b82f6', '#22c55e', '#f59e0b', '#ef4444']; for (let i = 0; i < 6; i++) { g.fillStyle = c[i % 4]; const bh = 40 + ((i * 53) % 110); g.fillRect(L + 8 + i * 34, top + 190 - bh, 22, bh); } g.strokeStyle = '#13275e'; g.lineWidth = 3; g.beginPath(); g.moveTo(L, top + 150); for (let i = 0; i < 7; i++) g.lineTo(L + i * 34, top + 150 - i * 18 + (i % 2) * 14); g.stroke(); }
    else if (type === 'gantt') { const c = ['#3b82f6', '#22c55e', '#f59e0b', '#a855f7']; for (let i = 0; i < 8; i++) { g.fillStyle = c[i % 4]; g.fillRect(L + i * 18, top + 8 + i * 24, 60 + (i % 3) * 20, 14); } }
    else if (type === 'checklist') { for (let i = 0; i < 6; i++) { g.strokeStyle = '#1b2233'; g.lineWidth = 2; g.strokeRect(L, top + i * 32, 18, 18); g.strokeStyle = '#16a34a'; g.lineWidth = 4; g.beginPath(); g.moveTo(L + 3, top + i * 32 + 9); g.lineTo(L + 8, top + i * 32 + 15); g.lineTo(L + 20, top + i * 32 - 2); g.stroke(); g.fillStyle = '#c8d1e0'; g.fillRect(L + 30, top + i * 32 + 6, 120 + (i % 3) * 20, 7); } }
    else if (type === 'map') { g.fillStyle = '#dff0d8'; g.fillRect(L, top, R - L, 190); g.strokeStyle = '#fff'; g.lineWidth = 8; g.beginPath(); g.moveTo(L, top + 60); g.lineTo(R, top + 100); g.moveTo(L + 70, top); g.lineTo(L + 120, top + 190); g.stroke(); for (const [px, py, c] of [[60, 50, '#ef4444'], [150, 120, '#3b82f6'], [110, 160, '#f59e0b']]) { g.fillStyle = c; g.beginPath(); g.arc(L + px, top + py, 10, 0, 7); g.fill(); } }
    else if (type === 'blueprint') { g.fillStyle = '#1c4e9c'; g.fillRect(L, top, R - L, 190); g.strokeStyle = '#e8f1ff'; g.lineWidth = 3; g.strokeRect(L + 14, top + 16, 120, 80); g.strokeRect(L + 134, top + 16, 60, 150); g.strokeRect(L + 14, top + 96, 120, 70); g.setLineDash([6, 5]); g.beginPath(); g.moveTo(L + 14, top + 56); g.lineTo(L + 134, top + 56); g.stroke(); g.setLineDash([]); }
    else if (type === 'pie') { const c = ['#3b82f6', '#22c55e', '#f59e0b']; let a = 0; [0.45, 0.3, 0.25].forEach((p, i) => { g.fillStyle = c[i]; g.beginPath(); g.moveTo(w / 2, top + 80); g.arc(w / 2, top + 80, 70, a, a + p * 6.283); g.fill(); a += p * 6.283; }); g.fillStyle = '#fff'; g.beginPath(); g.arc(w / 2, top + 80, 34, 0, 7); g.fill(); g.fillStyle = '#c8d1e0'; textLines(3, top + 170); }
    else if (type === 'cert') { g.strokeStyle = '#c79a00'; g.lineWidth = 5; g.strokeRect(L, top, R - L, 180); textLines(5, top + 20); g.fillStyle = '#e0a526'; g.beginPath(); g.arc(R - 40, top + 145, 24, 0, 7); g.fill(); g.fillStyle = '#ef4444'; g.fillRect(R - 50, top + 160, 8, 30); g.fillRect(R - 38, top + 160, 8, 30); }
    else if (type === 'chat') { for (let i = 0; i < 4; i++) { g.fillStyle = i % 2 ? '#dbeafe' : '#fef3c7'; const x = i % 2 ? L + 50 : L; g.fillRect(x, top + i * 48, 160, 38); g.fillStyle = '#9aa6bd'; g.fillRect(x + 12, top + i * 48 + 16, 110, 6); } }
    else if (type === 'book') { g.fillStyle = '#8b3a2a'; g.fillRect(L + 20, top, R - L - 40, 190); g.fillStyle = '#e0a526'; g.font = 'bold 22px Montserrat, Arial'; g.fillText('FLORIDA', w / 2, top + 70); g.fillText('BUILDING', w / 2, top + 98); g.fillText('CODE', w / 2, top + 126); }
    else if (type === 'dash') { g.fillStyle = '#0f2a66'; g.fillRect(L, top, R - L, 190); g.strokeStyle = '#7dd3fc'; g.lineWidth = 10; g.beginPath(); g.arc(L + 50, top + 60, 30, 0, 4.4); g.stroke(); for (let i = 0; i < 5; i++) { g.fillStyle = '#7dd3fc'; g.fillRect(L + 110 + i * 16, top + 90 - i * 12, 10, 12 + i * 12); } g.strokeStyle = '#e0a526'; g.lineWidth = 3; g.beginPath(); g.moveTo(L + 10, top + 170); for (let i = 0; i < 9; i++) g.lineTo(L + 10 + i * 24, top + 170 - (i * 7) - (i % 2) * 18); g.stroke(); }
    else { textLines(9, top + 4); g.strokeStyle = '#13275e'; g.lineWidth = 3; g.beginPath(); g.moveTo(L, top + 190); g.bezierCurveTo(L + 30, top + 160, L + 60, top + 210, L + 100, top + 180); g.stroke(); }
  });
}
const cardCache = new Map();
function cardSprite([title, type], scale = 1) {
  const k = type + '|' + title;
  if (!cardCache.has(k)) cardCache.set(k, new THREE.SpriteMaterial({ map: drawCard(type, title), transparent: true }));
  const s = new THREE.Sprite(cardCache.get(k)); s.scale.set(0.95 * scale, 1.19 * scale, 1); return s;
}

// ------------------------------------------------------------------ desks
const GM_SCALE = 1.75;           // Gaizka's hub is drawn larger, as in the reference board
const desks = {};            // id -> {group, ring, seat:[x,z], y, cards, signEl}
const pickables = [];
const drones = [], spinners = [];
const deskTop = toon(0xf7f8fb, { roughness: 0.35 }), deskLeg = toon(0x8f99ab, { metalness: 0.5, roughness: 0.35 }), drawerM = toon(0xdde2ea), chairM = toon(0x283044, { roughness: 0.7 }), monM = toon(0x1f2430, { roughness: 0.4, metalness: 0.3 });
function chair(parent, x, z) {
  const c = new THREE.Group(); c.position.set(x, 0, z); parent.add(c);
  cyl(0.05, 0.05, 0.4, deskLeg, 0, 0.22, 0, c, { outline: false });
  for (let i = 0; i < 5; i++) { const a = i / 5 * Math.PI * 2; box(0.36, 0.04, 0.06, deskLeg, Math.cos(a) * 0.17, 0.04, Math.sin(a) * 0.17, c, { outline: false }).rotation.y = -a; }
  box(0.62, 0.1, 0.58, chairM, 0, 0.46, 0, c, { round: 0.04 });
  box(0.58, 0.72, 0.1, chairM, 0, 0.9, -0.3, c, { round: 0.04 });
  return c;
}
function hardHat(parent, x, y, z, color) {
  const h = new THREE.Group(); h.position.set(x, y, z); parent.add(h);
  mesh(new THREE.SphereGeometry(0.2, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2), toon(color), 0, 0, 0, h, { t: 0.012 });
  cyl(0.25, 0.25, 0.03, toon(color), 0, 0.0, 0.03, h, { t: 0.01 });
  return h;
}
function makeDesk(agent) {
  const [x, z] = DESKS[agent.id];
  const y0 = agent.id === 'compliance' ? STAGE.h : 0;
  const g = new THREE.Group(); g.position.set(x, y0, z); scene.add(g);
  const desk = { group: g, seat: [x, z - SEAT_BACK * S], y: y0, agent };
  desks[agent.id] = desk;
  if (agent.id === 'gm') { g.scale.setScalar(GM_SCALE); desk.seat = [x, z - SEAT_BACK * GM_SCALE]; buildCommand(g, desk); return; }
  g.scale.setScalar(S);
  const top = box(2.3, 0.07, 1.05, deskTop, 0, 0.8, 0, g, { round: 0.03 });
  box(0.05, 0.78, 0.9, deskLeg, -1.08, 0.39, 0, g);
  const ped = box(0.6, 0.74, 0.86, drawerM, 0.78, 0.38, 0, g, { round: 0.03 });
  for (let i = 0; i < 3; i++) box(0.16, 0.025, 0.02, deskLeg, 0.78, 0.2 + i * 0.22, 0.44, g);
  box(0.06, 0.32, 0.06, monM, -0.25, 0.98, 0.18, g);
  box(0.32, 0.02, 0.2, monM, -0.25, 0.84, 0.18, g);
  const mon = box(1.05, 0.62, 0.05, monM, -0.25, 1.36, 0.16, g, { round: 0.02 });
  const back = new THREE.Mesh(new THREE.PlaneGeometry(0.6, 0.36), new THREE.MeshBasicMaterial({ map: logoBack })); back.position.set(0, 0, 0.027); mon.add(back);
  const scr = (agent.cards || [])[0];
  if (scr) {   // the screen faces the agent: shows the role's main document, softly glowing
    const sm = new THREE.MeshStandardMaterial({ map: drawCard(scr[1], scr[0]), emissive: 0xffffff, emissiveMap: drawCard(scr[1], scr[0]), emissiveIntensity: 0.55, roughness: 0.3 });
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.96, 0.54), sm); screen.position.set(0, 0, -0.027); screen.rotation.y = Math.PI; mon.add(screen);
  }
  box(0.62, 0.025, 0.2, toon(0x2f3646), -0.25, 0.85, -0.22, g, { round: 0.008 });
  box(0.07, 0.03, 0.1, toon(0x2f3646), 0.2, 0.85, -0.22, g, { round: 0.01 });
  box(0.5, 0.04, 0.36, toon(0xffffff), 0.6, 0.86, 0.12, g);
  cyl(0.045, 0.04, 0.1, toon(0xf7f8fb), 0.95, 0.89, -0.25, g);
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.62, 0.8, 40), new THREE.MeshBasicMaterial({ color: STATE_COLOR.idle, transparent: true, opacity: 0, side: THREE.DoubleSide }));
  ring.rotation.x = -Math.PI / 2; ring.position.set(0, 0.03, -SEAT_BACK); g.add(ring);
  chair(g, 0, -SEAT_BACK - 0.05);
  desk.ring = ring;
  desk.cards = (agent.cards || []).map((c, i) => {
    const s = cardSprite(c, 1.4); s.position.set(i ? 1.3 : -1.35, 2.45 + (i ? 0.15 : 0), -0.7 - i * 0.15); g.add(s);
    s.userData.base = s.position.y; s.userData.desk = agent.id; pickables.push(s); return s;
  });
  deskProps(agent.id, g);
  if (agent.status === 'NEXT') {
    const tape = new THREE.Mesh(new THREE.PlaneGeometry(2.8, 2.6), new THREE.MeshBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.16 }));
    tape.rotation.x = -Math.PI / 2; tape.position.set(0, 0.02, -0.5); g.add(tape);
    desk.cards.forEach((s) => { s.material = s.material.clone(); s.material.opacity = 0.6; });
  }
  [top, mon, ped].forEach((m) => { m.userData.desk = agent.id; pickables.push(m); });
}
function deskProps(id, g) {
  const P = {
    estimating: () => { const r = cyl(0.07, 0.07, 0.9, toon(0xe9eef7), -0.95, 0.9, 0.3, g); r.rotation.z = Math.PI / 2; r.rotation.y = 0.3; },
    procurement: () => { for (let i = 0; i < 3; i++) { const r = cyl(0.17, 0.17, 0.85, toon([0xf3f0e8, 0xf4c6cf, 0xcfd8e3][i]), -1.75, 0.17 + (i === 2 ? 0.32 : 0), 0.35 - i * 0.36 + (i === 2 ? 0.54 : 0), g); r.rotation.x = Math.PI / 2; } box(0.55, 0.42, 0.5, toon(0xc9a27a), 1.6, 0.21, 0.4, g); },
    compliance: () => { box(0.42, 0.1, 0.55, toon(0x8b3a2a), -0.85, 0.89, 0.1, g); cyl(0.12, 0.16, 0.05, monM, 0.95, 0.85, -0.2, g); const arm = cyl(0.025, 0.025, 0.6, monM, 0.95, 1.15, -0.2, g, { outline: false }); arm.rotation.z = 0.3; const shade = new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.2, 16, 1, true), toon(0x2a2f3a, { side: THREE.DoubleSide })); shade.position.set(0.85, 1.45, -0.2); g.add(shade); const bulb = new THREE.PointLight(0xffe2a0, 2.5, 3); bulb.position.set(0.85, 1.35, -0.2); g.add(bulb); },
    data_tracking: () => { const d = new THREE.Group(); d.position.set(-1.35, 2.9, 0.5); g.add(d); box(0.36, 0.1, 0.36, toon(0xf4f6fa), 0, 0, 0, d); for (const [a, b] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { box(0.3, 0.03, 0.04, toon(0x9aa3b4), a * 0.16, 0.03, b * 0.16, d, { outline: false }).rotation.y = a * b * 0.78; const rot = cyl(0.12, 0.12, 0.01, toon(0x3a4150, { transparent: true, opacity: 0.6 }), a * 0.27, 0.07, b * 0.27, d, { outline: false }); rot.userData.spin = true; } drones.push(d); },
    improvement: () => { const k = new THREE.Mesh(new THREE.TorusKnotGeometry(0.28, 0.07, 90, 10, 2, 1), new THREE.MeshStandardMaterial({ color: 0x8b5cf6, emissive: 0x3b1d8f, emissiveIntensity: 0.6, roughness: 0.3, metalness: 0.4 })); k.position.set(0, 2.9, -0.5); k.castShadow = true; ink(k, 0.012); g.add(k); spinners.push(k); },
    safety: () => { hardHat(g, -1.55, 0.0, 0.55, GOLD); hardHat(g, -1.55, 0.0, 0.0, 0xffffff); },
    warranty: () => { box(0.45, 0.35, 0.08, toon(0xE0A526), -0.9, 1.0, 0.2, g).rotation.x = -0.4; },
    accounting: () => { cyl(0.08, 0.07, 0.16, toon(0x3b82f6), -0.95, 0.92, 0.25, g); },
    pm: () => { box(0.08, 0.3, 0.24, toon(0x2563eb), -1.0, 0.98, 0.3, g); box(0.08, 0.3, 0.24, toon(0x16a34a), -0.9, 0.98, 0.3, g); },
    bid_desk: () => { box(0.3, 0.05, 0.4, toon(0x2a2f3a), 1.0, 0.86, -0.25, g); },
  };
  P[id]?.();
}

// ------------------------------------------------------------------ Gaizka's command desk
const holo = { building: null, screens: [] };
function buildCommand(g, desk) {
  const cz = -SEAT_BACK - 0.35;   // arc centre sits just behind Gaizka
  const R1 = 2.3, R0 = 1.45, a0 = Math.PI * 0.15, a1 = Math.PI * 0.85;
  const shape = new THREE.Shape();
  shape.absarc(0, 0, R1, a0, a1, false); shape.absarc(0, 0, R0, a1, a0, true);
  const geo = new THREE.ExtrudeGeometry(shape, { depth: 1.0, bevelEnabled: true, bevelThickness: 0.04, bevelSize: 0.04, bevelSegments: 2, curveSegments: 40 });
  geo.rotateX(Math.PI / 2); geo.translate(0, 1.0, 0);   // shape y -> world +z (towards the viewer); extrusion fills y 0..1 (a rotation, so normals stay outward)
  geo.computeVertexNormals();
  const shell = new THREE.Mesh(geo, toon(0xe7ebf2)); shell.position.set(0, 0, cz);
  shell.castShadow = shell.receiveShadow = true; ink(shell, 0.02); g.add(shell);
  const topShape = new THREE.Shape(); topShape.absarc(0, 0, R1 - 0.12, a0 + 0.04, a1 - 0.04, false); topShape.absarc(0, 0, R0 + 0.12, a1 - 0.04, a0 + 0.04, true);
  const tg = new THREE.ShapeGeometry(topShape, 40); tg.rotateX(-Math.PI / 2); tg.scale(1, 1, -1);
  const inlay = new THREE.Mesh(tg, new THREE.MeshBasicMaterial({ color: 0x1e4fb8, side: THREE.DoubleSide })); inlay.position.set(0, 1.05, cz); g.add(inlay);
  const trimC = new THREE.EllipseCurve(0, 0, R1 + 0.05, R1 + 0.05, a0, a1);
  const trimPts = trimC.getPoints(60).map((p) => new THREE.Vector3(p.x, 0.25, cz + p.y));
  const trim = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(trimPts), 60, 0.035, 6), new THREE.MeshBasicMaterial({ color: 0x38bdf8 })); g.add(trim);
  const plaqueTex = canvasTex(512, 220, (c, w, h) => {
    c.fillStyle = '#c99a1b'; c.fillRect(0, 0, w, h); c.fillStyle = '#e0a526'; c.fillRect(8, 8, w - 16, h - 16);
    c.fillStyle = '#13275e'; c.fillRect(20, 20, w - 40, 110); c.fillStyle = '#e0a526'; c.font = 'bold 66px Montserrat, Arial'; c.textAlign = 'center'; c.fillText('GM: GAIZKA', w / 2, 98);
    c.fillStyle = '#13275e'; c.font = 'bold 40px Montserrat, Arial'; c.fillText('GENERAL MANAGER', w / 2, 184);
  });
  const plaque = box(1.5, 0.64, 0.08, new THREE.MeshBasicMaterial({ map: plaqueTex }), 0, 0.55, cz + R1 + 0.08, g, { t: 0.015 });
  [plaque, shell].forEach((m) => { m.userData.desk = 'gm'; pickables.push(m); });
  // holographic building on the desk
  const hb = new THREE.Group(); hb.position.set(0.95, 1.06, cz + (R0 + R1) / 2 + 0.15); hb.scale.setScalar(0.55); g.add(hb);
  const hm = new THREE.MeshBasicMaterial({ color: 0x7dd3fc, transparent: true, opacity: 0.32, depthWrite: false });
  const lm = new THREE.LineBasicMaterial({ color: 0xbae6fd });
  for (const [w, h, d, x, y, z] of [[0.9, 0.35, 0.55, 0, 0.18, 0], [0.5, 0.3, 0.4, -0.12, 0.5, 0], [0.25, 0.22, 0.25, 0.28, 0.46, 0.05]]) {
    const bg = new THREE.BoxGeometry(w, h, d); const b = new THREE.Mesh(bg, hm); b.position.set(x, y, z); hb.add(b);
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(bg), lm); e.position.copy(b.position); hb.add(e);
  }
  const disc = new THREE.Mesh(new THREE.CircleGeometry(0.6, 40), new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.35 }));
  disc.rotation.x = -Math.PI / 2; disc.position.y = 0.01; hb.add(disc);
  const beam = new THREE.Mesh(new THREE.CylinderGeometry(0.6, 0.6, 0.9, 32, 1, true), new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.08, side: THREE.DoubleSide, depthWrite: false }));
  beam.position.y = 0.45; hb.add(beam);
  holo.building = hb;
  for (const [sx, type, title] of [[-1, 'blueprint', 'Roof plan'], [1, 'dash', 'GM: Gaizka']]) {
    const p = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 1.1), new THREE.MeshBasicMaterial({ map: drawCard(type, title), transparent: true, opacity: 0.9, side: THREE.DoubleSide }));
    p.position.set(sx * 2.25, 2.3, -SEAT_BACK + 0.2); p.rotation.y = -sx * 0.45; g.add(p);
    p.add(new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(1.5, 1.1)), new THREE.LineBasicMaterial({ color: 0x7dd3fc })));
    p.userData.base = p.position.y; holo.screens.push(p);
  }
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.62, 0.8, 40), new THREE.MeshBasicMaterial({ color: STATE_COLOR.idle, transparent: true, opacity: 0, side: THREE.DoubleSide }));
  ring.rotation.x = -Math.PI / 2; ring.position.set(0, 0.03, -SEAT_BACK); g.add(ring);
  desk.ring = ring; desk.cards = [];
  chair(g, 0, -SEAT_BACK - 0.05);
  const dais = new THREE.Mesh(new THREE.CircleGeometry(3.4, 60), new THREE.MeshStandardMaterial({ color: 0x2c3d5e, roughness: 0.3, metalness: 0.2 }));
  dais.rotation.x = -Math.PI / 2; dais.position.set(0, 0.012, -0.4); dais.receiveShadow = true; g.add(dais);
  const dring = new THREE.Mesh(new THREE.RingGeometry(3.3, 3.42, 80), new THREE.MeshBasicMaterial({ color: 0x38bdf8 }));
  dring.rotation.x = -Math.PI / 2; dring.position.set(0, 0.016, -0.4); g.add(dring);
}

// ------------------------------------------------------------------ compliance stage, huddle, lounge, side props
function buildStage() {
  cyl(STAGE.r + 0.5, STAGE.r + 0.55, 0.18, toon(0xd3dae6), STAGE.x, 0.09, STAGE.z, scene, { t: 0.015 }, 64);
  cyl(STAGE.r, STAGE.r + 0.1, STAGE.h, toon(0xe3e8f0), STAGE.x, STAGE.h / 2, STAGE.z, scene, { t: 0.02 }, 64);
  const rim = new THREE.Mesh(new THREE.TorusGeometry(STAGE.r + 0.06, 0.05, 8, 80), new THREE.MeshBasicMaterial({ color: 0x38bdf8 }));
  rim.rotation.x = Math.PI / 2; rim.position.set(STAGE.x, STAGE.h, STAGE.z); scene.add(rim);
  const back = canvasTex(512, 512, (g, w, h) => {
    const gr = g.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, '#0d1f4d'); gr.addColorStop(1, '#16357a'); g.fillStyle = gr; g.fillRect(0, 0, w, h);
    g.strokeStyle = '#38bdf8'; g.lineWidth = 4; g.shadowColor = '#38bdf8'; g.shadowBlur = 12;
    for (const sx of [-1, 1]) for (let i = 0; i < 4; i++) { g.beginPath(); const x0 = w / 2 + sx * (60 + i * 40); g.moveTo(x0, h); g.lineTo(x0, 260 - i * 40); g.lineTo(x0 + sx * 40, 220 - i * 40); g.lineTo(x0 + sx * 40, 0); g.stroke(); g.beginPath(); g.arc(x0, 260 - i * 40, 7, 0, 7); g.fillStyle = '#7dd3fc'; g.fill(); }
    g.strokeStyle = '#e0a526'; g.shadowColor = '#e0a526'; for (const sx of [-1, 1]) { g.beginPath(); g.moveTo(w / 2 + sx * 30, h); g.lineTo(w / 2 + sx * 30, 0); g.stroke(); }
  });
  box(7.2, 6.4, 0.3, new THREE.MeshBasicMaterial({ map: back }), STAGE.x, 3.2, BACK + 0.4, scene, { t: 0.02 });
}
function buildHuddle() {
  const g = new THREE.Group(); g.position.set(HUDDLE[0], 0, HUDDLE[1]); scene.add(g);
  cyl(1.25, 1.25, 0.08, toon(0xffffff), 0, 0.8, 0, g, {}, 40);
  cyl(0.12, 0.28, 0.78, deskLeg, 0, 0.39, 0, g);
  const t = new THREE.Mesh(new THREE.CircleGeometry(0.9, 40), new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.25 }));
  t.rotation.x = -Math.PI / 2; t.position.y = 0.85; g.add(t);
}
function buildLounge() {
  const g = new THREE.Group(); g.position.set(LOUNGE[0], 0, LOUNGE[1]); scene.add(g);
  const rug = new THREE.Mesh(new THREE.CircleGeometry(3.0, 48), toon(0xe9dcc3)); rug.rotation.x = -Math.PI / 2; rug.position.y = 0.012; rug.receiveShadow = true; g.add(rug);
  const sofa = new THREE.Group(); sofa.position.set(-2.4, 0, 0); sofa.rotation.y = Math.PI / 2; g.add(sofa);
  const sm = toon(0x2b3f86); box(3.4, 0.45, 1.0, sm, 0, 0.3, 0, sofa); box(3.4, 0.8, 0.28, sm, 0, 0.7, -0.45, sofa); box(0.3, 0.6, 1.0, sm, -1.7, 0.5, 0, sofa); box(0.3, 0.6, 1.0, sm, 1.7, 0.5, 0, sofa);
  box(1.0, 0.4, 1.4, toon(0xffffff), -0.6, 0.25, 0, g);
  const mach = new THREE.Group(); mach.position.set(-1.6, 0, -2.9); g.add(mach);
  box(1.6, 0.95, 0.7, toon(0xd8dde6), 0, 0.47, 0, mach); box(0.6, 0.7, 0.5, toon(0x2a2f3a), -0.3, 1.3, 0, mach);
  box(0.36, 0.2, 0.02, new THREE.MeshBasicMaterial({ color: GOLD }), -0.3, 1.45, 0.26, mach, { outline: false });
  cyl(0.07, 0.06, 0.12, toon(0xffffff), 0.4, 1.0, 0.1, mach);
  plant(-2.6, 2.6, 1.2, g); plant(0.8, -3.1, 1.1, g);
  const sign = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 0.6), new THREE.MeshBasicMaterial({ map: canvasTex(640, 120, (c, w) => { c.fillStyle = '#13275e'; c.fillRect(0, 0, w, 120); c.fillStyle = '#e0a526'; c.font = 'bold 54px Montserrat, Arial'; c.textAlign = 'center'; c.fillText('BREAK & COFFEE', w / 2, 80); }) }));
  sign.position.set(-3.6, 3.2, 0); sign.rotation.y = Math.PI / 2; g.add(sign);
}
function buildSideProps() {
  for (const [x, z, rot] of [[25.6, -6, -Math.PI / 2], [25.6, 0.5, -Math.PI / 2], [-25.6, -11, Math.PI / 2], [-25.6, 5.5, Math.PI / 2]]) {
    const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = rot; scene.add(g);
    box(2.6, 1.9, 0.6, toon(0xe5e9f0), 0, 0.95, 0, g);
    const cols = [0x2563eb, 0x16a34a, 0xf59e0b, 0x1e3a8a, 0xdc2626, 0x0ea5e9];
    for (let r = 0; r < 2; r++) for (let i = 0; i < 9; i++) box(0.18, 0.55, 0.4, toon(cols[(i + r) % cols.length]), -1.05 + i * 0.26, 0.45 + r * 0.85, 0.12, g, { outline: false });
    if (x > 0) for (let i = 0; i < 3; i++) hardHat(g, -0.8 + i * 0.8, 1.92, 0, i === 1 ? 0xffffff : GOLD);
  }
  for (const [x, z] of [[-24.6, -14.8], [24.6, -14.8], [24.6, 11.5], [-24.6, 11.5], [-4.6, -14.9], [4.6, -14.9]]) plant(x, z, 1.3);
}

// ------------------------------------------------------------------ glowing data lines to the GM hub
const flows = [];
function polyLen(p) { let l = 0; for (let i = 1; i < p.length; i++) l += Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]); return l; }
function pointAt(p, d) {
  for (let i = 1; i < p.length; i++) {
    const s = Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]);
    if (d <= s) { const t = d / s; return [p[i - 1][0] + (p[i][0] - p[i - 1][0]) * t, p[i - 1][1] + (p[i][1] - p[i - 1][1]) * t]; }
    d -= s;
  }
  return p[p.length - 1];
}
const pulseMat = { blue: new THREE.MeshBasicMaterial({ color: 0xe0f7ff }), gold: new THREE.MeshBasicMaterial({ color: 0xfff3c4 }) };
function buildFlows() {
  const k0 = { accounting: 0, pm: 1, estimating: 2, procurement: 0, scheduling: 1, bid_desk: 2, admin: 0, improvement: 1, qa: 2, data_tracking: 0, warranty: 1, safety: 2 };
  const gmBack = DESKS.gm[1] - (SEAT_BACK + 1.0) * GM_SCALE / 1.4;
  for (const [id, [x, z]] of Object.entries(DESKS)) {
    if (id === 'gm') continue;
    let pts;
    if (id === 'compliance') pts = [[0, STAGE.z + STAGE.r + 0.6], [0, gmBack]];
    else {
      const s = Math.sign(x), far = Math.abs(x) > 12, k = k0[id] + (far ? 3 : 0);
      const lane = s * (0.35 + k * 0.2), zr = z + 0.85 + (far ? 0.22 : 0);
      pts = [[x, z + 0.55], [x, zr], [lane, zr], [lane, gmBack]];
    }
    const color = (Object.keys(DESKS).indexOf(id) % 2) ? 'gold' : 'blue';
    const m = new THREE.MeshBasicMaterial({ color: color === 'gold' ? 0xf5c542 : 0x4cc3f5, transparent: true, opacity: 0.85 });
    for (let i = 1; i < pts.length; i++) {
      const [ax, az] = pts[i - 1], [bx, bz] = pts[i];
      const len = Math.hypot(bx - ax, bz - az); if (len < 0.01) continue;
      const seg = new THREE.Mesh(new THREE.PlaneGeometry(len + 0.07, 0.07), m);
      seg.rotation.x = -Math.PI / 2; seg.rotation.z = -Math.atan2(bz - az, bx - ax);
      seg.position.set((ax + bx) / 2, 0.02, (az + bz) / 2); scene.add(seg);
    }
    const pulses = [];
    for (let i = 0; i < 3; i++) { const p = new THREE.Mesh(new THREE.CircleGeometry(0.11, 12), pulseMat[color]); p.rotation.x = -Math.PI / 2; p.position.y = 0.03; scene.add(p); pulses.push(p); }
    flows.push({ agent: id, pts, len: polyLen(pts), pulses, mat: m, phase: Math.random() });
  }
}

// ------------------------------------------------------------------ characters (rigged glTF staff, chars.js)
const avatars = {};
function makeAvatar(agent) {
  const root = new THREE.Group(); scene.add(root);
  const ch = makeCharacter(agent.id, { ghost: agent.status === 'NEXT' });
  root.add(ch.model);
  const d = desks[agent.id];
  root.position.set(d.seat[0], d.y, d.seat[1]);
  root.scale.setScalar(agent.id === 'gm' ? GM_SCALE : S);
  const label = document.createElement('div'); label.className = 'tag'; $('labels').appendChild(label);
  const a = { agent, root, ch, path: [], speed: 2.4, state: agent.state || 'idle', task: '', label, seat: 1, gestureUntil: 0, nextGesture: performance.now() + 4000 + Math.random() * 4000,
    bubble: '', bubbleHtml: '', bubbleUntil: 0, reply: null, nextRoam: performance.now() + 9000 + Math.random() * 30000, phase: Math.random() * 6 };
  ch.model.traverse((m) => { if (m.isMesh) { m.userData.agent = agent.id; pickables.push(m); } });
  ch.mixer.setTime(Math.random() * 3);
  avatars[agent.id] = a; renderLabel(a);
  return a;
}

// ------------------------------------------------------------------ walking along the aisles
const nearest = (arr, v) => arr.reduce((b, x) => (Math.abs(x - v) < Math.abs(b - v) ? x : b), arr[0]);
const onStage = (p) => Math.hypot(p[0] - STAGE.x, p[1] - STAGE.z) < STAGE.r + 0.2;
function exitPoints(p) {
  // a back-row seat (or the stage) is boxed in by the desk: step to the side first
  if (p[1] >= -10.4) return [];
  if (onStage(p)) return [[STAGE.x + 1.7, p[1]], [STAGE.x + 1.7, STAGE.z + STAGE.r + 0.4]];
  return [[p[0] + (p[0] >= 0 ? -1.55 : 1.55), p[1]]];
}
function aisleFor(p) {
  if (p[1] < -10.4 || onStage(p)) return AISLES_Z[0];
  if (Math.abs(p[1] - (DESKS.pm[1] - SEAT_BACK * S)) < 0.3 && Math.abs(p[0]) > 6) return AISLES_Z[0];
  return nearest(AISLES_Z, p[1]);
}
function route(from, to) {
  const pts = [], out = exitPoints(from); pts.push(...out);
  const cur = out.length ? out[out.length - 1] : from;
  const za = aisleFor(from), zb = aisleFor(to);
  pts.push([cur[0], za]);
  if (za !== zb) { const xv = nearest(AISLES_X, (cur[0] + to[0]) / 2); pts.push([xv, za], [xv, zb]); }
  const inn = exitPoints(to).reverse();
  if (inn.length) pts.push([inn[0][0], zb], ...inn); else pts.push([to[0], zb]);
  pts.push(to);
  return pts;
}
function walkTo(a, to, then) { const p = a.root.position; a.path = route([p.x, p.z], to); a.onArrive = then || null; }
function goSeat(a) { walkTo(a, desks[a.agent.id].seat, () => { a.root.rotation.y = 0; }); }
function spotNear(center, idx, n, r = 2.0) { const ang = (idx / Math.max(n, 1)) * Math.PI * 2 + Math.PI / 2; return [center[0] + Math.cos(ang) * r, center[1] + Math.sin(ang) * r]; }
function faceTowards(a, x, z) { a.root.rotation.y = Math.atan2(x - a.root.position.x, z - a.root.position.z); }
function standSpotBeside(id) {
  const [sx, sz] = desks[id].seat;
  if (id === 'gm') return [sx - 1.1, sz - 0.9];
  if (id === 'compliance') return [sx + 1.6, sz + 0.5];
  return [sx + (sx >= 0 ? -1.35 : 1.35), sz];
}
function heightAt(x, z) { return Math.hypot(x - STAGE.x, z - STAGE.z) < STAGE.r ? STAGE.h : 0; }

// ------------------------------------------------------------------ collaboration arcs
const arcs = [];
function addArc(fromId, toId, ttl = 7000) {
  const A = avatars[fromId], B = avatars[toId]; if (!A || !B) return;
  const arc = { A, B, until: performance.now() + ttl, mesh: null, dots: [], mat: new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.8 }) };
  for (let k = 0; k < 6; k++) { const d = new THREE.Mesh(new THREE.SphereGeometry(0.08, 10, 8), new THREE.MeshBasicMaterial({ color: k % 2 ? GOLD : 0xe0f2fe })); scene.add(d); arc.dots.push(d); }
  arcs.push(arc);
}
function updateArcs(now) {
  for (let i = arcs.length - 1; i >= 0; i--) {
    const c = arcs[i]; const a = c.A.root.position, b = c.B.root.position;
    const p0 = new THREE.Vector3(a.x, a.y + 2.1, a.z), p2 = new THREE.Vector3(b.x, b.y + 2.1, b.z);
    const p1 = p0.clone().lerp(p2, 0.5); p1.y += 1.4 + p0.distanceTo(p2) * 0.15;
    const curve = new THREE.QuadraticBezierCurve3(p0, p1, p2);
    if (c.mesh) { scene.remove(c.mesh); c.mesh.geometry.dispose(); }
    c.mesh = new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 0.035, 6, false), c.mat); scene.add(c.mesh);
    c.dots.forEach((d, k) => d.position.copy(curve.getPoint(((now / 1300) + k / c.dots.length) % 1)));
    if (now > c.until) { scene.remove(c.mesh); c.mesh.geometry.dispose(); c.dots.forEach((d) => scene.remove(d)); arcs.splice(i, 1); }
  }
}

// ------------------------------------------------------------------ labels (gold desk signs + speech bubbles)
function statusWord(a) {
  if (a.agent.status === 'NEXT') return 'Standby';
  return { idle: 'Ready', active: 'Working', collab: 'Teaming up', qa_fail: 'QA flag', done: 'Done', error: 'Error' }[a.state] || a.state;
}
function renderLabel(a) {
  const now = performance.now();
  let bubble = '';
  if (a.reply) {
    bubble = `<span class="bub reply"><b>${esc(a.agent.name)}:</b> ${esc(a.reply.brief)}<span class="row">
      <button type="button" data-open="${esc(a.agent.id)}">Open chat</button>
      <button type="button" data-dismiss="${esc(a.agent.id)}" aria-label="Dismiss">×</button></span></span>`;
  } else if (a.bubble && now < a.bubbleUntil) bubble = `<span class="bub">${esc(a.bubble)}</span>`;
  if (bubble !== a.bubbleHtml) { a.bubbleHtml = bubble; a.label.innerHTML = bubble; }
  a.label.title = `${a.agent.name}: ${statusWord(a)}`;
  const sign = desks[a.agent.id]?.signEl;
  if (sign) { sign.dataset.s = a.state; sign.querySelector('.st').textContent = statusWord(a); }
}
function makeSign(agent) {
  if (agent.id === 'gm') return;
  const el = document.createElement('div'); el.className = 'sign' + (agent.status === 'NEXT' ? ' next' : '');
  el.innerHTML = `<span class="sg">${esc(agent.sign || agent.name.toUpperCase())}</span><span class="sub"><i class="dot"></i><span class="st">Ready</span>${agent.status === 'NEXT' ? '<span class="badge">NEXT</span>' : ''}</span>`;
  el.dataset.id = agent.id;
  $('labels').appendChild(el); desks[agent.id].signEl = el;
}
$('labels').addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (b) {
    if (b.dataset.open) openChat(b.dataset.open);
    if (b.dataset.dismiss) { avatars[b.dataset.dismiss].reply = null; renderLabel(avatars[b.dataset.dismiss]); }
    return;
  }
  const s = e.target.closest('.sign'); if (s) openInspect(s.dataset.id);
});
const v3 = new THREE.Vector3(), tmp = new THREE.Vector3();
function place(el, x, y, z, w, h, zBoost = 0) {
  v3.set(x, y, z).project(camera);
  const vis = v3.z < 1 && Math.abs(v3.x) < 1.15 && Math.abs(v3.y) < 1.15;
  el.style.display = vis ? '' : 'none';
  if (!vis) return;
  const sc = Math.max(0.6, Math.min(1.15, 36 / camera.position.distanceTo(tmp.set(x, y, z))));
  el.style.transform = `translate(${(v3.x * 0.5 + 0.5) * w}px,${(-v3.y * 0.5 + 0.5) * h}px) translate(-50%,-100%) scale(${sc.toFixed(3)})`;
  el.style.zIndex = String(zBoost + 1000 - Math.round(v3.z * 500));
}
function placeLabels() {
  const w = innerWidth, h = innerHeight;
  for (const a of Object.values(avatars)) {
    const p = a.root.position;
    if (a.bubbleHtml) place(a.label, p.x, p.y + 2.6 * a.root.scale.y, p.z, w, h, 2000); else a.label.style.display = 'none';
    const d = desks[a.agent.id];
    if (d.signEl) place(d.signEl, d.group.position.x, d.y + 3.25 * (d.agent.id === 'gm' ? 1 : S), d.group.position.z - 0.2 * S, w, h);
  }
}

// ------------------------------------------------------------------ state machine
function applyEvent(ev, { fromDemo = false } = {}) {
  const a = avatars[ev.agent]; if (!a) return;
  addFeed(ev, fromDemo);
  if (a.agent.status === 'NEXT' && ev.status !== 'idle') return;   // NEXT agents stay on standby
  a.state = ev.status; a.task = ev.message || '';
  if (ev.message) { a.bubble = ev.message; a.bubbleUntil = performance.now() + (ev.status === 'done' ? 5500 : 9000); }
  if (ev.status === 'active' || ev.status === 'error') {
    const d = desks[a.agent.id];
    if (Math.hypot(a.root.position.x - d.seat[0], a.root.position.z - d.seat[1]) > 0.2) goSeat(a);
  } else if (ev.status === 'collab' && ev.target && avatars[ev.target]) {
    const t = avatars[ev.target];
    if (ev.huddle) {
      walkTo(a, spotNear(HUDDLE, 0, 2, 1.9), () => faceTowards(a, HUDDLE[0], HUDDLE[1]));
      walkTo(t, spotNear(HUDDLE, 1, 2, 1.9), () => faceTowards(t, HUDDLE[0], HUDDLE[1]));
      t.state = 'collab'; renderLabel(t);
    } else {
      walkTo(a, standSpotBeside(t.agent.id), () => faceTowards(a, t.root.position.x, t.root.position.z));
    }
    addArc(a.agent.id, t.agent.id, 7000);
  } else if (ev.status === 'qa_fail') {
    flashBanner(`QA flag: ${ev.message || 'a check failed'} · QA and Improvement go to the huddle`, 'warn');
  }
  renderLabel(a);
}

// ------------------------------------------------------------------ feed
const feedItems = [];
function feedLi(ev) {
  const a = avatars[ev.agent];
  const li = document.createElement('li');
  const t = new Date(ev.at || Date.now());
  li.innerHTML = `<time>${t.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</time><span class="who">${esc(a ? a.agent.name : ev.agent)}</span>` +
    `<span class="st ${esc(ev.status)}">${esc(String(ev.status).replace('_', ' '))}</span>${ev.demo ? ' <span class="st demo">demo</span>' : ''}<div>${esc(ev.message || '')}${ev.target && avatars[ev.target] ? ` <em>→ ${esc(avatars[ev.target].agent.name)}</em>` : ''}</div>`;
  return li;
}
function addFeed(ev, demo) {
  const item = { ...ev, demo };
  feedItems.unshift(item); feedItems.splice(200);
  const f = $('feedFilter').value;
  if (f && f !== ev.agent) return;
  $('feedList').querySelector('.empty')?.remove();
  $('feedList').prepend(feedLi(item));
  while ($('feedList').children.length > 120) $('feedList').lastChild.remove();
}
function feedEmpty() {
  if (!$('feedList').children.length) $('feedList').innerHTML = '<li class="empty">All 14 desks are ready. Press <b>Demo Mode</b> to watch one bid go from invitation to release, or click any desk sign.</li>';
}
function redrawFeed() {
  const f = $('feedFilter').value; const list = $('feedList'); list.innerHTML = '';
  for (const ev of feedItems) if (!f || ev.agent === f) list.appendChild(feedLi(ev));
  feedEmpty();
}
$('feedFilter').addEventListener('change', redrawFeed);
$('feedBtn').addEventListener('click', () => {
  const fd = $('feed'); const open = fd.classList.toggle('closed') === false;
  fd.classList.toggle('open-m', open); $('feedBtn').setAttribute('aria-expanded', String(open)); $('feedBtn').classList.toggle('on', open);
  if (document.querySelector('[data-cam=overview].on')) setCam('overview');
});

// ------------------------------------------------------------------ UI helpers
let toastT;
function toast(msg) { const t = $('toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('on'), 2800); }
let bannerT;
function flashBanner(msg, kind = 'warn', ms = 6000) {
  const b = $('banner'); b.textContent = msg; b.className = 'banner' + (kind === 'demo' ? ' demo' : ''); b.hidden = false;
  clearTimeout(bannerT); if (ms) bannerT = setTimeout(() => { b.hidden = true; }, ms);
}
function md(src) {
  const blocks = String(src || '').split(/```/);
  return blocks.map((b, i) => {
    if (i % 2) return `<pre><code>${esc(b.replace(/^[a-z]*\n/, ''))}</code></pre>`;
    return esc(b).split(/\n{2,}/).map((p) => {
      p = p.replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
        .replace(/\[([^\]]+)\]\((https:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
      const h = p.match(/^(#{1,3})\s+(.*)$/s);
      if (h) return `<h${h[1].length + 1}>${h[2]}</h${h[1].length + 1}>`;
      if (/^\s*([-*]|\d+\.)\s/.test(p)) return '<ul>' + p.split(/\n(?=\s*(?:[-*]|\d+\.)\s)/).map((li) => `<li>${li.replace(/^\s*([-*]|\d+\.)\s/, '')}</li>`).join('') + '</ul>';
      if (/^\|/.test(p)) return `<pre>${p}</pre>`;
      return `<p>${p.replace(/\n/g, '<br>')}</p>`;
    }).join('');
  }).join('');
}
function openDrawer(a) {
  if (!a || !a.reply) return;
  $('drTitle').textContent = `${a.agent.name} · ${a.reply.title || 'full reply'}`;
  $('drBody').innerHTML = md(a.reply.full);
  $('drawer').hidden = false;
}
$('drClose').addEventListener('click', () => { $('drawer').hidden = true; });
async function copyResume(a) {
  const cmd = a?.reply?.resumeCommand; if (!cmd) return;
  try { await navigator.clipboard.writeText(cmd); toast(`Copied: ${cmd} · paste it in a terminal in the repo folder`); }
  catch { toast(`Copy failed. Run this in a terminal: ${cmd}`); }
}

// ------------------------------------------------------------------ chat (streams Claude Code steps live)
let chatAgent = 'gm';
const LEVEL_LABEL = { read: 'Read only', edit: 'Can edit', push: 'Can push' };
let LEVEL = 'read';
const pending = new Map();         // clientId -> {agent, el}
let attached = [];                 // uploaded file paths for the next message
const histKey = (id) => `est-office-chat-${id}`;
function loadHist(id) { try { return JSON.parse(localStorage.getItem(histKey(id)) || '[]'); } catch { return []; } }
function saveHist(id, h) { try { localStorage.setItem(histKey(id), JSON.stringify(h.slice(-60))); } catch { /* full or private */ } }
function msgHtml(m) {
  if (m.role === 'me') return `<div class="msg me">${esc(m.text)}${m.files?.length ? `<div class="att">${m.files.map((f) => `<span>📎 ${esc(f.split('/').pop())}</span>`).join('')}</div>` : ''}</div>`;
  if (m.role === 'err') return `<div class="msg err">${esc(m.text)}</div>`;
  if (m.role === 'note') return `<div class="msg note">${m.html}</div>`;
  return `<div class="msg ai"><div class="md">${md(m.text)}</div>${m.tools?.length ? `<details class="steps"><summary>${m.tools.length} step${m.tools.length > 1 ? 's' : ''}</summary>${m.tools.map((t) => `<div class="tool">${esc(t)}</div>`).join('')}</details>` : ''}${m.resume ? `<div class="row"><button type="button" data-copy="${esc(m.resume)}">Copy resume command</button></div>` : ''}</div>`;
}
function renderChatLog() {
  const log = $('chatLog'); const a = avatars[chatAgent];
  let intro = '';
  if (a.agent.status === 'NEXT') intro = `<div class="msg note">${esc(a.agent.name)} is <b>NEXT</b>: there is no engine module behind this role yet, so chat is off. It would only make up answers.</div>`;
  else if (!LIVE) intro = `<div class="msg note">Live chat runs where Claude Code can reach the repo: the Codespace or your own computer (<code>npm run office</code>). This hosted page plays Demo Mode only.${window.OFFICE_CODESPACE ? ` <a href="${esc(window.OFFICE_CODESPACE)}" target="_blank" rel="noopener">Open the Codespace</a>.` : ''}</div>`;
  else if (!loadHist(chatAgent).length) intro = `<div class="msg note">${chatAgent === 'gm' ? 'Gaizka works in the repo with the Company project instructions and memory, on your Claude login. Ask anything you would ask in the project chat.' : `${esc(a.agent.name)} answers from the files behind this desk.`} Permission: <b>${LEVEL_LABEL[LEVEL]}</b>.</div>`;
  log.innerHTML = intro + loadHist(chatAgent).map(msgHtml).join('');
  for (const [, p] of pending) if (p.agent === chatAgent) log.appendChild(p.el);
  log.scrollTop = log.scrollHeight;
}
function openFullChat(id) {
  const a = avatars[id]; if (!a) return;
  chatAgent = id; window.__chatAgent = id;
  closeTalk(true);
  $('inspect').hidden = true; $('chat').hidden = false;
  $('chatTitle').textContent = id === 'gm' ? 'Gaizka · General Manager' : (a.agent.sign || a.agent.name);
  $('chatAvatar').textContent = (a.agent.name || '?').slice(0, 1);
  $('chatRole').textContent = a.agent.role;
  const can = LIVE && a.agent.chat && a.agent.status === 'ACTIVE';
  $('chatInput').disabled = !can; $('chatSend').disabled = !can; $('chatAttach').disabled = !can;
  $('chatInput').placeholder = can ? `Message ${a.agent.name}…  (Enter to send, Shift+Enter for a new line)` : '';
  $('chatLevel').disabled = !can;
  renderChatLog(); renderAttach();
  if (can) $('chatInput').focus();
}
function setLevel(lv) {
  const max = window.__state?.maxLevel || 'push';
  const order = ['read', 'edit', 'push'];
  if (order.indexOf(lv) > order.indexOf(max)) { toast(`The office server allows up to "${LEVEL_LABEL[max]}"`); lv = max; }
  if (lv !== 'read' && LEVEL !== lv) {
    const what = lv === 'edit' ? 'edit files and run engine scripts in the repo' : 'edit, commit and push to a claude/office-* branch and open a pull request (never main)';
    if (!confirm(`Let Claude ${what} for the next messages?`)) { $('chatLevel').value = LEVEL; return; }
  }
  LEVEL = lv; $('chatLevel').value = lv; $('chat').dataset.level = lv;
  try { sessionStorage.setItem('est-office-level', lv); } catch { /* none */ }
}
function renderAttach() { $('attachList').innerHTML = attached.map((f, i) => `<span class="chipf">📎 ${esc(f.split('/').pop())} <button type="button" data-rm="${i}" aria-label="Remove">×</button></span>`).join(''); }
async function uploadFiles(list) {
  for (const f of list) {
    if (f.size > 10 * 1024 * 1024) { toast(`${f.name} is over 10 MB`); continue; }
    const data = await new Promise((res) => { const r = new FileReader(); r.onload = () => res(String(r.result).split(',')[1] || ''); r.readAsDataURL(f); });
    try {
      const j = await (await fetch('/upload', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Office-Token': TOKEN }, body: JSON.stringify({ name: f.name, data }) })).json();
      if (j.path) attached.push(j.path); else toast(j.error || 'Upload failed');
    } catch { toast('Upload failed'); }
  }
  renderAttach();
}
function onChatStream(msg) {
  const p = pending.get(msg.clientId); if (!p) return;
  for (const st of msg.steps) {
    if (st.kind === 'text') { p.text += (p.text ? '\n\n' : '') + st.text; p.el.querySelector('.md').innerHTML = md(p.text.replace(/^BRIEF:[^\n]*\n?(FULL:\s*\n?)?/, '')); }
    if (st.kind === 'tool' && talk.id === p.agent) $('rpgStep').textContent = '▸ ' + st.summary;
    if (st.kind === 'tool') { p.tools.push(st.summary); p.el.querySelector('.live-steps').insertAdjacentHTML('beforeend', `<div class="tool run">${esc(st.summary)}</div>`); }
    if (st.kind === 'tool_result') { const last = p.el.querySelectorAll('.tool.run'); const t = last[last.length - 1]; if (t) { t.classList.remove('run'); if (st.error) t.classList.add('bad'); } }
  }
  if (chatAgent === p.agent) $('chatLog').scrollTop = 1e9;
}
async function ask(id, message) {
  const a = avatars[id];
  if (!LIVE) { openChat(id); return; }
  talkThinking(id);
  const files = attached; attached = []; renderAttach();
  const h = loadHist(id); h.push({ role: 'me', text: message, files }); saveHist(id, h);
  const clientId = 'c' + Math.random().toString(36).slice(2, 12);
  const el = document.createElement('div'); el.className = 'msg ai streaming';
  el.innerHTML = `<div class="think"><i></i><i></i><i></i> ${esc(a.agent.name)} is working</div><div class="live-steps"></div><div class="md"></div>`;
  pending.set(clientId, { agent: id, el, text: '', tools: [] });
  if (chatAgent === id) renderChatLog();
  $('chatStop').hidden = false;
  try {
    const res = await fetch('/chat', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Office-Token': TOKEN },
      body: JSON.stringify({ agent: id, message, sessionId: a.sessionId, level: LEVEL, clientId, files }) });
    const j = await res.json();
    const p = pending.get(clientId); pending.delete(clientId);
    const hist = loadHist(id);
    if (!res.ok) hist.push({ role: 'err', text: j.error || 'Request failed' });
    else {
      a.sessionId = j.sessionId; a.reply = j; renderLabel(a);
      hist.push({ role: 'ai', text: j.full, tools: p ? p.tools : [], resume: j.resumeCommand });
    }
    saveHist(id, hist);
    talkReply(id, res.ok ? j.brief : (j.error || 'Request failed'), res.ok ? j : null);
  } catch (e) {
    pending.delete(clientId);
    const hist = loadHist(id); hist.push({ role: 'err', text: `Could not reach the office server: ${e.message}` }); saveHist(id, hist);
    talkReply(id, `I could not reach the office server (${e.message}).`, null);
  }
  if (![...pending.values()].length) $('chatStop').hidden = true;
  if (chatAgent === id && !$('chat').hidden) renderChatLog();
}
$('chatLog').addEventListener('click', async (e) => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.copy) { try { await navigator.clipboard.writeText(b.dataset.copy); toast('Copied. Paste it in a terminal in the repo folder.'); } catch { toast(b.dataset.copy); } }
});
$('attachList').addEventListener('click', (e) => { const b = e.target.closest('[data-rm]'); if (b) { attached.splice(Number(b.dataset.rm), 1); renderAttach(); } });
$('chatAttach').addEventListener('click', () => $('chatFile').click());
$('chatFile').addEventListener('change', (e) => { uploadFiles([...e.target.files]); e.target.value = ''; });
$('chat').addEventListener('dragover', (e) => { if (LIVE) { e.preventDefault(); $('chat').classList.add('drop'); } });
$('chat').addEventListener('dragleave', () => $('chat').classList.remove('drop'));
$('chat').addEventListener('drop', (e) => { e.preventDefault(); $('chat').classList.remove('drop'); if (LIVE) uploadFiles([...e.dataTransfer.files]); });
$('chatLevel').addEventListener('change', (e) => setLevel(e.target.value));
$('chatNew').addEventListener('click', async () => {
  const a = avatars[chatAgent]; a.sessionId = null; saveHist(chatAgent, []);
  if (LIVE) { try { await fetch('/session/new', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Office-Token': TOKEN }, body: JSON.stringify({ agent: chatAgent }) }); } catch { /* offline */ } }
  renderChatLog(); toast('New conversation');
});
$('chatStop').addEventListener('click', async () => {
  try { await fetch('/stop', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Office-Token': TOKEN }, body: JSON.stringify({ agent: chatAgent }) }); } catch { /* offline */ }
});
$('chatForm').addEventListener('submit', (e) => { e.preventDefault(); const m = $('chatInput').value.trim(); if (!m) return; $('chatInput').value = ''; autoGrow(); ask(chatAgent, m); });
function autoGrow() { const t = $('chatInput'); t.style.height = 'auto'; t.style.height = Math.min(180, t.scrollHeight) + 'px'; }
$('chatInput').addEventListener('input', autoGrow);
$('chatInput').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('chatForm').requestSubmit(); } });
$('chatClose').addEventListener('click', () => { $('chat').hidden = true; });
$('chatExpand').addEventListener('click', () => { $('chat').classList.toggle('wide'); });

// ------------------------------------------------------------------ talk: RPG dialogue box with a live 3D bust portrait
// Clicking a person opens this box. The camera eases towards them, the portrait is a second camera rendered into the
// frame's rectangle, replies typewrite in. The full chat panel (history, steps, files, permission) is one click away.
const talk = { id: null, prevCam: null, typing: null, state: 'idle', cam: new THREE.PerspectiveCamera(26, 1, 0.1, 60) };
const _hv = new THREE.Vector3(), _fw = new THREE.Vector3(), _cc = new THREE.Color();
function greeting(a) {
  const ag = a.agent;
  if (ag.status === 'NEXT') return `${ag.name} here. This desk is on standby: there is no engine module behind it yet, so I would only be guessing. Gaizka can tell you what is planned.`;
  if (a.reply?.brief) return a.reply.brief;
  const lw = latestLine(ag.id);
  const who = ag.id === 'gm' ? "Gaizka here, general manager of Example Roofing Co.'s AI office. I run every invitation to bid through the desks, any commercial roof type."
    : `${ag.name} desk here. ${ag.role}`;
  const tail = LIVE ? '' : ' Live chat runs in the Codespace.';
  if (lw) return `${who} ${lw}${tail}`;
  if (!LIVE) return `${who}${tail}`;
  return ag.id === 'gm' ? "Gaizka here. I'm working in the repo with the project's instructions and memory. What do you need?" : `${ag.name} here, ${ag.title}. Ask me about ${ag.files[0] ? ag.files[0].split('/').pop() : 'my part of the bid'}.`;
}
function setTalkState(st) { talk.state = st; $('rpg').dataset.state = st; }
function typewrite(text, done) {
  clearInterval(talk.typing);
  const el = $('rpgText'); const full = String(text || ''); let i = 0;
  if (reduced) { el.textContent = full; el.insertAdjacentHTML('beforeend', '<span class="cur">▼</span>'); done?.(); return; }
  setTalkState('talking'); el.textContent = '';
  const t0 = performance.now(), cps = full.length > 260 ? 110 : 70;   // characters per second, by the clock (not per tick)
  talk.typing = setInterval(() => {
    i = Math.max(i, Math.min(full.length, Math.floor((performance.now() - t0) / 1000 * cps)));
    el.textContent = full.slice(0, i);
    if (i >= full.length) { clearInterval(talk.typing); talk.typing = null; el.insertAdjacentHTML('beforeend', '<span class="cur">▼</span>'); setTalkState('idle'); done?.(); }
  }, 28);
  talk.skip = () => { i = full.length; };
}
function openChat(id) {
  const a = avatars[id]; if (!a) return;
  const wasOpen = !$('rpg').hidden && !$('rpg').classList.contains('closing');
  chatAgent = id; window.__chatAgent = id; talk.id = id; selected = id;
  $('chat').hidden = true; $('inspect').hidden = true;
  const ag = a.agent, can = LIVE && ag.chat && ag.status === 'ACTIVE';
  $('rpgName').textContent = id === 'gm' ? 'GM: GAIZKA' : (ag.sign || ag.name).toUpperCase();
  $('rpgInput').disabled = !can; $('rpgSend').disabled = !can;
  $('rpgInput').placeholder = can ? `Say something to ${ag.name}…  (Enter to send · Esc to close)` : (ag.status === 'NEXT' ? 'Chat is off for standby desks' : 'Live chat runs in the Codespace');
  $('rpgChat').hidden = !can; $('rpgLevel').textContent = LEVEL_LABEL[LEVEL];
  const cs = $('rpgCodespace'); cs.hidden = LIVE || !window.OFFICE_CODESPACE || ag.status === 'NEXT'; if (!cs.hidden) cs.href = window.OFFICE_CODESPACE;
  $('rpgFull').hidden = !a.reply; $('rpgFull').textContent = `View full ${a.reply?.title || 'reply'}`; $('rpgResume').hidden = !a.reply?.resumeCommand; $('rpgStep').textContent = '';
  const rpg = $('rpg'); rpg.classList.remove('closing'); rpg.hidden = false; document.body.classList.add('talking');
  if (!wasOpen) talk.prevCam = { target: (cam.goal?.target || cam.target).clone(), r: cam.goal?.r ?? cam.r, theta: cam.goal?.theta ?? cam.theta, phi: cam.goal?.phi ?? cam.phi };
  // ease the camera towards them, framed above the box
  const p = a.root.position, sc = a.root.scale.y;
  cam.goal = { target: new THREE.Vector3(p.x, p.y + 0.6 * sc, p.z + 1.6 * sc), r: 9 + 2.5 * sc, theta: THREE.MathUtils.clamp(p.x * -0.015, -0.3, 0.3), phi: 1.05 };
  const busy = [...pending.values()].some((q) => q.agent === id);
  if (busy) talkThinking(id); else typewrite(greeting(a));
  if (can) setTimeout(() => $('rpgInput').focus(), 60);
}
function closeTalk(keepCam) {
  const rpg = $('rpg'); if (rpg.hidden || rpg.classList.contains('closing')) return;
  clearInterval(talk.typing); rpg.classList.add('closing'); document.body.classList.remove('talking');
  setTimeout(() => { if (rpg.classList.contains('closing')) { rpg.hidden = true; rpg.classList.remove('closing'); } }, reduced ? 0 : 320);
  if (!keepCam && talk.prevCam) cam.goal = { ...talk.prevCam };
  talk.prevCam = null; talk.id = null;
}
function talkThinking(id) {
  if (talk.id !== id) return;
  clearInterval(talk.typing); setTalkState('thinking');
  $('rpgText').textContent = `${avatars[id].agent.name} is on it…`; $('rpgStep').textContent = '';
}
function talkReply(id, brief, j) {
  const a = avatars[id]; if (!a || talk.id !== id || $('rpg').hidden) return;
  $('rpgFull').hidden = !j; $('rpgFull').textContent = `View full ${j?.title || 'reply'}`; $('rpgResume').hidden = !j?.resumeCommand;
  typewrite(brief, () => { if (talk.id === id) $('rpgStep').textContent = j ? (pending.size ? '' : `Done · View full ${j.title || 'reply'} for the detail`) : ''; });
}
// the live bust, drawn after the main frame into the portrait's rectangle
function renderPortrait(now) {
  if (!talk.id || $('rpg').hidden) return;
  const a = avatars[talk.id]; const head = a?.ch.bones.Head; if (!head) return;
  const r = $('rpgPortrait').getBoundingClientRect(); if (r.width < 10 || r.bottom < 0) return;
  const b = 5;   // frame border
  const x = r.left + b, w = r.width - 2 * b, h = r.height - 2 * b, y = innerHeight - (r.top + b) - h;
  const sc = a.root.scale.y;
  head.getWorldPosition(_hv);
  _fw.set(0, 0, 1).applyQuaternion(a.root.quaternion).setY(0).normalize();
  const t = now / 1000;
  const bob = talk.state === 'talking' ? Math.abs(Math.sin(t * 14)) * 0.012 : talk.state === 'thinking' ? Math.sin(t * 5) * 0.008 : Math.sin(t * 1.9) * 0.006;
  const dist = (talk.state === 'thinking' ? 1.05 : 1.0) * 1.05 * sc;
  talk.cam.position.copy(_hv).addScaledVector(_fw, dist); talk.cam.position.y += 0.02 * sc + bob * sc;
  talk.cam.near = Math.max(0.05, dist - 0.45 * sc); talk.cam.aspect = w / h; talk.cam.fov = w / h < 0.95 ? 30 : 26; talk.cam.updateProjectionMatrix();
  talk.cam.lookAt(_hv.x, _hv.y - 0.13 * sc + bob * sc, _hv.z);
  const bg = scene.background, fog = scene.fog;
  scene.background = null; scene.fog = null;
  renderer.getClearColor(_cc); const ca = renderer.getClearAlpha();
  renderer.setScissorTest(true); renderer.setScissor(x, y, w, h); renderer.setViewport(x, y, w, h);
  renderer.setClearColor(0x2a4a8f, 1); renderer.clear(true, true, false);
  renderer.render(scene, talk.cam);
  renderer.setScissorTest(false); renderer.setViewport(0, 0, innerWidth, innerHeight); renderer.setClearColor(_cc, ca);
  scene.background = bg; scene.fog = fog;
}
$('rpgClose').addEventListener('click', () => closeTalk());
$('rpgText').addEventListener('click', () => { if (talk.typing) talk.skip?.(); });
$('rpgFull').addEventListener('click', () => openDrawer(avatars[talk.id]));
$('rpgResume').addEventListener('click', () => copyResume(avatars[talk.id]));
$('rpgChat').addEventListener('click', () => { const id = talk.id; openFullChat(id); });
$('rpgForm').addEventListener('submit', (e) => {
  e.preventDefault(); const m = $('rpgInput').value.trim(); if (!m || !talk.id) return;
  $('rpgInput').value = ''; ask(talk.id, m);
});

// ------------------------------------------------------------------ inspect
function openInspect(id) {
  const a = avatars[id]; if (!a) return;
  $('chat').hidden = true;
  const ag = a.agent, next = ag.status === 'NEXT';
  const logs = feedItems.filter((e) => e.agent === id).slice(0, 8);
  const git = window.__state?.git;
  $('inTitle').textContent = id === 'gm' ? 'GM: Gaizka · command desk' : (ag.sign || ag.name);
  $('inBody').innerHTML = `<p><span class="pill ${next ? 'next' : ''}">${esc(ag.status)}</span> ${esc(ag.title)} · ${esc(ROSTER.departments[ag.dept] || '')}</p>
    <h4>Responsibilities</h4><p>${esc(ag.role)}</p>
    <h4>Engine files behind this role</h4>${ag.files.length ? `<ul>${ag.files.map((f) => `<li><code>${esc(f)}</code></li>`).join('')}</ul>` : '<p class="muted">None yet: planned role. Chat is off.</p>'}
    <h4>Latest work</h4><div id="inWork">${workHtml(id)}</div>
    <h4>Recent activity</h4>${logs.length ? `<ul>${logs.map((e) => `<li>${esc(e.status)} · ${esc(e.message || '')}</li>`).join('')}</ul>` : '<p class="muted">Nothing yet.</p>'}
    <h4>Repository git status</h4><pre>${esc(LIVE ? (git || '(refreshing…)') || 'clean' : 'Shown in the live office (Codespace).')}</pre>
    ${!next ? `<p><button type="button" class="primary" id="inChat">Chat with ${esc(ag.name)}</button></p>` : ''}`;
  $('inspect').classList.remove('wide'); $('inspect').hidden = false;
  $('inChat')?.addEventListener('click', () => openChat(id));
  const wireWork = () => { $('inBrief')?.addEventListener('click', openBriefing); };
  wireWork();
  if (HAS_FEED) feedGet('work').then((w) => { WORK = w; applyWork(); const el = $('inWork'); if (el && !$('inspect').hidden && $('inTitle').dataset.id === id) { el.innerHTML = workHtml(id); wireWork(); } }).catch(() => {});
  $('inTitle').dataset.id = id;
  if (LIVE) fetch('/state').then((r) => r.json()).then((s) => { window.__state = s; const pre = $('inBody').querySelector('pre'); if (pre && !$('inspect').hidden) pre.textContent = s.git || 'clean (no changes)'; }).catch(() => {});
}
$('inClose').addEventListener('click', () => { $('inspect').hidden = true; });

// ------------------------------------------------------------------ 2.5 job board wall · desks' latest work · briefing · roof review
let WORK = null, BOARD = null, boardTex = null;
const getJSON = async (u) => (await fetch(u, { cache: 'no-store' })).json();
// where the engine feed comes from: the live server, or (hosted page) a read-only snapshot of a real engine run
const SNAP = STATIC ? (window.OFFICE_SNAPSHOT || null) : null;
const HAS_FEED = LIVE || !!SNAP;
const feedSrc = () => (LIVE ? 'live' : SNAP ? `snapshot ${SNAP.at || ''}`.trim() : '');
async function feedGet(name) {
  if (LIVE) return getJSON('/' + name);
  if (SNAP && SNAP[name]) return SNAP[name];
  throw new Error('no feed');
}
const money = (x) => (typeof x === 'number' ? '$' + Math.round(x).toLocaleString('en-US') : '—');
function drawBoard(g, w, h) {
  g.fillStyle = '#12304f'; g.fillRect(0, 0, w, h);
  g.fillStyle = '#E0A526'; g.fillRect(0, 62, w, 4);
  g.font = '400 20px Montserrat, Arial'; g.fillStyle = '#c9d3f5';
  g.textAlign = 'right'; g.fillText(HAS_FEED ? `${SNAP ? 'snapshot ' + (SNAP.at || '') : 'live'}${BOARD?.audit_day ? ' · audit ' + BOARD.audit_day : ''}` : 'live office only', w - 28, 44); g.textAlign = 'left';
  const rows = [];
  for (const b of (BOARD?.bids || []).filter((r) => ['open', 'submitted'].includes(r.status)).slice(0, 6)) {
    rows.push([b.flag ? '#f87171' : '#E0A526', `${b.job}`.slice(0, 34), `due ${b.due}`, b.engine_price ? money(b.engine_price) : 'not run', b.audit || '']);
  }
  for (const r of (BOARD?.runs || []).slice(0, 8 - rows.length)) {
    rows.push([r.status === 'RELEASED' ? '#4ade80' : '#fbbf24', `${r.slug}`.slice(0, 34), `${r.who} ${String(r.when).slice(5, 16).replace('T', ' ')}`, r.price ? money(r.price) : r.status, '']);
  }
  if (!rows.length && WORK?.job) rows.push(['#4ade80', `${WORK.job}`.slice(0, 34), String(WORK.release || '').slice(0, 22), WORK.price ? money(WORK.price) : 'released', '']);
  if (!rows.length) rows.push(['#94a3b8', HAS_FEED ? 'No bids or runs yet' : 'Open the live office for the job board', '', '', '']);
  if (HAS_FEED && rows.length < 8) rows.push(['#94a3b8', 'Next invitation to bid: new_job.py', 'any roof type', '', '']);
  g.font = '500 24px Montserrat, Arial';
  rows.forEach((r, i) => {
    const y = 108 + i * 44;
    g.fillStyle = r[0]; g.beginPath(); g.arc(40, y - 8, 8, 0, 7); g.fill();
    g.fillStyle = '#fff'; g.fillText(r[1], 62, y);
    g.fillStyle = '#c9d3f5'; g.fillText(r[2], 520, y); g.fillText(r[3], 790, y);
    if (r[4]) { g.fillStyle = r[4] === 'PASS' ? '#4ade80' : '#f87171'; g.fillText(r[4], 940, y); }
  });
}
// Company brand wall (mirrors the job board): the company's logo, tagline and photos (add your own)
const PHOTOS = ['photo-1.jpg', 'photo-2.jpg', 'photo-3.jpg'];   // drop your company photos in public/assets/photos/
const photoSrc = (n) => (window.OFFICE_PHOTOS && window.OFFICE_PHOTOS[n]) || `assets/photos/${n}`;
const loadImg = (src) => new Promise((r) => { const i = new Image(); i.onload = () => r(i); i.onerror = () => r(null); i.src = src; });
function cover(g, img, x, y, w, h) {
  const s = Math.max(w / img.width, h / img.height), sw = w / s, sh = h / s;
  g.drawImage(img, (img.width - sw) / 2, (img.height - sh) / 2, sw, sh, x, y, w, h);
}
function drawBrand(g, w, h, imgs = {}) {
  g.fillStyle = '#1F4E79'; g.fillRect(0, 0, w, h);
  g.fillStyle = '#E0A526'; g.fillRect(0, 150, w, 6);
  g.fillStyle = '#fff'; g.fillRect(22, 16, 160, 124);
  if (imgs.logo) cover(g, imgs.logo, 26, 20, 152, 116);
  g.fillStyle = '#E0A526'; g.font = '800 40px Montserrat, Arial'; g.fillText('YOUR COMPANY', 206, 66);
  g.fillStyle = '#fff'; g.fillText('AI ESTIMATING', 206, 112);
  g.font = '600 19px Montserrat, Arial'; g.fillStyle = '#dbe3ff'; g.fillText('Estimating engine · starter kit', 206, 140);
  PHOTOS.forEach((n, i) => {
    const x = 22 + i * 330, y = 176;
    g.fillStyle = '#0d1a6e'; g.fillRect(x, y, 318, 262);
    if (imgs[n]) cover(g, imgs[n], x + 4, y + 4, 310, 254);
  });
}
async function buildBrandWall() {
  const tex = canvasTex(1024, 460, (g, w, h) => drawBrand(g, w, h));
  const grp = new THREE.Group(); grp.position.set(9, 4.75, BACK + 0.35); scene.add(grp);
  box(8.4, 3.95, 0.18, toon(0x1f2937), 0, 0, -0.1, grp);
  const m = new THREE.Mesh(new THREE.PlaneGeometry(8, 3.6), new THREE.MeshBasicMaterial({ map: tex, toneMapped: false }));
  m.position.z = 0.01; grp.add(m);
  const imgs = { logo: await loadImg(document.querySelector('.logo')?.src || 'logo.png') };
  for (const n of PHOTOS) imgs[n] = await loadImg(photoSrc(n));
  drawBrand(tex.image.getContext('2d'), tex.image.width, tex.image.height, imgs); tex.needsUpdate = true;
  window.__brandWall = Object.keys(imgs).filter((k) => imgs[k]).length;
}
function buildBoard() {
  boardTex = canvasTex(1024, 460, drawBoard);
  const g = new THREE.Group(); g.position.set(-9, 4.75, BACK + 0.35); scene.add(g);
  box(8.4, 3.95, 0.18, toon(0x1f2937), 0, 0, -0.1, g);
  const m = new THREE.Mesh(new THREE.PlaneGeometry(8, 3.6), new THREE.MeshBasicMaterial({ map: boardTex, toneMapped: false }));
  m.position.z = 0.01; g.add(m); m.userData.board = true; pickables.push(m);
}
function redrawBoard() { if (!boardTex) return; const cv = boardTex.image; drawBoard(cv.getContext('2d'), cv.width, cv.height); boardTex.needsUpdate = true; }
async function refreshBoard() { if (!HAS_FEED) return; try { BOARD = await feedGet('board'); redrawBoard(); } catch { /* offline */ } }
async function refreshWork() { if (!HAS_FEED) return; try { WORK = await feedGet('work'); applyWork(); redrawBoard(); } catch { /* offline */ } }
function panel(title, html, wide = false) { $('chat').hidden = true; $('inTitle').textContent = title; $('inTitle').dataset.id = ''; $('inBody').innerHTML = html; $('inspect').classList.toggle('wide', wide); $('inspect').hidden = false; }
async function openBoard() {
  if (!HAS_FEED) { panel('Job board', '<p class="muted">The job board reads the bid desk and the run log: open the live office (Codespace).</p>'); return; }
  await refreshBoard();
  const b = BOARD || {};
  panel('Job board', `${SNAP ? `<p class="muted">Read-only snapshot of a real engine run (${esc(SNAP.at || '')}). The live office refreshes this every minute.</p>` : ''}${WORK?.job ? `<h4>Last released job</h4><p><b>${esc(WORK.job)}</b> · ${esc(WORK.release || '')}${WORK.price ? ' · ' + esc(money(WORK.price)) : ''}</p>` : ''}<h4>Bids</h4>${(b.bids || []).length ? `<table class="wk"><tr><th>Job</th><th>Status</th><th>Due</th><th>Engine</th><th>Audit</th></tr>${b.bids.map((r) => `<tr><td>${esc(r.job)}</td><td>${esc(r.status)}${r.flag ? ` <b class="bad">${esc(r.flag)}</b>` : ''}</td><td>${esc(r.due)}</td><td>${esc(money(r.engine_price))}</td><td>${esc(r.audit || '—')}</td></tr>`).join('')}</table>` : '<p class="muted">No bids on the bid desk yet.</p>'}
    <h4>Last runs</h4>${(b.runs || []).length ? `<ul>${b.runs.map((r) => `<li>${esc(String(r.when).slice(0, 16).replace('T', ' '))} · ${esc(r.who)} · ${esc(r.slug)} · ${esc(r.status)}${r.price ? ' · ' + esc(money(r.price)) : ''}${LIVE && r.status === 'MAP NEEDED' ? ` <button type="button" data-review="${esc(r.slug)}">Review roofs</button>` : ''}</li>`).join('')}</ul>` : '<p class="muted">No runs yet.</p>'}`);
  $('inBody').querySelectorAll('[data-review]').forEach((x) => x.addEventListener('click', () => openReview(x.dataset.review)));
}
function workHtml(id) {
  if (!HAS_FEED) return '<p class="muted">Shown in the live office (Codespace): each desk lists its latest work on the newest job, with citations.</p>';
  if (!WORK) return '<p class="muted">Loading…</p>';
  if (WORK.error) return `<p class="muted">${esc(WORK.error)}</p>`;
  const items = (WORK.desks || {})[id] || [];
  if (id === 'gm') return '<p><button type="button" id="inBrief" class="primary">Today\'s briefing</button></p>';
  return items.length ? `<p class="muted">${esc(WORK.job || '')} · ${esc(WORK.release || '')}${SNAP ? ' · snapshot ' + esc(SNAP.at || '') : ''}</p><ul class="work">${items.map((w) => `<li>${esc(w.text)}<br><span class="cite">${esc(w.cite)}</span></li>`).join('')}</ul>`
    : '<p class="muted">No work recorded for this desk on the latest job.</p>';
}
async function openBriefing() {
  if (!HAS_FEED) { panel('Daily briefing', '<p class="muted">Gaizka\'s daily briefing is built from the bid desk, run log and audits: open the live office (Codespace).</p>'); return; }
  const gm = avatars.gm; openChat('gm'); talkThinking('gm');
  let b; try { b = await feedGet('briefing'); } catch { b = { error: 'Server not reachable.' } }
  if (b.error || !b.markdown) { talkReply('gm', b.error || 'No briefing yet.', null); return; }
  gm.reply = { brief: briefingSpoken(b.markdown), full: b.markdown + (SNAP ? `\n\n_Snapshot of a real engine run, ${SNAP.at || ''}. The live office builds it fresh each day._` : ''), title: 'daily briefing' };
  talkReply('gm', gm.reply.brief, gm.reply);
}
/** The briefing as Gaizka would say it: one short line per section, from the briefing's own bullets (no new facts). */
function briefingSpoken(mdText) {
  const secs = String(mdText).split(/\n## /).slice(1).map((s) => { const [h, ...rest] = s.split('\n'); return { h: h.replace(/^\d+\.\s*/, '').trim(), items: rest.filter((l) => /^\s*-\s/.test(l)).map((l) => l.replace(/^\s*-\s*/, '').replace(/[*_`]/g, '').trim()) }; });
  const say = secs.filter((x) => x.items.length).slice(0, 5).map((x) => `${x.h}: ${x.items[0]}${x.items.length > 1 ? ` (+${x.items.length - 1} more)` : ''}.`);
  return say.length ? `Today's briefing. ${say.join(' ')}` : 'Nothing new today.';
}
async function openReview(slug) {
  if (!LIVE) { panel('Roof review', '<p class="muted">Roof review saves the confirmed roof map in the job folder: open the live office (Codespace).</p>'); return; }
  const jobs = [...new Set((BOARD?.runs || []).filter((r) => r.status === 'MAP NEEDED').map((r) => r.slug))];
  panel('Roof review', `<p>Confirm the roofs the engine found on the drawing: keep or drop, give each its real name, and pick its slope from the text printed on the sheet (no typed numbers).</p>
    <p><input id="rvSlug" list="rvJobs" placeholder="Job slug" value="${esc(slug || jobs[0] || '')}"> <datalist id="rvJobs">${jobs.map((j) => `<option value="${esc(j)}">`).join('')}</datalist>
    <button type="button" id="rvLoad">Load</button></p><div id="rvBody"></div>`, true);
  $('rvLoad').addEventListener('click', () => loadReview($('rvSlug').value.trim()));
  if (slug || jobs[0]) loadReview(slug || jobs[0]);
}
async function loadReview(slug) {
  const R = await getJSON('/review?slug=' + encodeURIComponent(slug));
  const el = $('rvBody'); if (!el) return;
  if (R.error || R.status !== 'READY') { el.innerHTML = `<p class="muted">${esc(R.error || R.note || R.status)}</p>`; return; }
  el.innerHTML = `${R.pictures.map((p) => `<img class="rvimg" alt="Roofs found on ${esc(p)}" src="/review/picture?slug=${encodeURIComponent(slug)}&name=${encodeURIComponent(p)}">`).join('')}
    <table class="wk"><tr><th>Keep</th><th>Found</th><th>SF</th><th>Name</th><th>Slope (printed)</th></tr>
    ${R.roofs.map((r, i) => `<tr data-i="${i}"><td><input type="checkbox" checked></td><td>${esc(r.name)}<br><span class="cite">${esc(r.kind || '')} · ${esc(r.confidence || '')} · ${esc(r.system || '')}</span></td>
      <td>${typeof r.sf === 'number' ? Math.round(r.sf).toLocaleString('en-US') : esc(r.sf || '—')}</td>
      <td><input class="rvName" value="${esc(String(r.name).replace(/ - RENAME$/, '').replace(/\s*\([^)]*\)\s*$/, ''))}"></td>
      <td><select class="rvSlope"><option value="">leave as RFI</option>${(R.slope_choices[r.sheet] || []).map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join('')}</select></td></tr>`).join('')}</table>
    <p>${R.confirmed_map ? '<span class="muted">A confirmed map exists: saving keeps the old one as a dated copy.</span> ' : ''}<button type="button" class="primary" id="rvSave">Save confirmed map</button></p>`;
  $('rvSave').addEventListener('click', async () => {
    const decisions = [...el.querySelectorAll('tr[data-i]')].map((tr) => {
      const r = R.roofs[+tr.dataset.i]; const sl = tr.querySelector('.rvSlope').value;
      return { auto: r.name, keep: tr.querySelector('input[type=checkbox]').checked, name: tr.querySelector('.rvName').value.trim(), slope: sl ? { sheet: r.sheet, find: sl } : null };
    });
    try {
      const res = await (await fetch('/review', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Office-Token': TOKEN }, body: JSON.stringify({ slug, decisions }) })).json();
      toast(res.status === 'SAVED' ? `Saved: ${res.roofs.join(', ')} — run the job again` : (res.error || 'Refused'));
    } catch { toast('Server not reachable'); }
  });
}

/** First work item of a desk, as one sentence (null when the feed has nothing for it). */
function latestLine(id) {
  if (id === 'gm') return WORK?.job ? 'Ask me for today\'s briefing: bids due, runs, open RFIs and audit flags across Company\'s jobs.' : null;
  const it = (WORK?.desks || {})[id]?.[0]; if (!it) return null;
  return `On my last job (${WORK.slug || WORK.job}): ${String(it.text).replace(/[.\s]+$/, '')}.`;
}
// a yellow "latest work" note floats over each desk with the desk's newest real item (live feed or hosted snapshot)
function drawNote(id, g, w, h) {
  const items = (WORK?.desks || {})[id] || [], ag = desks[id]?.agent || {};
  g.clearRect(0, 0, w, h);
  g.fillStyle = '#fde68a'; g.fillRect(6, 10, w - 12, h - 16);
  g.fillStyle = 'rgba(0,0,0,.12)'; g.fillRect(6, h - 10, w - 12, 4);
  g.fillStyle = '#b45309'; g.fillRect(w / 2 - 34, 0, 68, 20);
  const wrap = (txt, font, color, y, max) => {
    g.font = font; g.fillStyle = color; let line = '', n = 0;
    for (const wd of String(txt).split(' ')) {
      if (line && g.measureText(line + wd).width > w - 40) { g.fillText(line.trim(), 20, y); y += 22; line = ''; if (++n >= max) return y; }
      line += wd + ' ';
    }
    g.fillText(line.trim(), 20, y); return y + 22;
  };
  let y = wrap(ag.title || ag.name || '', 'bold 21px Montserrat, Arial', '#13275e', 44, 1);
  y = wrap(ag.role || '', '400 16px Montserrat, Arial', '#374151', y, 3) + 6;
  g.fillStyle = '#b45309'; g.font = 'bold 15px Montserrat, Arial'; g.fillText(`LAST JOB · ${String(WORK?.slug || WORK?.job || '').slice(0, 22)}`, 20, y); y += 22;
  if (items[0]) wrap(items[0].text, '500 17px Montserrat, Arial', '#1f2937', y, 2);
}
function applyWork() {
  if (!WORK || WORK.error || !WORK.desks) return;
  for (const [id, d] of Object.entries(desks)) {
    if (id === 'gm' || !(WORK.desks[id] || []).length) continue;
    if (!d.note) {
      const tex = canvasTex(340, 260, (g, w, h) => drawNote(id, g, w, h));
      const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, toneMapped: false, fog: false })); s.scale.set(1.5, 1.15, 1);
      s.position.set(1.75, 1.6, 0.35); d.group.add(s);   // front-right corner: nearest the viewer, clear of the sign and the agent
      s.userData.desk = id; s.userData.base = s.position.y; s.userData.note = true; pickables.push(s);
      d.note = s; d.cards.push(s);
    } else { const cv = d.note.material.map.image; drawNote(id, cv.getContext('2d'), cv.width, cv.height); d.note.material.map.needsUpdate = true; }
  }
}

// ------------------------------------------------------------------ quick actions
const qaText = () => (STATS?.qa ? `${STATS.qa.passed}/${STATS.qa.total} checks, ${STATS.qa.lane} lane, ${STATS.qa.date}` : 'unknown');
const ACTIONS = {
  qa: ['qa', () => `Run the fast-lane QA suite (python3 engine/qa_suite.py) and report pass/fail and any failing checks. The last full-lane CI run was ${qaText()}.`],
  wind: ['compliance', () => 'Audit the specs and wind design rules in the engine: which code edition, how the engine sets design wind speed, exposure and roof zones for any job, and where each rule comes from in the repo.'],
  diff: ['gm', () => 'Check the git status and the diff against main. Summarize what changed and whether anything touches the engine.'],
  bid: ['bid_desk', () => 'Summarize the bid desk: open bids and due dates, then the most recent released job (scope, roof areas, price, open RFIs), citing the files.'],
};
$('actions').addEventListener('click', async (e) => {
  const b = e.target.closest('button'); if (!b) return;
  const act = b.dataset.act;
  if (act === 'stop') {
    stopDemo();
    if (!LIVE) { toast('Nothing running'); return; }
    try { const r = await (await fetch('/stop', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Office-Token': TOKEN }, body: '{}' })).json(); toast(r.stopped ? `Stopped ${r.stopped} task(s)` : 'Nothing running'); } catch { toast('Server not reachable'); }
    return;
  }
  if (act === 'board') return openBoard();
  if (act === 'brief') return openBriefing();
  if (act === 'review') return openReview();
  const [id, prompt] = ACTIONS[act];
  if (!LIVE) { toast('Live actions run in the Codespace. Playing the demo step instead.'); demoSnippet(act); return; }
  openChat(id); ask(id, prompt());
});

// ------------------------------------------------------------------ Demo Mode (simulated walkthrough, labelled as such)
let demoTimers = [];
function stopDemo() { demoTimers.forEach(clearTimeout); demoTimers = []; $('demoBtn').textContent = 'Demo Mode'; $('banner').hidden = true; }
function demoScript() {
  const S = STATS || {}, q = S.qa || {};
  return [
    [0, { agent: 'bid_desk', status: 'active', message: 'New invitation to bid logged (plans + specs)' }],
    [3, { agent: 'bid_desk', status: 'collab', target: 'gm', message: 'Handing the invitation to Gaizka' }],
    [7, { agent: 'gm', status: 'active', message: 'Assigning takeoff, rates, code check and materials' }],
    [9, { agent: 'estimating', status: 'active', message: 'Blueprint takeoff: SF by roof area, edges, penetrations' }],
    [15, { agent: 'compliance', status: 'active', message: 'Code edition, wind design and product approvals' }],
    [16, { agent: 'procurement', status: 'collab', target: 'compliance', message: 'Material list + supplier RFQ on the approved system' }],
    [21, { agent: 'pm', status: 'active', message: 'PM summary: phases, schedule, RFI log' }],
    [24, { agent: 'qa', status: 'active', message: `Running ${q.total ?? 'all'} QA checks: penny audit, reverse trace, confidential gate` }],
    [28, { agent: 'qa', status: 'qa_fail', message: 'Simulated flag for the demo: SOV sum vs cover total' }],
    [29, { agent: 'improvement', status: 'collab', target: 'qa', huddle: true, message: `Fixing the flag, rerunning ${S.test_jobs ?? 'the'} test jobs` }],
    [37, { agent: 'qa', status: 'done', message: q.total ? `${q.passed}/${q.total} checks pass (last full CI run ${q.date})` : 'All checks pass' }],
    [38, { agent: 'improvement', status: 'done', message: 'Fix verified on every test job' }],
    [40, { agent: 'qa', status: 'collab', target: 'gm', message: 'Self-checks verified: ready for release' }],
    [47, { agent: 'gm', status: 'collab', target: 'admin', message: 'Release to Admin for the client package' }],
    [51, { agent: 'admin', status: 'active', message: 'Client-ready bid + PM summary + package built' }],
    [56, { agent: 'admin', status: 'done', message: 'Bid package delivered. Feedback logged into the rules.' }],
    [60, 'end'],
  ];
}
function runDemo() {
  if (demoTimers.length) { stopDemo(); return; }
  $('demoBtn').textContent = 'Stop demo';
  setCam('overview');
  for (const [t, ev] of demoScript()) {
    demoTimers.push(setTimeout(() => {
      if (ev === 'end') {
        for (const a of Object.values(avatars)) if (a.agent.status === 'ACTIVE') { a.state = 'idle'; goSeat(a); renderLabel(a); }
        stopDemo(); toast('Demo finished'); return;
      }
      applyEvent({ ...ev, at: new Date().toISOString() }, { fromDemo: true });
      if (ev.status === 'done') setTimeout(() => { const a = avatars[ev.agent]; if (a && a.state === 'done') { a.state = 'idle'; renderLabel(a); } }, 4500);
    }, t * 1000 * (reduced ? 0.6 : 1)));
  }
}
function demoSnippet(act) {
  const S = STATS || {}, q = S.qa || {};
  const ev = { qa: { agent: 'qa', status: 'done', message: q.total ? `${q.passed}/${q.total} checks pass (last full CI run ${q.date})` : 'QA status unknown' },
    wind: { agent: 'compliance', status: 'active', message: 'Code + wind audit (live answer in the Codespace)' },
    diff: { agent: 'gm', status: 'active', message: 'Git diff check (live in the Codespace)' },
    bid: { agent: 'bid_desk', status: 'active', message: 'Bid desk: open bids and due dates (live in the Codespace)' } }[act];
  applyEvent({ ...ev, at: new Date().toISOString() }, { fromDemo: true });
}
$('demoBtn').addEventListener('click', runDemo);

// ------------------------------------------------------------------ camera (orbit / pan / zoom, presets)
const cam = { target: new THREE.Vector3(0, 0, -2), r: 70, theta: 0, phi: 0.95, goal: null };
const PRESETS = { overview: [[0, 0, 1.4], 24.5, 0, 0.96], gm: [[0, 2.2, 4.6], 9.5, 0, 1.12], lounge: [[-21, 0.5, -2.5], 13, 0.75, 1.0], free: null };
function focusAgent(id) {
  const d = desks[id]; if (!d) return;
  const g = d.group.position;
  cam.goal = { target: new THREE.Vector3(g.x, 1.4 + d.y, g.z - 0.4), r: 7.5, theta: g.x * -0.02, phi: 1.12 };
  document.querySelectorAll('[data-cam]').forEach((b) => b.classList.remove('on'));
  selected = id;
}
let selected = null;
function feedOpen() { return innerWidth > 820 && !$('feed').classList.contains('closed'); }
function setCam(name, instant) {
  document.querySelectorAll('[data-cam]').forEach((b) => b.classList.toggle('on', b.dataset.cam === name));
  const p = PRESETS[name];
  if (!p) { toast('Free orbit: drag to rotate, right-drag or Shift-drag to pan, scroll or +/- to zoom, arrows or WASD to move'); return; }
  const fit = name === 'overview' ? Math.min(2.6, Math.max(1, 1.45 / (innerWidth / innerHeight))) : 1;   // narrow screens: step back
  const t = new THREE.Vector3(...p[0]); if (name === 'overview' && feedOpen()) t.x -= 3.2;
  cam.goal = { target: t, r: p[1] * fit, theta: p[2], phi: p[3] };
  if (instant) { cam.target.copy(t); cam.r = cam.goal.r; cam.theta = p[2]; cam.phi = p[3]; cam.goal = null; }
}
document.querySelectorAll('[data-cam]').forEach((b) => b.addEventListener('click', () => setCam(b.dataset.cam)));
function applyCam() {
  if (cam.goal) {
    const k = reduced ? 1 : 0.07;
    cam.target.lerp(cam.goal.target, k); cam.r += (cam.goal.r - cam.r) * k; cam.theta += (cam.goal.theta - cam.theta) * k; cam.phi += (cam.goal.phi - cam.phi) * k;
    if (Math.abs(cam.r - cam.goal.r) < 0.03 && cam.target.distanceTo(cam.goal.target) < 0.03) cam.goal = null;
  }
  const s = Math.sin(cam.phi);
  camera.position.set(cam.target.x + cam.r * s * Math.sin(cam.theta), cam.target.y + cam.r * Math.cos(cam.phi), cam.target.z + cam.r * s * Math.cos(cam.theta));
  camera.lookAt(cam.target);
}
const el = renderer.domElement;
let drag = null, moved = 0;
const pointers = new Map();
el.addEventListener('pointerdown', (e) => { el.setPointerCapture(e.pointerId); pointers.set(e.pointerId, [e.clientX, e.clientY]); drag = { x: e.clientX, y: e.clientY, pan: e.button === 2 || e.shiftKey }; moved = 0; });
el.addEventListener('pointermove', (e) => {
  if (!drag) return;
  pointers.set(e.pointerId, [e.clientX, e.clientY]);
  if (pointers.size === 2) {
    const [p1, p2] = [...pointers.values()]; const d = Math.hypot(p1[0] - p2[0], p1[1] - p2[1]);
    if (drag.pinch) cam.r = Math.min(110, Math.max(5, cam.r * drag.pinch / d));
    drag.pinch = d; cam.goal = null; moved += 10; return;
  }
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY; moved += Math.abs(dx) + Math.abs(dy);
  if (moved < 4) return;
  cam.goal = null;
  if (drag.pan) {
    const right = new THREE.Vector3(Math.cos(cam.theta), 0, -Math.sin(cam.theta)), fwd = new THREE.Vector3(Math.sin(cam.theta), 0, Math.cos(cam.theta));
    cam.target.addScaledVector(right, -dx * cam.r * 0.0016).addScaledVector(fwd, -dy * cam.r * 0.0016);
  } else { cam.theta -= dx * 0.006; cam.phi = Math.min(1.45, Math.max(0.25, cam.phi - dy * 0.005)); }
});
el.addEventListener('pointerup', (e) => { pointers.delete(e.pointerId); if (pointers.size === 0) { if (moved < 6) pick(e); drag = null; } });
el.addEventListener('contextmenu', (e) => e.preventDefault());
el.addEventListener('wheel', (e) => { e.preventDefault(); cam.goal = null; cam.r = Math.min(110, Math.max(5, cam.r * (1 + Math.sign(e.deltaY) * 0.08))); }, { passive: false });

const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
function isShown(o) { for (let p = o; p; p = p.parent) if (!p.visible) return false; return true; }
function pick(e) {
  const r = el.getBoundingClientRect();
  ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const hit = ray.intersectObjects(pickables, false).find((h) => isShown(h.object));
  if (!hit) return;
  if (hit.object.userData.agent) { selected = hit.object.userData.agent; openChat(hit.object.userData.agent); }
  else if (hit.object.userData.desk) { selected = hit.object.userData.desk; openInspect(hit.object.userData.desk); }
  else if (hit.object.userData.board) openBoard();
}

// ------------------------------------------------------------------ loop
function resize() {
  renderer.setSize(innerWidth, innerHeight); composer.setSize(innerWidth, innerHeight);
  const pr = renderer.getPixelRatio(); gtao.setSize(innerWidth * pr, innerHeight * pr); smaa.setSize(innerWidth * pr, innerHeight * pr);
  camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
}
const fps = { frames: 0, t0: performance.now(), value: 0 };
addEventListener('resize', resize);
let last = performance.now();
function tick(now) {
  const dt = Math.min(0.05, (now - last) / 1000); last = now;
  for (const a of Object.values(avatars)) {
    let walking = false;
    const p = a.root.position;
    if (a.path.length) {
      const [tx, tz] = a.path[0];
      const dx = tx - p.x, dz = tz - p.z, d = Math.hypot(dx, dz);
      if (d < 0.05) { a.path.shift(); if (!a.path.length && a.onArrive) { const f = a.onArrive; a.onArrive = null; f(); } }
      else { const step = Math.min(d, a.speed * dt); p.x += dx / d * step; p.z += dz / d * step; a.root.rotation.y = Math.atan2(dx, dz); walking = true; }
    }
    p.y += (heightAt(p.x, p.z) - p.y) * Math.min(1, dt * 12);
    a.phase += dt * (walking ? 9 : 4);
    const d = desks[a.agent.id];
    const atSeat = !walking && Math.hypot(p.x - d.seat[0], p.z - d.seat[1]) < 0.2;
    const seated = atSeat;   // Gaizka sits at his command desk too, as on the reference board
    const typing = seated && (a.state === 'active' || a.state === 'error');
    a.seat += ((seated ? 1 : 0) - a.seat) * Math.min(1, dt * 8);
    const talking = !walking && !seated && a.state === 'collab';
    play(a.ch, walking ? 'Walk' : talking ? 'Interact' : 'Idle_Neutral');
    a.ch.mixer.timeScale = walking ? a.speed / 2.2 : 1;
    animate(a.ch, dt);
    // Gaizka presents with an open hand now and then (and while he talks in the dialogue box), not all the time
    let gesture = false;
    if (a.agent.id === 'gm' && atSeat && !typing) {
      if (now > a.nextGesture) { a.gestureUntil = now + 3500; a.nextGesture = now + 11000 + Math.random() * 7000; }
      gesture = now < a.gestureUntil || (talk.id === 'gm' && talk.state === 'talking');
    }
    overlay(a.ch, { seat: a.seat, typing, gesture, t: now / 1000 + a.phase, dt });
    if (!demoTimers.length && a.agent.status === 'ACTIVE' && a.agent.id !== 'gm' && a.state === 'idle' && !a.path.length && now > a.nextRoam && !reduced) {
      a.nextRoam = now + 35000 + Math.random() * 45000;
      if (atSeat) {
        a.bubble = 'Coffee break'; a.bubbleUntil = now + 4000; renderLabel(a);
        walkTo(a, spotNear(LOUNGE, Math.floor(Math.random() * 6), 6, 1.7), () => { faceTowards(a, LOUNGE[0], LOUNGE[1]); setTimeout(() => { if (a.state === 'idle') goSeat(a); }, 4000 + Math.random() * 4000); });
      }
    }
    const on = a.state === 'active' || a.state === 'collab' || a.state === 'qa_fail' || a.state === 'error';
    if (d.ring) { d.ring.material.color.setHex(STATE_COLOR[a.state] || STATE_COLOR.idle); d.ring.material.opacity = on ? 0.45 + Math.sin(now / 250) * 0.3 : (a.state === 'done' ? 0.5 : 0); }
    (d.cards || []).forEach((c, i) => { c.position.y = c.userData.base + Math.sin(now / 900 + i * 1.7) * (on ? 0.12 : 0.05); });
    if (a.bubble && now > a.bubbleUntil) { a.bubble = ''; renderLabel(a); }
  }
  for (const f of flows) {
    const a = avatars[f.agent]; const busy = a && (a.state === 'active' || a.state === 'collab' || a.state === 'qa_fail');
    f.phase = (f.phase + dt * (busy ? 0.5 : 0.1)) % 1;
    f.pulses.forEach((p, i) => { const [x, z] = pointAt(f.pts, ((f.phase + i / f.pulses.length) % 1) * f.len); p.position.x = x; p.position.z = z; p.scale.setScalar(busy ? 1.5 : 1); });
    f.mat.opacity = busy ? 1 : 0.7;
  }
  if (holo.building) { holo.building.rotation.y += dt * 0.5; holo.screens.forEach((s, i) => { s.position.y = s.userData.base + Math.sin(now / 1100 + i * 2) * 0.05; }); }
  for (const dr of drones) { dr.position.y = 2.9 + Math.sin(now / 600) * 0.08; dr.children.forEach((c) => { if (c.userData.spin) c.rotation.y += dt * 30; }); }
  for (const s of spinners) s.rotation.y += dt * 0.9;
  updateArcs(now);
  controls.update(dt);
  if (visitor) { animate(visitor.ch, dt); }
  applyCam();
  if (QUALITY === 'low') renderer.render(scene, camera); else composer.render(dt);
  renderPortrait(now);
  fps.frames++; if (now - fps.t0 > 1000) { fps.value = Math.round(fps.frames * 1000 / (now - fps.t0)); fps.frames = 0; fps.t0 = now; }
  placeLabels();
  requestAnimationFrame(tick);
}

// ------------------------------------------------------------------ stats chips + live events
function renderStats() {
  const S = STATS || {}, q = S.qa, ag = S.agents || {};
  const chips = [
    S.engine_version && `Engine <b>${esc(S.engine_version)}</b>`,
    q && `QA <b>${esc(q.passed)}/${esc(q.total)}</b> · ${esc(q.lane)} lane · ${esc(q.date)}`,
    S.sourced_rates != null && `<b>${esc(S.sourced_rates)}</b> Company-sourced rates`,
    S.test_jobs != null && `<b>${esc(S.test_jobs)}</b> test jobs`,
    ag.total && `<b>${esc(ag.active)}</b> active · <b>${esc(ag.next)}</b> next`,
  ].filter(Boolean);
  $('stats').innerHTML = chips.map((c) => `<span class="chip">${c}</span>`).join('');
  if (ag.total) $('subtitle').textContent = `${ag.total} AI roles · starter kit`;
  $('mode').textContent = STATIC ? 'Hosted demo · live chat runs in the Codespace or with npm run office' : LIVE ? 'Live · chat runs Claude Code on your login' : 'Server offline · demo only';
}
function connectEvents() {
  if (!LIVE) return;
  const es = new EventSource('/events');
  es.onmessage = (m) => { try { applyEvent(JSON.parse(m.data)); } catch { /* ignore */ } };
  es.addEventListener('chat', (m) => { try { onChatStream(JSON.parse(m.data)); } catch { /* ignore */ } });
}

// ------------------------------------------------------------------ walk mode visitor, help, quality
let visitor = null;
function makeVisitor() {
  const ch = makeCharacter('visitor'); const root = new THREE.Group(); root.add(ch.model);
  root.position.set(0, 0, 11.5); root.scale.setScalar(S); scene.add(root);
  visitor = { root, ch }; return visitor;
}
function removeVisitor() { if (visitor) { scene.remove(visitor.root); visitor = null; } }
function animateVisitor(v, moving) { play(v.ch, moving ? 'Walk' : 'Idle'); }
const solids = [];
function buildSolids() {
  for (const [id, d] of Object.entries(desks)) {
    const g = d.group.position;
    if (id === 'gm') { const k = GM_SCALE / 1.4; solids.push([g.x - 3.3 * k, g.z - 2.8 * k, g.x + 3.3 * k, g.z + 1.6 * k]); }
    else if (id === 'compliance') solids.push([STAGE.x - STAGE.r, STAGE.z - STAGE.r, STAGE.x + STAGE.r, STAGE.z + STAGE.r]);
    else solids.push([g.x - 1.25 * S, g.z - 0.6 * S, g.x + 1.25 * S, g.z + 0.6 * S]);
  }
  solids.push([HUDDLE[0] - 1.3, HUDDLE[1] - 1.3, HUDDLE[0] + 1.3, HUDDLE[1] + 1.3]);
}
let controls;
function toggleHelp(force) { const h = $('help'); h.hidden = force === undefined ? !h.hidden : !force; try { localStorage.setItem('est-office-help', h.hidden ? 'off' : 'on'); } catch { /* none */ } }
function setQuality(q) {
  QUALITY = q; applyQuality();
  document.querySelectorAll('[data-q]').forEach((b) => b.classList.toggle('on', b.dataset.q === q));
  try { localStorage.setItem('est-office-quality', q); } catch { /* none */ }
}

// ------------------------------------------------------------------ boot
// ------------------------------------------------------------------ boot
(async function boot() {
  await loadData();
  if (!ROSTER.agents.length) { $('loadMsg').textContent = 'Could not load the roster.'; return; }
  try { await Promise.all(['500 20px Montserrat', '600 20px Montserrat', '700 20px Montserrat', '800 20px Montserrat', '400 16px Roboto'].map((f) => document.fonts.load(f))); } catch { /* system font fallback */ }
  try { await prepare((f) => { $('loadBar').style.width = Math.round(f * 100) + '%'; }); }
  catch (e) { $('loadMsg').textContent = 'Could not load the 3D staff: ' + e.message; return; }
  buildStage(); buildHuddle(); buildLounge(); buildSideProps(); buildBoard(); buildBrandWall();
  ROSTER.agents.forEach(makeDesk);
  buildFlows();
  ROSTER.agents.forEach(makeAvatar);
  ROSTER.agents.forEach(makeSign);
  ROSTER.agents.forEach((a) => renderLabel(avatars[a.id]));
  for (const a of ROSTER.agents) $('feedFilter').insertAdjacentHTML('beforeend', `<option value="${esc(a.id)}">${esc(a.name)}</option>`);
  buildSolids();
  controls = initControls({ cam, camera, dom: renderer.domElement, bounds: { minX: -W + 1, maxX: W - 1, minZ: BACK + 1, maxZ: FRONT - 1 },
    avatars, desks, setCam, focusAgent, openChat, openInspect, toast, solids, selected: () => selected,
    closePanels: () => { closeTalk(); $('chat').hidden = true; $('inspect').hidden = true; $('drawer').hidden = true; $('help').hidden = true; },
    makeVisitor, removeVisitor, animateVisitor, toggleHelp,
    onWalkMode: (on) => { $('walkBtn').classList.toggle('on', on); document.body.classList.toggle('walking', on); if (on) cam.goal = { target: new THREE.Vector3(0, 1.1, 11.5), r: 8, theta: 0, phi: 1.05 }; },
    onNearDesk: (id) => { const n = $('nearDesk'); if (id && avatars[id]) { n.innerHTML = `Press <kbd>Enter</kbd> to talk to <b>${esc(avatars[id].agent.sign || avatars[id].agent.name)}</b>`; n.hidden = false; } else n.hidden = true; } });
  $('walkBtn').addEventListener('click', () => controls.toggleWalk());
  $('helpBtn').addEventListener('click', () => toggleHelp());
  $('helpClose').addEventListener('click', () => toggleHelp(false));
  document.querySelectorAll('[data-q]').forEach((b) => b.addEventListener('click', () => setQuality(b.dataset.q)));
  setQuality(QUALITY);
  try { if (localStorage.getItem('est-office-help') === 'on' && innerWidth > 820) toggleHelp(true); } catch { /* none */ }
  try { const lv = sessionStorage.getItem('est-office-level'); if (lv) { LEVEL = lv; $('chatLevel').value = lv; $('chat').dataset.level = lv; } } catch { /* none */ }
  renderStats(); feedEmpty();
  resize(); setCam('overview');
  $('loading').classList.add('done'); setTimeout(() => $('loading').remove(), 600);
  connectEvents();
  refreshWork(); refreshBoard(); if (LIVE) setInterval(() => { refreshWork(); refreshBoard(); }, 60000);
  if (!LIVE && !STATIC) toast('Office server not reachable: Demo Mode still works');
  window.__office = { WORK: () => WORK, BOARD: () => BOARD, SNAP: () => SNAP, openBoard, openBriefing, openReview, gtao, bloom, avatars, desks, applyEvent, runDemo, stopDemo, setCam, focusAgent, openChat, openInspect, openFullChat, closeTalk, talk, cam, controls, setQuality, fps: () => fps.value, STATIC: () => STATIC, LIVE: () => LIVE };
  requestAnimationFrame(tick);
  if (/[?&]demo=1/.test(location.search) || location.hash === '#demo') runDemo();
})();
