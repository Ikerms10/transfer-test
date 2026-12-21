// Builds public/build/app.js with esbuild when it is missing or older than src/.
'use strict';
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const root = path.join(__dirname, '..');
const out = path.join(root, 'public', 'build', 'app.js');
function newest(dir) {
  let t = 0;
  for (const f of fs.readdirSync(dir)) {
    const s = fs.statSync(path.join(dir, f));
    t = Math.max(t, s.isDirectory() ? newest(path.join(dir, f)) : s.mtimeMs);
  }
  return t;
}
const stale = !fs.existsSync(out) || fs.statSync(out).mtimeMs < newest(path.join(root, 'src'));
if (stale) {
  const bin = path.join(root, 'node_modules', '.bin', 'esbuild');
  if (!fs.existsSync(bin)) { console.error('Run `npm ci` first (esbuild missing).'); process.exit(1); }
  execFileSync(bin, ['src/main.js', '--bundle', '--format=esm', '--minify', '--sourcemap', '--outfile=public/build/app.js'], { cwd: root, stdio: 'inherit' });
}
