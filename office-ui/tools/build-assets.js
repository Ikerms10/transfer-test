#!/usr/bin/env node
// Builds the character files the office loads from the Quaternius "Ultimate Modular Men / Women" packs (CC0).
// Keeps only the animation clips the office uses, drops props (pistol, sword) and quantizes the meshes.
// Usage: node tools/build-assets.js <folder holding Male/*.glb and Female/*.glb>
'use strict';
const path = require('path');
const fs = require('fs');
(async () => {
  const { NodeIO } = await import('@gltf-transform/core');
  const { ALL_EXTENSIONS } = await import('@gltf-transform/extensions');
  const { prune, dedup, resample, quantize } = await import('@gltf-transform/functions');
  const src = process.argv[2];
  if (!src) { console.error('usage: node tools/build-assets.js <models folder>'); process.exit(2); }
  const out = path.join(__dirname, '..', 'public', 'assets', 'chars');
  fs.mkdirSync(out, { recursive: true });
  const KEEP = new Set(['Idle', 'Idle_Neutral', 'Walk', 'Wave', 'Interact']);
  const OUTFITS = ['Male/Suit', 'Male/Casual_2', 'Male/Worker', 'Female/Suit', 'Female/Casual'];
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
  for (const o of OUTFITS) {
    const doc = await io.read(path.join(src, o + '.glb'));
    for (const a of doc.getRoot().listAnimations()) if (!KEEP.has(a.getName())) a.dispose();
    for (const n of doc.getRoot().listNodes()) if (/Pistol|Sword|Backpack/i.test(n.getName())) n.dispose();
    // no meshopt: its decoder needs WebAssembly, which strict page CSPs (and some hosts) block
    await doc.transform(resample(), dedup(), prune(), quantize());
    const name = o.replace('/', '_') + '.glb';
    await io.write(path.join(out, name), doc);
    console.log(name, (fs.statSync(path.join(out, name)).size / 1024).toFixed(0), 'KB');
  }
})().catch((e) => { console.error(e); process.exit(1); });
