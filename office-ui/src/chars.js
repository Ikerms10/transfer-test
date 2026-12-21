// Characters: Quaternius "Ultimate Modular Men / Women" (CC0), rigged + animated glTF. One file per outfit,
// cloned per agent with SkeletonUtils, recoloured per agent, posed on top of the clip (sit, type, gesture).
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';

const cache = new Map();
let baseUrl = 'assets/chars/';
export function setAssetBase(u) { baseUrl = u; }
function b64ToBuffer(b64) {
  const bin = atob(b64); const u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return u.buffer;
}
function loadOne(loader, outfit) {
  const inline = window.OFFICE_ASSETS && window.OFFICE_ASSETS[outfit];   // hosted single-file build: base64, parsed in memory (no fetch)
  if (inline) return new Promise((res, rej) => loader.parse(b64ToBuffer(inline), '', res, rej));
  return loader.loadAsync(`${baseUrl}${outfit}.glb`);
}
export function loadOutfits(names, onProgress) {
  const loader = new GLTFLoader();
  let done = 0;
  return Promise.all(names.map((n) => {
    if (!cache.has(n)) cache.set(n, loadOne(loader, n).then((g) => { onProgress?.(++done / names.length); return g; }));
    return cache.get(n);
  }));
}

// Company staff polos, from the company photos on example.com (red, white, logo blue, gray; field crew in safety green).
export const EST_POLO = { red: 0xd32f2f, white: 0xf3f4f6, blue: 0x1F4E79, gray: 0x9aa1ab, hivis: 0xc6ea3c };
// Look per agent: office leads in suits, staff in Company polos, field roles in hi-vis.
const SKIN = { fair: 0xf2c9a6, light: 0xe8b48c, tan: 0xc98d5f, brown: 0x94603d, dark: 0x6b4128 };
export const LOOKS = {
  gm:            { outfit: 'Male_Suit', skin: 'fair', colors: { Suit: 0x1a2a5e, Tie: 0xe0b225, White: 0xffffff }, gaizka: true },
  compliance:    { outfit: 'Male_Suit', skin: 'light', colors: { Suit: 0x243a6b, Tie: 0xc9a227, Hair: 0x4a3222 } },
  accounting:    { outfit: 'Male_Suit', skin: 'fair', colors: { Suit: 0x5b6b84, Tie: 0x1d3a8a, Hair: 0x6b4a2e } },
  bid_desk:      { outfit: 'Male_Suit', skin: 'light', colors: { Suit: 0x22314f, Tie: 0x8a1c22, Hair: 0x2b1d14 } },
  procurement:   { outfit: 'Male_Casual_2', skin: 'brown', colors: { LightBrown: EST_POLO.red, LightBlue: 0x34435e, Hair: 0x1d1410 }, polo: true },
  estimating:    { outfit: 'Male_Casual_2', skin: 'fair', colors: { LightBrown: EST_POLO.white, LightBlue: 0x3b4a66, Hair: 0x5a3b22 }, polo: true },
  improvement:   { outfit: 'Male_Casual_2', skin: 'light', colors: { LightBrown: EST_POLO.blue, LightBlue: 0x3a3f4a, Hair: 0x3a281a }, polo: true },
  data_tracking: { outfit: 'Male_Casual_2', skin: 'tan', colors: { LightBrown: EST_POLO.gray, LightBlue: 0x3b4a66, Hair: 0x2b1d14 }, headset: true, polo: true },
  scheduling:    { outfit: 'Male_Worker', skin: 'dark', colors: { Worker_Yellow: EST_POLO.hivis, Worker_Vest: 0xff7a1a } },
  safety:        { outfit: 'Male_Worker', skin: 'tan', colors: { Worker_Yellow: EST_POLO.hivis, Worker_Vest: 0xff7a1a } },
  pm:            { outfit: 'Female_Suit', skin: 'fair', colors: { Black: 0x1f2433, Hair_Brown: 0x4a2c1a, Hair_Blond: 0x4a2c1a } },
  admin:         { outfit: 'Female_Casual', skin: 'light', colors: { White: EST_POLO.red, Orange: 0x2a2f3a, Hair_Brown: 0x3a2416, Hair_Blond: 0x3a2416 }, headset: true, polo: true },
  warranty:      { outfit: 'Female_Casual', skin: 'tan', colors: { White: EST_POLO.white, Orange: 0x4a4f5c, Hair_Brown: 0x2b1a10, Hair_Blond: 0x2b1a10 }, polo: true },
  visitor:       { outfit: 'Male_Casual_2', skin: 'light', colors: { LightBrown: 0xE0A526, LightBlue: 0x1a2a5e, Hair: 0x3a281a } },
  qa:            { outfit: 'Female_Casual', skin: 'dark', colors: { White: EST_POLO.blue, Orange: 0x2a2f3a, Hair_Brown: 0x140d08, Hair_Blond: 0x140d08 }, polo: true },
};
export const OUTFITS = [...new Set(Object.values(LOOKS).map((l) => l.outfit))];

export function makeCharacter(id, opts = {}) {
  const L = LOOKS[id] || LOOKS.estimating;
  const gltf = cache.get(L.outfit + ':done');
  if (!gltf) throw new Error('outfit not loaded: ' + L.outfit);
  const model = SkeletonUtils.clone(gltf.scene);
  const bones = {};
  model.traverse((o) => {
    if (o.isBone) bones[o.name] = o;
    if (o.isMesh) {
      o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false;
      const name = o.material.name;
      const m = o.material.clone();
      m.roughness = 0.62; m.metalness = 0.0; m.flatShading = true;
      if (name === 'Skin' || name === 'Skin_Darker') m.color.setHex(name === 'Skin' ? SKIN[L.skin] : new THREE.Color(SKIN[L.skin]).multiplyScalar(0.85).getHex());
      if (L.colors[name] != null) m.color.setHex(L.colors[name]);
      if (opts.ghost) { m.transparent = true; m.opacity = 0.7; }
      o.material = m;
      if (L.gaizka && name === 'Hair') o.visible = false;   // replaced by his long wavy hair
    }
  });
  const mixer = new THREE.AnimationMixer(model);
  const clips = Object.fromEntries(gltf.animations.map((c) => [c.name, c]));
  const actions = {};
  for (const n of ['Idle', 'Idle_Neutral', 'Walk', 'Wave', 'Interact']) if (clips[n]) actions[n] = mixer.clipAction(clips[n]);
  const head = bones.Head;
  if (L.gaizka) gaizkaHair(head);
  if (L.headset || L.gaizka) headset(head);
  if (L.gaizka) smile(head);
  if (L.polo && bones.Chest) chestLogo(bones.Chest);
  // rest pose of every bone the pose layer touches, restored before each mixer update so the layer never stacks
  // on last frame's result (that stacking made arms spin whenever a clip had no track for a bone)
  const rest = POSE_BONES.filter((n) => bones[n]).map((n) => [bones[n], bones[n].quaternion.clone()]);
  const ch = { id, model, mixer, actions, bones, current: null, look: L, rest, w: { seat: 0, typing: 0, gesture: 0, idleArms: 0 } };
  play(ch, 'Idle', 0);
  return ch;
}
// load + register so makeCharacter can use the parsed result synchronously
export async function prepare(onProgress) {
  const gs = await loadOutfits(OUTFITS, onProgress);
  OUTFITS.forEach((n, i) => cache.set(n + ':done', gs[i]));
}
const POSE_BONES = ['UpperLegL', 'UpperLegR', 'LowerLegL', 'LowerLegR', 'UpperArmL', 'UpperArmR', 'LowerArmL', 'LowerArmR', 'Head'];
/** Every frame, instead of mixer.update(dt): reset the posed bones, run the clip; then the caller applies overlay(). */
export function animate(ch, dt) {
  for (const [b, q0] of ch.rest) b.quaternion.copy(q0);
  ch.mixer.update(Math.min(dt, 0.05));
}
export function play(ch, name, fade = 0.3) {
  const a = ch.actions[name] || ch.actions.Idle;
  if (ch.current === a) return;
  a.reset().setEffectiveWeight(1).fadeIn(fade).play();
  if (ch.current) ch.current.fadeOut(fade);
  ch.current = a;
}

// Procedural layer on top of the clip, run after mixer.update(). seat: 0..1 blend, typing: bool, t: seconds.
// Rotations are applied about the character's own side axis in world space, so they work whatever the bone's
// local axes are.
const q = new THREE.Quaternion(), pq = new THREE.Quaternion(), side = new THREE.Vector3(), mq = new THREE.Quaternion();
const fwd = new THREE.Vector3();
function pitch(ch, bone, ang, axis = side) {
  if (!bone || !ang) return;
  bone.parent.updateWorldMatrix(true, false);
  bone.parent.getWorldQuaternion(pq);
  q.setFromAxisAngle(axis, ang);
  bone.quaternion.premultiply(pq.clone().invert().multiply(q).multiply(pq));
  bone.updateMatrixWorld(true);
}
function yaw(bone, ang) { if (bone && ang) bone.rotateY(ang); }
export function overlay(ch, { seat = 0, typing = false, gesture = false, t = 0, dt = 0.016 }) {
  const B = ch.bones, w = ch.w;
  // every pose eases in and out (no snapping), and all angles stay bounded
  const ease = (k, goal, rate) => { w[k] += (goal - w[k]) * Math.min(1, dt * rate); if (Math.abs(goal - w[k]) < 1e-3) w[k] = goal; };
  ease('seat', THREE.MathUtils.clamp(seat, 0, 1), 8);
  ease('typing', typing ? 1 : 0, 5);
  ease('gesture', gesture ? 1 : 0, 3);
  ease('idleArms', !typing && seat > 0.5 ? 1 : 0, 5);
  ch.model.getWorldQuaternion(mq); side.set(1, 0, 0).applyQuaternion(mq); fwd.set(0, 0, 1).applyQuaternion(mq);
  const s = w.seat, ty = w.typing, ia = w.idleArms * (1 - ty), g = w.gesture;
  ch.model.position.y = -0.37 * s;
  if (s > 0) {
    pitch(ch, B.UpperLegL, -1.5 * s); pitch(ch, B.UpperLegR, -1.5 * s);
    pitch(ch, B.LowerLegL, 1.5 * s); pitch(ch, B.LowerLegR, 1.5 * s);
  }
  const k = Math.sin(t * 9) * 0.06, k2 = Math.cos(t * 8) * 0.06;
  const up = -0.55 * ty - 0.42 * ia;
  const loL = (-0.75 + k) * ty - 0.85 * ia, loR = (-0.75 + k2) * ty - 0.85 * ia;
  pitch(ch, B.UpperArmL, up * (1 - g) + (-0.55 + Math.sin(t * 0.9) * 0.05) * g);   // Gaizka presenting: arm forward,
  if (g > 0) pitch(ch, B.UpperArmL, 0.6 * g, fwd);                                   // out to his side,
  pitch(ch, B.LowerArmL, loL * (1 - g) + (-1.1 + Math.sin(t * 1.3) * 0.08) * g);   // forearm up, palm open
  pitch(ch, B.UpperArmR, up * (1 - g) - 0.35 * g);
  pitch(ch, B.LowerArmR, loR * (1 - g) - 0.7 * g);
  pitch(ch, B.Head, 0.15 * ty);
  yaw(B.Head, Math.sin(t * 0.7) * 0.12 * ty + Math.sin(t * 0.3) * 0.2 * ia);
}

// ---------------------------------------------------------------- Gaizka's hair, headset, smile
const HAIR = 0x1f150e;
function hairMat() { return new THREE.MeshStandardMaterial({ color: HAIR, roughness: 0.8, metalness: 0 }); }
function blob(parent, m, x, y, z, sx, sy, sz, rx = 0, rz = 0) {
  const g = new THREE.IcosahedronGeometry(1, 2);
  const o = new THREE.Mesh(g, m); o.position.set(x, y, z); o.scale.set(sx, sy, sz); o.rotation.set(rx, 0, rz);
  o.castShadow = true; parent.add(o); return o;
}
function gaizkaHair(head) {
  const g = new THREE.Group(); g.name = 'GaizkaHair'; head.add(g);
  const m = hairMat();
  // close crown with a centre part
  for (const sx of [-1, 1]) blob(g, m, sx * 0.055, 0.2, -0.005, 0.1, 0.055, 0.145, 0, -sx * 0.32);
  blob(g, m, 0, 0.17, -0.06, 0.135, 0.08, 0.12);
  // fringe swept off the forehead to each side
  for (const sx of [-1, 1]) blob(g, m, sx * 0.085, 0.185, 0.085, 0.06, 0.035, 0.05, 0.25, -sx * 0.5);
  // long wavy side locks down to the jaw / shoulders, three strands a side, alternately tilted
  for (const sx of [-1, 1]) for (let i = 0; i < 3; i++) {
    blob(g, m, sx * (0.112 + i * 0.006), 0.05 - i * 0.012, 0.05 - i * 0.062, 0.042, 0.14, 0.048, 0, sx * (i % 2 ? 0.14 : -0.06));
    blob(g, m, sx * (0.12 + i * 0.008), -0.08 - i * 0.01, 0.035 - i * 0.062, 0.046, 0.06, 0.05, 0, sx * (i % 2 ? -0.35 : 0.3));   // the curl at the ends
  }
  // back mass to the nape
  blob(g, m, 0, 0.03, -0.1, 0.125, 0.15, 0.07);
  blob(g, m, 0, -0.09, -0.09, 0.115, 0.06, 0.06);
  return g;
}
let logoTex = null;
function chestLogo(chest) {   // small Company mark on the polo, as on the staff shirts in the company photos
  if (!logoTex) {
    const cv = document.createElement('canvas'); cv.width = 64; cv.height = 48; const g = cv.getContext('2d');
    logoTex = new THREE.CanvasTexture(cv); logoTex.colorSpace = THREE.SRGBColorSpace;
  }
  const m = new THREE.Mesh(new THREE.PlaneGeometry(0.075, 0.056), new THREE.MeshBasicMaterial({ map: logoTex }));
  m.position.set(CHEST_LOGO.x, CHEST_LOGO.y, CHEST_LOGO.z); chest.add(m);
}
export const CHEST_LOGO = { x: 0.07, y: 0.05, z: 0.13 };
function headset(head) {
  const m = new THREE.MeshStandardMaterial({ color: 0x1c2230, roughness: 0.4, metalness: 0.3 });
  const band = new THREE.Mesh(new THREE.TorusGeometry(0.135, 0.012, 8, 24, Math.PI), m); band.position.set(0, 0.11, 0.0); head.add(band);
  for (const sx of [-1, 1]) { const c = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.035, 16), m); c.rotation.z = Math.PI / 2; c.position.set(sx * 0.135, 0.06, 0.0); head.add(c); }
  const boom = new THREE.Mesh(new THREE.CylinderGeometry(0.006, 0.006, 0.15, 6), m); boom.position.set(-0.11, 0.0, 0.07); boom.rotation.set(1.2, 0, 0.6); head.add(boom);
  const mic = new THREE.Mesh(new THREE.SphereGeometry(0.016, 10, 8), m); mic.position.set(-0.06, -0.025, 0.125); head.add(mic);
}
function smile(head) {
  const mouth = new THREE.Mesh(new THREE.CircleGeometry(0.034, 16, Math.PI * 1.08, Math.PI * 0.84), new THREE.MeshBasicMaterial({ color: 0x4a1515 }));
  mouth.position.set(0, 0.02, 0.118); head.add(mouth);
  const teeth = new THREE.Mesh(new THREE.PlaneGeometry(0.05, 0.011), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  teeth.position.set(0, 0.015, 0.119); head.add(teeth);
  const browM = new THREE.MeshStandardMaterial({ color: HAIR, roughness: 0.8 });   // thick dark brows, as on the board
  for (const sx of [-1, 1]) {
    const b = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.008, 0.01), browM);
    b.position.set(sx * 0.04, 0.142, 0.108); b.rotation.z = sx * -0.12; head.add(b);
  }
}
