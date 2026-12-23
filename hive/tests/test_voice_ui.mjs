// The Speak button, end to end, in the real page: a fake microphone "says" a known sentence
// (voice\test-audio\short.wav, spoken by Windows' built-in voice), Speak is clicked, then Stop, and the
// sentence must appear in the request box, written out by the offline voice service on this PC.
//
//   node tests\test_voice_ui.mjs        (run from the hive folder; the panel must be running)
//
// Needs Node 22+ and Microsoft Edge. No packages. A real person's voice is not part of this test.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const WAV = join(HERE, "..", "voice", "test-audio", "short.wav");
const SAID = readFileSync(join(HERE, "..", "voice", "test-audio", "short.txt"), "utf8").replace(/^\uFEFF/, "").trim();
const EDGE = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const PORT = 9334;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const failures = [];
function expect(label, ok, saw) {
  console.log(`${ok ? "ok  " : "FAIL"} ${label}${saw !== undefined ? `\n       SAW: ${String(saw).slice(0, 320)}` : ""}`);
  if (!ok) failures.push(label);
}
const profile = mkdtempSync(join(tmpdir(), "hive-edge-voice-"));
const edge = spawn(EDGE, ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`, "--window-size=1240,1000",
  "--no-first-run", "--disable-extensions", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
  `--use-file-for-fake-audio-capture=${WAV}%noloop`, "about:blank"], { stdio: "ignore" });
let ws, nextId = 1;
const pending = new Map();
const send = (method, params = {}) => { const id = nextId++; ws.send(JSON.stringify({ id, method, params })); return new Promise((resolve, reject) => pending.set(id, { resolve, reject })); };
async function js(expression) {
  const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
async function until(expression, seconds, every = 300) {
  const end = Date.now() + seconds * 1000;
  let last;
  while (Date.now() < end) { try { last = await js(expression); } catch { last = null; } if (last) return last; await sleep(every); }
  return false;
}
async function click(selector) {
  const p = await js(`(() => { const e = document.querySelector(${JSON.stringify(selector)}); e.scrollIntoView({ block: "center" }); const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: p.x, y: p.y, button: "left", clickCount: 1 });
  await sleep(40);
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: p.x, y: p.y, button: "left", clickCount: 1 });
  await sleep(200);
}
const words = t => t.toLowerCase().replace(/[^a-z0-9 ]/g, " ").split(/\s+/).filter(Boolean);
try {
  let target;
  for (let i = 0; i < 60 && !target; i++) { try { target = await (await fetch(`http://127.0.0.1:${PORT}/json/new?http://127.0.0.1:9494/`, { method: "PUT" })).json(); } catch { await sleep(250); } }
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result); } };
  await send("Page.enable"); await send("Runtime.enable");
  // count the page's calls so the test can tell where the recording went
  await send("Page.addScriptToEvaluateOnNewDocument", { source: `window.__calls = []; const __f = window.fetch; window.fetch = (u, o) => { window.__calls.push(String(u)); return __f(u, o); };` });
  await send("Page.reload");
  expect("the panel knows offline voice is installed", !!(await until(`typeof last !== "undefined" && last && last.voice === true`, 20)), await js(`typeof last !== "undefined" && last ? String(last.voice) : "no state yet"`));
  await js(`document.getElementById("ask").value = ""`);
  await click("#mic");
  const listening = await until(`document.getElementById("mic").textContent.includes("Stop") && document.getElementById("michint").textContent`, 10);
  expect("Speak starts recording and says it is listening on this PC, no internet needed", /on this PC only \(no internet needed\)/.test(listening || ""), listening || await js(`document.getElementById("michint").textContent`));
  const preview = await until(`document.getElementById("ask").value.length > 12 && document.getElementById("ask").value`, 14);
  expect("while still recording, what it has heard so far appears in the box", !!preview, preview || "(nothing yet)");
  await sleep(1500);
  await click("#mic");
  const done = await until(`document.getElementById("mic").textContent.includes("Speak") && /recording on this PC in/.test(document.getElementById("michint").textContent) && { text: document.getElementById("ask").value, hint: document.getElementById("michint").textContent }`, 40);
  const missing = done ? words(SAID).filter(w => !words(done.text).includes(w)) : words(SAID);
  expect(`after Stop, the box holds the sentence that was "spoken" (${words(SAID).length} words, none missing)`, !!done && missing.length === 0, done ? `${done.text}  |  ${done.hint}` : await js(`document.getElementById("ask").value + " | " + document.getElementById("michint").textContent`));
  const calls = await js(`window.__calls.filter(u => !u.startsWith("/api/state") && !u.startsWith("/api/live"))`);
  expect("the recording went only to this panel (/api/transcribe), to no outside address", calls.some(u => u.startsWith("/api/transcribe")) && calls.every(u => u.startsWith("/api/")), [...new Set(calls)].join(", "));
  expect("the browser's own online speech recognition was not used", await js(`document.getElementById("michint").textContent.includes("through the browser") === false`));
} catch (error) {
  console.log("ERROR: " + (error.stack || error)); failures.push("script error");
} finally {
  try { ws?.close(); } catch {}
  edge.kill();
  await sleep(800);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
console.log(`\nRESULT: ${failures.length ? `FAIL (${failures.length})` : "PASS"}`);
process.exit(failures.length ? 1 : 0);
