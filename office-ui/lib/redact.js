'use strict';
// Confidential filter for everything the office shows (feed, chat replies, git status, file names).
// Same rule as the engine's release gate: the private the calibration job benchmark amounts and the other GCs' names never
// appear. The fingerprints are NOT copied here: they are read from engine/confidential_gate.py and
// engine/repo_confidential_scan.py at start-up, so the office always follows the engine's current list.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const ENGINE = path.resolve(__dirname, '..', '..', 'engine');
const MASK = '[confidential]';

function load(engineDir = ENGINE) {
  const gate = fs.readFileSync(path.join(engineDir, 'confidential_gate.py'), 'utf8');
  const scan = fs.readFileSync(path.join(engineDir, 'repo_confidential_scan.py'), 'utf8');
  const salt = (gate.match(/^SALT\s*=\s*"([^"]*)"/m) || [])[1];
  const block = (gate.match(/^FINGERPRINTS\s*=\s*\{([\s\S]*?)\}/m) || [])[1] || '';
  const fps = new Set(block.match(/[0-9a-f]{24}/g) || []);
  const nameBlock = (scan.match(/^NAME_FP\s*=\s*\{([^}]*)\}/m) || [])[1] || '';
  const names = new Set(nameBlock.match(/[0-9a-f]{24}/g) || []);
  const wordingSrc = (gate.match(/^WORDING\s*=\s*re\.compile\(r"((?:[^"\\]|\\.)*)"/m) || [])[1];
  if (!salt || fps.size === 0 || names.size === 0 || !wordingSrc) {
    // Fail closed: without the engine's list the office cannot clear anything.
    throw new Error('confidential filter: could not read the fingerprints from the engine');
  }
  return { salt, fps, names, wording: new RegExp(wordingSrc, 'gi') };
}

let CFG = null;
function cfg() { return CFG || (CFG = load()); }

const sha = (s) => crypto.createHash('sha256').update(s).digest('hex').slice(0, 24);
const fpAmount = (c, v) => sha(c.salt + Number(v).toFixed(2));

const AMOUNT = /\$?\s?(\d{1,3}(?:,\d{3})+|\d{4,})(\.\d{2})?(?!\d)/g;   // same pattern as confidential_gate.AMOUNT
const SHORT_K = /\$\s?(\d{3}(?:\.\d)?)\s?[kK]\b/g;
const WORD = /[A-Za-z]{5,}/g;

/** Returns {text, hits}: text with every confidential amount, 'k' form, comparison wording and GC name masked. */
function redact(input) {
  if (input === null || input === undefined) return { text: input, hits: 0 };
  const c = cfg();
  let hits = 0;
  let t = String(input);
  t = t.replace(AMOUNT, (m, a, d) => {
    const v = parseFloat(a.replace(/,/g, '') + (d || ''));
    if (Number.isFinite(v) && c.fps.has(fpAmount(c, v))) { hits++; return MASK; }
    return m;
  });
  t = t.replace(SHORT_K, (m, a) => {
    if (c.fps.has(fpAmount(c, parseFloat(a) * 1000))) { hits++; return MASK; }
    return m;
  });
  c.wording.lastIndex = 0;
  t = t.replace(c.wording, () => { hits++; return MASK; });
  t = t.replace(WORD, (w) => {
    if (c.names.has(sha(c.salt + w.toLowerCase()))) { hits++; return MASK; }
    return w;
  });
  return { text: t, hits };
}

const clean = (s) => redact(s).text;

/** Deep-clean every string in a JSON-able value. */
function cleanDeep(v) {
  if (typeof v === 'string') return clean(v);
  if (Array.isArray(v)) return v.map(cleanDeep);
  if (v && typeof v === 'object') {
    const o = {};
    for (const [k, x] of Object.entries(v)) o[k] = cleanDeep(x);
    return o;
  }
  return v;
}

/** Positive control, like confidential_gate.selftest(): a planted fingerprinted amount must be masked. */
function selftest() {
  const c = cfg();
  let planted = null;
  for (let k = 100000; k < 1000000; k += 500) if (c.fps.has(fpAmount(c, k))) { planted = k; break; }
  const neutral = redact('Total $654,321.00 and $12,345');
  const caught = planted !== null && redact(`compare $${planted.toLocaleString('en-US')}.00`).hits === 1;
  return { ok: neutral.hits === 0 && caught, planted: planted !== null };
}

module.exports = { redact, clean, cleanDeep, selftest, load, MASK };
