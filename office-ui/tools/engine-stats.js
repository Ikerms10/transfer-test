#!/usr/bin/env node
'use strict';
// Refresh office-ui/engine-stats.json from the engine and from the last successful FULL-lane QA run on GitHub.
//   npm run stats            (needs the GitHub CLI `gh`, signed in; in a Codespace it already is)
// If gh is missing or offline, the QA figure in the snapshot is kept and the rest is re-read from the engine.
const fs = require('fs');
const { execFileSync } = require('child_process');
const S = require('../lib/stats');
const { cleanDeep } = require('../lib/redact');

const REPO = process.env.OFFICE_REPO || 'the ownerms10/estimating-engine';

function gh(args) {
  return execFileSync('gh', ['api', ...args], { encoding: 'utf8', timeout: 60000, stdio: ['ignore', 'pipe', 'ignore'] });
}

function lastFullLane() {
  // Full lane = scheduled runs and manual runs (workflow_dispatch, full=true by default); push / PR runs are the fast lane.
  const runs = JSON.parse(gh([`repos/${REPO}/actions/workflows/qa.yml/runs?status=success&per_page=20`])).workflow_runs || [];
  for (const r of runs.filter((x) => x.event === 'schedule' || x.event === 'workflow_dispatch')) {
    const jobs = JSON.parse(gh([`repos/${REPO}/actions/runs/${r.id}/jobs`])).jobs || [];
    for (const j of jobs) {
      const log = gh([`repos/${REPO}/actions/jobs/${j.id}/logs`]);
      const m = log.match(/(\d+)\/(\d+) checks passed/);
      const full = /\.zip: OK/.test(log);   // the fixtures checksum line: only the full lane unpacks the private plan set
      if (m && full) {
        return { passed: +m[1], total: +m[2], lane: 'full', run_url: r.html_url, date: r.created_at.slice(0, 10),
          source: 'last successful full-lane QA run on GitHub Actions' };
      }
    }
  }
  return null;
}

const snap = S.snapshot();
let qa = snap.qa || null;
try {
  const q = lastFullLane();
  if (q) qa = q;
  else console.log('No full-lane run found; QA figure kept from the snapshot.');
} catch (e) {
  console.log('GitHub not reachable with gh (' + e.message.split('\n')[0] + '); QA figure kept from the snapshot.');
}
const live = S.collect();
const out = cleanDeep({
  _note: 'Written by `npm run stats` (office-ui/tools/engine-stats.js). The server re-reads version, rates, jobs and the demo price from the engine at start-up; the QA count comes from the last full-lane CI run.',
  engine_version: live.engine_version, sourced_rates: live.sourced_rates, test_jobs: live.test_jobs,
  demo_job: live.demo_job, qa, updated: new Date().toISOString().slice(0, 10),
});
fs.writeFileSync(S.SNAPSHOT, JSON.stringify(out, null, 2) + '\n');
console.log(`engine ${out.engine_version} · QA ${qa ? qa.passed + '/' + qa.total + ' (' + qa.lane + ', ' + qa.date + ')' : 'unknown'} · ` +
  `${out.sourced_rates} Company-sourced rates · ${out.test_jobs} test jobs`);
