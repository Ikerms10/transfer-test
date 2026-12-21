'use strict';
// 2.5 engine feed for the office: desks' latest work (with citations), the job board, Gaizka's briefing, roof review.
// Everything comes from engine/office_feed.py and engine/roof_review.py (read-only, except a confirmed roof review,
// which the engine itself validates: no typed numbers, slope picked from printed text, job lock respected).
const { execFile } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const ENGINE = process.env.OFFICE_ENGINE_DIR || path.resolve(__dirname, '..', '..', 'engine');
const SLUG = /^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$/;
const cache = new Map();

function py(args, { timeout = 120000, python = process.env.PYTHON || 'python3' } = {}) {
  return new Promise((resolve) => {
    execFile(python, args, { cwd: ENGINE, timeout, maxBuffer: 8 * 1024 * 1024, env: { ...process.env, OMP_THREAD_LIMIT: '1' } },
      (err, out) => {
        let j = null;
        const txt = String(out || '').trim();
        try { j = JSON.parse(txt); } catch { try { j = JSON.parse(txt.split('\n').pop()); } catch { /* not json */ } }
        if (!j) j = { error: err ? `engine feed failed: ${String(err.message).slice(0, 200)}` : 'engine feed gave no JSON' };
        resolve(j);
      });
  });
}

async function feed(cmd, ttlMs = 15000) {
  if (!['work', 'board', 'briefing', 'whoami'].includes(cmd)) return { error: 'unknown feed' };
  const c = cache.get(cmd);
  if (c && Date.now() - c.at < ttlMs) return c.data;
  const data = await py(['office_feed.py', cmd]);
  cache.set(cmd, { at: Date.now(), data });
  return data;
}

function reviewShow(slug) {
  if (!SLUG.test(slug || '')) return Promise.resolve({ error: 'bad job slug' });
  return py(['roof_review.py', 'show', slug]);
}

function reviewApply(slug, decisions) {
  if (!SLUG.test(slug || '')) return Promise.resolve({ error: 'bad job slug' });
  if (!Array.isArray(decisions) || decisions.length > 60) return Promise.resolve({ error: 'decisions must be a list' });
  const f = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'est-review-')), 'decisions.json');
  fs.writeFileSync(f, JSON.stringify(decisions));
  cache.delete('work'); cache.delete('board');
  return py(['roof_review.py', 'apply', slug, f]);
}

/** Path of an AUTO roof picture of a job, or null (name must be <sheet>-AUTO.png inside the job's map folder). */
function reviewPicture(jobsRoot, slug, name) {
  if (!SLUG.test(slug || '') || !/^[A-Za-z0-9._-]{1,60}-AUTO\.png$/.test(name || '')) return null;
  const dir = path.join(jobsRoot, slug, 'map', 'map_assist');
  const f = path.normalize(path.join(dir, name));
  return f.startsWith(dir + path.sep) && fs.existsSync(f) ? f : null;
}

module.exports = { feed, reviewShow, reviewApply, reviewPicture, py, ENGINE };
