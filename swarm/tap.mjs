// Live view of the local swarm. A pass-through proxy in front of llama-swap that copies each worker's
// streamed thinking, text and tool calls to a web page.
//   node tap.mjs            then open http://127.0.0.1:9393/
// OpenCode provider "tap" points at http://127.0.0.1:9393/v1; everything is forwarded unchanged to
// llama-swap on 127.0.0.1:9292. Listens on 127.0.0.1 only.
//   POST /note {"text": "..."}   adds a line to the manager strip at the top of the page.
import http from 'node:http';
import path from 'node:path';
import { execFile } from 'node:child_process';

const PORT = 9393;
const UPSTREAM = { host: '127.0.0.1', port: 9292 };
const clients = new Set();
const history = [];            // recent events, replayed to a page that opens late
const HISTORY_MAX = 6000;

function emit(ev) {
  history.push(ev);
  if (history.length > HISTORY_MAX) history.splice(0, history.length - HISTORY_MAX);
  const line = `data: ${JSON.stringify(ev)}\n\n`;
  for (const res of clients) res.write(line);
}

function workerName(body) {
  let texts = [];
  try {
    const j = JSON.parse(body);
    for (const m of j.messages || []) {
      if (typeof m.content === 'string') texts.push(m.content);
      else if (Array.isArray(m.content)) for (const p of m.content) if (p && typeof p.text === 'string') texts.push(p.text);
    }
  } catch { texts = [body]; }
  const all = texts.join('\n');
  const m = all.match(/[Ww]orking directory:\s*([^\n<]+)/) || all.match(/([A-Za-z]:\\[^\s"<>|*?]+)/);
  if (!m) return 'other';
  let p = m[1].trim().replace(/[\\/]+$/, '');
  if (/\.[A-Za-z0-9]{1,5}$/.test(p)) p = path.win32.dirname(p);      // a file path: name the worker after its folder
  return path.win32.basename(p) || 'other';
}

function tapStream(worker, upstreamRes) {
  let buf = '';
  let started = false;
  const tools = {};
  upstreamRes.on('data', (chunk) => {
    buf += chunk.toString('utf8');
    let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (!line.startsWith('data:')) continue;
      const data = line.slice(5).trim();
      if (data === '[DONE]') continue;
      let j; try { j = JSON.parse(data); } catch { continue; }
      const d = j.choices?.[0]?.delta;
      if (!started) { started = true; emit({ t: 'start', w: worker }); }
      if (d) {
        if (d.reasoning_content) emit({ t: 'd', w: worker, k: 'think', s: d.reasoning_content });
        if (d.content) emit({ t: 'd', w: worker, k: 'say', s: d.content });
        for (const tc of d.tool_calls || []) {
          const id = tc.index ?? 0;
          if (tc.function?.name) { tools[id] = tc.function.name; emit({ t: 'tool', w: worker, name: tc.function.name, id }); }
          if (tc.function?.arguments) emit({ t: 'd', w: worker, k: 'tool', id, s: tc.function.arguments });
        }
      }
      const fin = j.choices?.[0]?.finish_reason;
      if (fin) emit({ t: 'end', w: worker, reason: fin, usage: j.usage || null, timings: j.timings || null });
      else if (j.usage || j.timings) emit({ t: 'usage', w: worker, usage: j.usage || null, timings: j.timings || null });
    }
  });
  upstreamRes.on('end', () => emit({ t: 'idle', w: worker }));
}

let gpu = null;
function pollGpu() {
  execFile('nvidia-smi', ['--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw', '--format=csv,noheader,nounits'],
    { windowsHide: true }, (err, out) => {
      if (!err) {
        const [util, used, total, temp, power] = out.trim().split(',').map((s) => parseFloat(s));
        gpu = { util, used, total, temp, power };
        const line = `data: ${JSON.stringify({ t: 'gpu', ...gpu })}\n\n`;
        for (const res of clients) res.write(line);
      }
    });
}
setInterval(pollGpu, 2000);

const PAGE = String.raw`<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Local swarm</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root { --bg:#0a0d10; --panel:#11161b; --line:#1e262e; --ink:#d7dde3; --dim:#7a8691; --think:#8f9aa5; --code:#9fe3b4; --say:#e8ecef; --accent:#5fd0ff; --warn:#ffb454; --ok:#62d58a; }
  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body { margin:0; background:var(--bg); color:var(--ink); font:14px/1.45 ui-sans-serif, "Segoe UI", system-ui, sans-serif; display:flex; flex-direction:column; }
  header { display:flex; flex-wrap:wrap; gap:8px 24px; align-items:baseline; padding:14px 20px 10px; border-bottom:1px solid var(--line); }
  header h1 { margin:0; font-size:17px; font-weight:600; letter-spacing:.01em; }
  header .sub { color:var(--dim); }
  .stats { margin-left:auto; display:flex; gap:18px; font:12px/1.4 ui-monospace, Consolas, monospace; color:var(--dim); }
  .stats b { color:var(--ink); font-weight:600; }
  #notes { padding:8px 20px; border-bottom:1px solid var(--line); min-height:34px; max-height:92px; overflow:auto; font:12.5px/1.5 ui-monospace, Consolas, monospace; color:var(--accent); }
  #notes div span { color:var(--dim); margin-right:10px; }
  #grid { flex:1; min-height:0; display:grid; gap:10px; padding:10px; grid-template-columns:repeat(auto-fit, minmax(380px, 1fr)); grid-auto-rows:minmax(260px, 1fr); }
  .w { background:var(--panel); border:1px solid var(--line); border-radius:8px; display:flex; flex-direction:column; min-height:0; overflow:hidden; }
  .w.live { border-color:#2b4a5c; }
  .wh { display:flex; align-items:center; gap:10px; padding:8px 12px; border-bottom:1px solid var(--line); }
  .wh .name { font-weight:600; }
  .pill { font:11px/1 ui-monospace, Consolas, monospace; padding:4px 8px; border-radius:99px; background:#1a222a; color:var(--dim); text-transform:uppercase; letter-spacing:.06em; }
  .pill.think { color:var(--warn); } .pill.tool { color:var(--code); } .pill.say { color:var(--say); } .pill.done { color:var(--ok); }
  .wh .num { margin-left:auto; font:12px/1 ui-monospace, Consolas, monospace; color:var(--dim); }
  .wh .num b { color:var(--ink); }
  pre { flex:1; min-height:0; margin:0; padding:10px 12px; overflow:auto; white-space:pre-wrap; word-break:break-word; font:12.5px/1.5 ui-monospace, "Cascadia Mono", Consolas, monospace; }
  .think { color:var(--think); font-style:italic; }
  .say { color:var(--say); }
  .tool { color:var(--code); }
  .mark { display:block; margin:8px 0 4px; color:var(--accent); font-style:normal; }
  #empty { margin:auto; color:var(--dim); text-align:center; max-width:46ch; }
  @media (max-width: 700px) { #grid { grid-template-columns:1fr; } .stats { margin-left:0; } }
</style></head>
<body>
<header>
  <h1>Local swarm</h1><span class="sub">open models on the RTX 5090, managed by Claude</span>
  <div class="stats"><span>GPU <b id="g-util">-</b>%</span><span>VRAM <b id="g-mem">-</b> GB</span><span><b id="g-temp">-</b> C</span><span><b id="g-pow">-</b> W</span><span>all workers <b id="tps">0</b> tok/s</span></div>
</header>
<div id="notes"></div>
<div id="grid"><div id="empty">Waiting for a worker to start. Grey italic text is the model thinking, green is the code or tool call it is writing, white is what it says back.</div></div>
<script>
const grid = document.getElementById('grid');
const W = {};
let recent = [];
function panel(name) {
  if (W[name]) return W[name];
  const empty = document.getElementById('empty'); if (empty) empty.remove();
  const el = document.createElement('section'); el.className = 'w';
  el.innerHTML = '<div class="wh"><span class="name"></span><span class="pill">idle</span><span class="num"><b class="tk">0</b> tokens · <b class="tp">0</b> tok/s</span></div><pre></pre>';
  el.querySelector('.name').textContent = name;
  grid.appendChild(el);
  return (W[name] = { el, pre: el.querySelector('pre'), pill: el.querySelector('.pill'), tk: el.querySelector('.tk'), tp: el.querySelector('.tp'), tokens: 0, stamps: [], span: null, kind: null, raw: '', dirty: false });
}
function setPill(w, cls, text) { w.pill.className = 'pill ' + cls; w.pill.textContent = text; w.el.classList.toggle('live', cls !== 'done' && cls !== ''); }
function unescapeArgs(s) {
  return s.replace(/\\n/g, '\n').replace(/\\t/g, '    ').replace(/\\"/g, '"').replace(/\\\\/g, '\\');
}
function mark(w, text) { if (w.dirty && w.span) w.span.textContent = w.kind === 'tool' ? unescapeArgs(w.raw) : w.raw; w.dirty = false; const m = document.createElement('span'); m.className = 'mark'; m.textContent = text; w.pre.appendChild(m); w.span = null; w.kind = null; }
function append(w, kind, s) {
  if (w.kind !== kind || !w.span) { w.span = document.createElement('span'); w.span.className = kind; w.pre.appendChild(w.span); w.kind = kind; w.raw = ''; }
  w.raw += s; w.dirty = true;
}
function flush() {
  try {
    for (const w of Object.values(W)) {
      if (!w.dirty) continue; w.dirty = false;
      if (!w.span) continue;                      // a step marker arrived in the same frame
      w.span.textContent = w.kind === 'tool' ? unescapeArgs(w.raw) : w.raw;
      while (w.pre.childNodes.length > 60) w.pre.removeChild(w.pre.firstChild);
      w.pre.scrollTop = w.pre.scrollHeight;
    }
  } catch (e) { console.log('flush', e); }        // one bad frame must not stop the stream
  requestAnimationFrame(flush);
}
requestAnimationFrame(flush);
function on(ev, live) {
  if (ev.t === 'gpu') { g('g-util', ev.util); g('g-mem', (ev.used / 1024).toFixed(1) + ' / ' + (ev.total / 1024).toFixed(0)); g('g-temp', ev.temp); g('g-pow', Math.round(ev.power)); return; }
  if (ev.t === 'note') { const d = document.createElement('div'); const s = document.createElement('span'); s.textContent = ev.time; d.appendChild(s); d.appendChild(document.createTextNode(ev.text)); const n = document.getElementById('notes'); n.appendChild(d); n.scrollTop = n.scrollHeight; return; }
  if (ev.w === 'other') return;
  const w = panel(ev.w);
  if (ev.t === 'start') { mark(w, '— new step —'); setPill(w, 'think', 'thinking'); }
  else if (ev.t === 'tool') { mark(w, 'tool call: ' + ev.name); setPill(w, 'tool', 'writing'); }
  else if (ev.t === 'd') {
    append(w, ev.k, ev.s); w.tokens++; w.tk.textContent = w.tokens;
    if (live) { const now = performance.now(); w.stamps.push(now); recent.push(now); }
    setPill(w, ev.k, ev.k === 'think' ? 'thinking' : ev.k === 'tool' ? 'writing' : 'answering');
  }
  else if (ev.t === 'end') { mark(w, 'step finished (' + ev.reason + ')'); setPill(w, 'done', ev.reason === 'stop' ? 'done' : 'between steps'); }
}
function g(id, v) { document.getElementById(id).textContent = v; }
setInterval(() => {
  const now = performance.now(); recent = recent.filter((t) => now - t < 3000);
  g('tps', Math.round(recent.length / 3));
  for (const w of Object.values(W)) { w.stamps = w.stamps.filter((t) => now - t < 3000); w.tp.textContent = Math.round(w.stamps.length / 3); }
}, 1000);
let live = false;
const es = new EventSource('/events');
es.onmessage = (m) => { const ev = JSON.parse(m.data); if (ev.t === 'live') { live = true; return; } on(ev, live); };
</script></body></html>`;

const server = http.createServer((req, res) => {
  if (req.method === 'GET' && (req.url === '/' || req.url === '/index.html')) {
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' });
    return res.end(PAGE);
  }
  if (req.method === 'GET' && req.url === '/events') {
    res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-store', connection: 'keep-alive' });
    for (const ev of history) res.write(`data: ${JSON.stringify(ev)}\n\n`);
    if (gpu) res.write(`data: ${JSON.stringify({ t: 'gpu', ...gpu })}\n\n`);
    res.write(`data: ${JSON.stringify({ t: 'live' })}\n\n`);
    clients.add(res);
    req.on('close', () => clients.delete(res));
    return;
  }
  const chunks = [];
  req.on('data', (c) => chunks.push(c));
  req.on('end', () => {
    const body = Buffer.concat(chunks);
    if (req.method === 'POST' && req.url === '/note') {
      let text = ''; try { text = String(JSON.parse(body.toString('utf8')).text || ''); } catch { /* ignore */ }
      if (text) emit({ t: 'note', text: text.slice(0, 400), time: new Date().toLocaleTimeString() });
      res.writeHead(204); return res.end();
    }
    const isChat = req.method === 'POST' && /\/chat\/completions/.test(req.url);
    const named = String(req.headers['x-worker-name'] || '').replace(/[^\w .-]/g, '').slice(0, 40);
    const worker = isChat ? (named || workerName(body.toString('utf8'))) : null;
    const up = http.request({ ...UPSTREAM, path: req.url, method: req.method, headers: { ...req.headers, host: `${UPSTREAM.host}:${UPSTREAM.port}` } }, (upRes) => {
      res.writeHead(upRes.statusCode || 502, upRes.headers);
      if (isChat && /event-stream/.test(String(upRes.headers['content-type'] || ''))) tapStream(worker, upRes);
      upRes.pipe(res);
    });
    up.on('error', (e) => { if (!res.headersSent) res.writeHead(502, { 'content-type': 'text/plain' }); res.end('upstream error: ' + e.message); });
    res.on('close', () => { if (!res.writableFinished) up.destroy(); });
    up.end(body);
  });
});
server.listen(PORT, '127.0.0.1', () => console.log(`swarm tap listening on http://127.0.0.1:${PORT}/ -> llama-swap ${UPSTREAM.host}:${UPSTREAM.port}`));
