'use strict';
// How the office calls Claude Code: `claude -p <prompt> --output-format stream-json --verbose`, on the user's own
// Claude login (no API key in the repo). Three permission levels, chosen per message in the chat header:
//   read  (default) read and search the repo, inspect git, run the read-only QA and the confidential scan
//   edit  also edit/write files and run the engine scripts and tests behind each role
//   push  also commit, push to a claude/* branch and open a pull request. Never main, never --force.
// The server caps the level (OFFICE_MAX_LEVEL, default push; OFFICE_ALLOW_WRITE=1 alone means edit).
const fs = require('fs');
const path = require('path');

const LEVELS = ['read', 'edit', 'push'];
const READ_ONLY_TOOLS = ['Read', 'Grep', 'Glob', 'Bash(git status:*)', 'Bash(git diff:*)', 'Bash(git log:*)', 'Bash(git branch:*)', 'Bash(git show:*)', 'Bash(ls:*)'];
const QA_TOOLS = ['Bash(python3 engine/qa_suite.py:*)', 'Bash(python3 -I engine/repo_confidential_scan.py:*)'];
const ALWAYS_BLOCKED = ['WebFetch', 'WebSearch', 'Bash(git push origin main:*)', 'Bash(git push origin master:*)', 'Bash(git push --force:*)',
  'Bash(git push -f:*)', 'Bash(git reset --hard:*)', 'Bash(rm -rf:*)', 'Bash(sudo:*)', 'Bash(curl:*)', 'Bash(wget:*)'];
const WRITE_TOOLS = ['Edit', 'Write', 'MultiEdit', 'NotebookEdit', 'Task', 'Agent'];
// engine commands each role may run at the "edit" level (section 4 of the master prompt)
const ROLE_COMMANDS = {
  gm: ['Bash(python3 engine/new_job.py:*)', 'Bash(python3 engine/nightly_audit.py:*)', 'Bash(npm test:*)', 'Bash(node --test:*)'],
  estimating: ['Bash(python3 engine/new_job.py:*)', 'Bash(python3 engine/roofing_estimator.py:*)', 'Bash(python3 engine/takeoff_run.py:*)', 'Bash(python3 engine/auto_measure.py:*)'],
  bid_desk: ['Bash(python3 engine/build_project.py:*)', 'Bash(python3 engine/verify_bid.py:*)'],
  qa: ['Bash(python3 engine/nightly_audit.py:*)', 'Bash(python3 engine/penny_audit.py:*)', 'Bash(python3 engine/reverse_trace.py:*)', 'Bash(python3 -I engine/independent_audit.py:*)'],
  compliance: ['Bash(python3 engine/source_audit.py:*)'],
  procurement: ['Bash(python3 engine/material_list.py:*)', 'Bash(python3 engine/rfq.py:*)'],
  pm: ['Bash(python3 engine/build_project.py:*)', 'Bash(python3 engine/trace_list.py:*)'],
  data_tracking: ['Bash(python3 engine/calibration_map.py:*)', 'Bash(python3 engine/source_audit.py:*)'],
  improvement: ['Bash(python3 engine/system_stress.py:*)', 'Bash(python3 engine/release_diff.py:*)', 'Bash(python3 engine/qa_suite.py:*)'],
  admin: ['Bash(python3 engine/checklist.py:*)', 'Bash(python3 engine/dashboard.py:*)'],
};
const PUSH_TOOLS = ['Bash(git add:*)', 'Bash(git commit:*)', 'Bash(git switch -c claude/:*)', 'Bash(git checkout -b claude/:*)',
  'Bash(git push origin claude/:*)', 'Bash(git push -u origin claude/:*)', 'Bash(gh pr create:*)', 'Bash(gh pr view:*)'];

function levelOf(x) {
  if (x === true) return 'edit';
  if (!x) return 'read';
  return LEVELS.includes(x) ? x : 'read';
}
function capLevel(asked, max) { return LEVELS[Math.min(LEVELS.indexOf(levelOf(asked)), LEVELS.indexOf(levelOf(max)))]; }

function toolArgs(agentId, levelIn) {
  const level = levelOf(levelIn);
  const allowed = [...READ_ONLY_TOOLS, ...((agentId === 'qa' || level !== 'read') ? QA_TOOLS : [])];
  if (level !== 'read') allowed.push(...WRITE_TOOLS, ...(ROLE_COMMANDS[agentId] || []));
  if (level === 'push') allowed.push(...PUSH_TOOLS);
  const blocked = [...ALWAYS_BLOCKED, ...(level === 'read' ? WRITE_TOOLS : [])];
  return ['--allowedTools', ...allowed, '--disallowedTools', ...blocked,
    '--permission-mode', level === 'read' ? 'default' : 'acceptEdits'];
}

// The project brain: the same instructions and memory as the Company Claude project, kept as files in the repo
// (brain/) plus an optional git-ignored brain/private/ for notes that must not travel with the repo.
const BRAIN = path.join(__dirname, '..', 'brain');
function brainText(maxChars = 60000) {
  const parts = [];
  const add = (f) => { try { parts.push(`--- ${path.relative(BRAIN, f)} ---\n` + fs.readFileSync(f, 'utf8')); } catch { /* missing */ } };
  add(path.join(BRAIN, 'PROJECT-INSTRUCTIONS.md'));
  for (const dir of ['memory', 'private']) {
    let names = [];
    try { names = fs.readdirSync(path.join(BRAIN, dir)).filter((n) => n.endsWith('.md')).sort(); } catch { /* none */ }
    for (const n of names) add(path.join(BRAIN, dir, n));
  }
  return parts.join('\n\n').slice(0, maxChars);
}

function rolePrompt(agent, message, stats, levelIn = 'read', files = []) {
  const level = levelOf(levelIn);
  const owned = agent.files.length ? agent.files.join(', ') : 'engine/ARCHITECTURE.md';
  const qa = stats && stats.qa ? `${stats.qa.passed}/${stats.qa.total} (${stats.qa.lane} lane, ${stats.qa.date})` : 'unknown';
  const can = {
    read: 'You are read-only this turn: read, search and inspect; do not try to edit files.',
    edit: 'You may edit files and run the engine commands of your role. Run the relevant tests after a change and report the result. Do not commit or push.',
    push: 'You may edit, test, commit and push. Work on a branch named claude/office-<short-topic> (create it if needed), never main, never force-push. Run the tests and `python3 -I engine/repo_confidential_scan.py .` before committing; open a pull request with gh when the work is complete.',
  }[level];
  return [
    `You are ${agent.name}, the ${agent.title} agent in Example Roofing Co.'s AI office${agent.id === 'gm' ? ' and the general manager who coordinates the other agents' : ''}. This repository is the Company commercial roofing bid engine.`,
    `Your responsibility: ${agent.role}`,
    `Ground every answer in the repository. Start with these files: ${owned}. Engine ${stats && stats.engine_version || '?'}; last full QA run ${qa}.`,
    can,
    level !== 'read' ? 'When you make a decision the project should remember, append one dated line to office-ui/brain/memory/decisions.md.' : '',
    'Never invent quantities, rates, code requirements or credentials; if the repo does not say, answer that it does not.',
    'Never print, estimate or compare against any confidential benchmark or competitor price; never name other general contractors.',
    files.length ? `The user attached these files (paths relative to the repo): ${files.join(', ')}` : '',
    'Reply like a colleague in a chat, in Markdown. Make the first sentence a plain summary of at most 200 characters (it is shown in your speech bubble), then give the detail.',
    '',
    `Request from the user: ${message}`,
  ].filter(Boolean).join('\n');
}

function buildArgs({ agent, message, stats, sessionId, allowWrite = false, level, files = [], brain = true }) {
  const lv = level || levelOf(allowWrite);
  const args = ['-p', rolePrompt(agent, message, stats, lv, files), '--output-format', 'stream-json', '--verbose', ...toolArgs(agent.id, lv)];
  if (brain) { const b = brainText(); if (b) args.push('--append-system-prompt', 'Company project brain (instructions and memory, follow them):\n\n' + b); }
  if (sessionId) args.push('--resume', sessionId);
  return args;
}

/** One stream-json line -> UI step: {kind:'text'|'tool'|'tool_result'|'init'|'result', ...} or null. */
function streamStep(line) {
  let j; try { j = JSON.parse(line); } catch { return null; }
  if (j.type === 'system' && j.subtype === 'init') return [{ kind: 'init', sessionId: j.session_id || null }];
  if (j.type === 'assistant' && j.message && Array.isArray(j.message.content)) {
    return j.message.content.map((c) => {
      if (c.type === 'text' && c.text) return { kind: 'text', text: c.text };
      if (c.type === 'tool_use') return { kind: 'tool', tool: c.name, summary: toolSummary(c.name, c.input || {}) };
      return null;
    }).filter(Boolean);
  }
  if (j.type === 'user' && j.message && Array.isArray(j.message.content)) {
    return j.message.content.filter((c) => c.type === 'tool_result').map((c) => ({ kind: 'tool_result', error: !!c.is_error }));
  }
  if (j.type === 'result') return [{ kind: 'result' }];
  return null;
}
function toolSummary(name, input) {
  const f = input.file_path || input.path || input.notebook_path;
  if (f) return `${name} ${String(f).replace(/^.*?estimating-engine\//, '')}`;
  if (input.command) return `${name}: ${String(input.command).slice(0, 160)}`;
  if (input.pattern) return `${name} "${String(input.pattern).slice(0, 80)}"`;
  if (input.description) return `${name}: ${String(input.description).slice(0, 120)}`;
  return name;
}

/** Parse the final result line of `claude -p` (json or stream-json) into {sessionId, brief, full, isError}. */
function parseResult(stdout) {
  let j;
  const lines = String(stdout).trim().split('\n').filter(Boolean);
  for (let i = lines.length - 1; i >= 0 && !j; i--) { try { const x = JSON.parse(lines[i]); if (x && x.type === 'result' || (x && 'result' in x)) j = x; } catch { /* keep looking */ } }
  if (!j) return { sessionId: null, brief: 'Claude returned an unreadable answer.', full: String(stdout).slice(0, 4000), isError: true };
  const text = String(j.result || '');
  const m = text.match(/BRIEF:\s*([\s\S]*?)(?:\n\s*FULL:\s*\n?([\s\S]*))?$/);
  let brief = m ? m[1].trim() : '';
  let full = m && m[2] ? m[2].trim() : text.trim();
  if (!brief) brief = text.trim().split(/\n\s*\n/)[0].replace(/[#*`>_]/g, '').split(/(?<=[.!?])\s+/)[0].trim();
  if (brief.length > 240) brief = brief.slice(0, 237).replace(/\s+\S*$/, '') + '…';
  if (!full) full = brief;
  return { sessionId: j.session_id || null, brief, full, isError: Boolean(j.is_error) };
}

module.exports = { buildArgs, parseResult, rolePrompt, toolArgs, streamStep, toolSummary, brainText, levelOf, capLevel, LEVELS,
  READ_ONLY_TOOLS, WRITE_TOOLS, PUSH_TOOLS, ROLE_COMMANDS };
