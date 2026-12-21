'use strict';
// Roster helpers shared by the server, the hook and the tests. agents.json is the only source of the roster.
const fs = require('fs');
const path = require('path');

const ROSTER_FILE = path.resolve(__dirname, '..', 'agents.json');
const STATUSES = ['idle', 'active', 'collab', 'qa_fail', 'done', 'error'];

function roster() {
  return JSON.parse(fs.readFileSync(ROSTER_FILE, 'utf8'));
}

// Words in a subagent type or a prompt that point to a role (used when no engine file is named).
const KEYWORDS = {
  estimating: /takeoff|estimat|measure|square ?feet|\bsf\b|blueprint|pricing/i,
  bid_desk: /bid.?desk|invitation|\bitb\b|tracker|sales/i,
  pm: /project.?manag|\bpm\b|schedule|rfi/i,
  procurement: /procure|vendor|supplier|rfq|material/i,
  compliance: /code|wind|compliance|hvhz|\bnoa\b|fbc/i,
  admin: /proposal|package|admin|feedback/i,
  data_tracking: /calibrat|rates?\b|source.?audit|histor/i,
  improvement: /improve|autofix|nightly|regression|loop/i,
  qa: /\bqa\b|audit|verify|review|test/i,
};

/** Which agent does a tool call belong to? Engine file path first, then subagent type / keywords, else Gaizka. */
function inferRole(hook, agents = roster().agents) {
  const ti = (hook && hook.tool_input) || {};
  const pathish = [ti.file_path, ti.path, ti.notebook_path, ti.command, ti.pattern].filter((x) => typeof x === 'string').join(' ');
  if (pathish) {
    for (const a of agents) {
      if (a.status !== 'ACTIVE' || a.id === 'gm') continue;
      for (const f of a.files) {
        if (pathish.includes(path.basename(f))) return a.id;
      }
    }
  }
  const words = [hook && hook.agent_type, hook && hook.subagent_type, ti.subagent_type, ti.description].filter(Boolean).join(' ');
  if (words) {
    for (const [id, re] of Object.entries(KEYWORDS)) if (re.test(words)) return id;
  }
  return 'gm';
}

/** Map a Claude Code hook payload to an office event. */
function hookToEvent(hook) {
  const ev = hook && hook.hook_event_name;
  const agent = inferRole(hook);
  const tool = hook && hook.tool_name;
  const ti = (hook && hook.tool_input) || {};
  const file = ti.file_path || ti.path || ti.notebook_path;
  if (ev === 'SubagentStart') {
    return { agent, status: 'collab', target: 'gm', message: `Teaming up with Gaizka${hook.agent_type ? ` (${hook.agent_type})` : ''}` };
  }
  if (ev === 'PreToolUse') {
    return { agent, status: 'active', message: `${tool || 'Tool'}${file ? ' · ' + path.basename(file) : ''}`, files: file ? [file] : [] };
  }
  if (ev === 'PostToolUse' || ev === 'SubagentStop' || ev === 'Stop') {
    return { agent, status: 'done', message: ev === 'Stop' ? 'Turn finished' : `${tool || ev} done`, files: file ? [file] : [] };
  }
  return null;
}

module.exports = { roster, inferRole, hookToEvent, STATUSES, ROSTER_FILE };
