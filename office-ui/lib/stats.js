'use strict';
// Engine numbers shown in the office. Nothing is hard-coded: each figure is read from the engine itself at start-up
// (version, Company-sourced rates, test jobs, demo job price) or from the last full-lane CI run recorded in
// engine-stats.json (QA check count; refresh with `npm run stats`).
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..', '..');
const SNAPSHOT = path.resolve(__dirname, '..', 'engine-stats.json');

function engineVersion(root) {
  const src = fs.readFileSync(path.join(root, 'engine', 'roofing_estimator.py'), 'utf8');
  return (src.match(/^ENGINE_VERSION\s*=\s*"([^"]+)"/m) || [])[1] || null;
}

function testJobs(root) {
  const dir = path.join(root, 'engine', 'projects');
  try {
    return fs.readdirSync(dir).filter((d) => fs.existsSync(path.join(dir, d, 'project.py'))).length;
  } catch { return null; }
}

function sourcedRates(root) {
  try {
    const out = execFileSync('python3', ['-I', '-c',
      'import sys; sys.path.insert(0, sys.argv[1]); import roofing_estimator as E; print(len(E.CAL_SOURCES))',
      path.join(root, 'engine')], { timeout: 20000, stdio: ['ignore', 'pipe', 'ignore'] });
    const n = parseInt(String(out).trim(), 10);
    return Number.isFinite(n) ? n : null;
  } catch { return null; }
}

function demoJob(root) {
  try {
    return { name: 'CAL the calibration job', price: g.price, engine: g.engine, source: 'engine/projects/CAL-JOB/golden_estimate.json' };
  } catch { return null; }
}

function snapshot() {
  try { return JSON.parse(fs.readFileSync(SNAPSHOT, 'utf8')); } catch { return {}; }
}

/** Live figures where the engine can give them now, snapshot for the rest. */
function collect(root = ROOT, { python = true } = {}) {
  const snap = snapshot();
  const agents = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'agents.json'), 'utf8')).agents;
  return {
    engine_version: engineVersion(root) ?? snap.engine_version ?? null,
    sourced_rates: (python && sourcedRates(root)) ?? snap.sourced_rates ?? null,
    test_jobs: testJobs(root) ?? snap.test_jobs ?? null,
    demo_job: demoJob(root) ?? snap.demo_job ?? null,
    qa: snap.qa ?? null,
    agents: { total: agents.length, active: agents.filter((a) => a.status === 'ACTIVE').length,
      next: agents.filter((a) => a.status === 'NEXT').length },
    collected_at: new Date().toISOString(),
  };
}

module.exports = { collect, engineVersion, testJobs, sourcedRates, demoJob, snapshot, SNAPSHOT, ROOT };
