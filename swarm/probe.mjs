// Probe how a model spends its output: reasoning vs answer. Usage: node probe.mjs <model> <ticketFile> [max_tokens]
import fs from 'node:fs';
const [model, file, max = '6000'] = process.argv.slice(2);
const ticket = fs.readFileSync(file, 'utf8');
const t0 = Date.now();
const res = await fetch('http://127.0.0.1:9292/v1/chat/completions', {
  method: 'POST',
  headers: { 'content-type': 'application/json' },
  body: JSON.stringify({
    model,
    max_tokens: Number(max),
    messages: [{ role: 'user', content: `Complete this ticket. Reply with the full file contents only.\n\n${ticket}` }],
  }),
});
const j = await res.json();
const m = j.choices?.[0]?.message ?? {};
console.log(JSON.stringify({
  model,
  secs: +((Date.now() - t0) / 1000).toFixed(1),
  finish: j.choices?.[0]?.finish_reason,
  completion_tokens: j.usage?.completion_tokens,
  reasoning_chars: (m.reasoning_content || '').length,
  answer_chars: (m.content || '').length,
  reasoning_tail: (m.reasoning_content || '').slice(-300),
}, null, 1));
