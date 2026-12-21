# Third-party assets

| What | Where | Licence | Source |
|---|---|---|---|
| Staff characters (5 outfits, rigged, Idle / Walk / Wave / Interact clips) | `public/assets/chars/*.glb` | CC0 1.0 (public domain) | Quaternius, "Ultimate Modular Men" and "Ultimate Modular Women" packs, taken from the public mirror in GitHub repo `LuanDucate/Ducz.CharacterCreator` (`public/models`) |
| three.js r170 | bundled into `public/build/app.js` by esbuild | MIT | npm `three@0.170.0` |

The `.glb` files were reduced with `tools/build-assets.js` (`npm run build:assets -- <models dir>`): unused clips and
props removed, keyframes resampled, geometry de-duplicated and quantized. No mesh compression, so the page needs no
WebAssembly decoder. Gaizka's hair, brows, smile and headset are drawn in code (`src/chars.js`) on top of the suit model.
