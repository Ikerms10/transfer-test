#!/usr/bin/env node
// Stand-in for the Claude Code CLI in tests. Speaks the same line protocol as
// `claude -p <prompt> --output-format stream-json --verbose`: an init line, assistant
// messages (text + tool_use), a tool_result, then one final result line.
const args = process.argv.slice(2);
const prompt = args[args.indexOf('-p') + 1] || '';
if (prompt.includes('SLOW')) { setTimeout(() => {}, 60000); return; }
const leak = prompt.includes('LEAK') ? ` compare ${process.env.FAKE_LEAK || ''}` : '';
const sid = '11111111-2222-3333-4444-555555555555';
const out = (o) => process.stdout.write(JSON.stringify(o) + '\n');
const result = `Gaizka here, all clear.${leak}\n\n## Answer\nARGS=${JSON.stringify(args.filter((a) => a !== prompt))}`;
const steps = [
  { type: 'system', subtype: 'init', session_id: sid, tools: ['Read', 'Grep', 'Bash'] },
  { type: 'assistant', session_id: sid, message: { content: [{ type: 'text', text: 'Checking the engine version.' }] } },
  { type: 'assistant', session_id: sid, message: { content: [{ type: 'tool_use', id: 't1', name: 'Bash', input: { command: 'git status --short' } }] } },
  { type: 'user', session_id: sid, message: { content: [{ type: 'tool_result', tool_use_id: 't1', content: 'clean' }] } },
  { type: 'assistant', session_id: sid, message: { content: [{ type: 'text', text: result }] } },
  { type: 'result', subtype: 'success', is_error: false, result, session_id: sid },
];
let i = 0;
const delay = Number(process.env.FAKE_STEP_MS || 40);
(function next() { if (i < steps.length) { out(steps[i++]); setTimeout(next, delay); } })();
