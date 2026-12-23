// Concurrency benchmark for a llama-swap model: 1 request alone, then N at once.
// Usage: node bench.mjs <model> [concurrency=4] [max_tokens=400]
const model = process.argv[2];
const conc = Number(process.argv[3] || 4);
const maxTokens = Number(process.argv[4] || 400);
const url = 'http://127.0.0.1:9292/v1/chat/completions';

const topics = [
  'Write a JavaScript function that deep-clones a plain object, with comments.',
  'Write a Python function that parses an ISO 8601 date string without libraries.',
  'Write a SQL schema for a small ticketing system and explain each table.',
  'Write a Node.js HTTP server that serves JSON health status, with comments.',
  'Write a CSS layout for a three-column pricing section and explain it.',
  'Write a PowerShell function that lists services set to auto-start but stopped.',
];

async function one(i) {
  const t0 = Date.now();
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      model,
      messages: [{ role: 'user', content: topics[i % topics.length] }],
      max_tokens: maxTokens,
      stream: false,
    }),
  });
  const j = await res.json();
  const secs = (Date.now() - t0) / 1000;
  if (!res.ok) throw new Error(JSON.stringify(j).slice(0, 300));
  return { secs, out: j.usage?.completion_tokens ?? 0, tps: j.timings?.predicted_per_second ?? null };
}

async function batch(n, label) {
  const t0 = Date.now();
  const rs = await Promise.all(Array.from({ length: n }, (_, i) => one(i)));
  const wall = (Date.now() - t0) / 1000;
  const total = rs.reduce((a, r) => a + r.out, 0);
  console.log(JSON.stringify({
    label, n, wall_s: +wall.toFixed(1), total_out_tokens: total,
    aggregate_tok_s: +(total / wall).toFixed(1),
    per_request_tok_s: rs.map(r => r.tps ? +r.tps.toFixed(1) : null),
  }));
}

const tLoad = Date.now();
await one(0); // warm-up: loads the model
console.log(JSON.stringify({ label: 'load+first', secs: +((Date.now() - tLoad) / 1000).toFixed(1) }));
await batch(1, 'solo');
await batch(conc, `x${conc}`);
