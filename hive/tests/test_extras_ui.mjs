// Attach a file, Copy and Watch the computer in the real page, with real mouse clicks and keys, in a headless Edge.
// No model, no graphics card, no NOCA.
//
//   node tests\test_extras_ui.mjs        (run from the hive folder)
//
// It starts its own copy of the panel (tests\persist_panel.py, port 9496: the real panel code and page, scripted
// "models", its own temporary folders), so the user's panel, conversation, jobs and attachments are not touched.
// Pictures go to tests\panel-shots\extras-*.png, taken at the width he uses the window at (1230).
import { spawn } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const SHOTS = join(HERE, "panel-shots");
const EDGE = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const PANEL = "http://127.0.0.1:9496/";
const PORT = 9335;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const failures = [];
function expect(label, ok, saw) {
  console.log(`${ok ? "ok  " : "FAIL"} ${label}${!ok && saw !== undefined ? `\n       SAW: ${String(typeof saw === "string" ? saw : JSON.stringify(saw)).slice(0, 500)}` : ""}`);
  if (!ok) failures.push(label);
}

mkdirSync(SHOTS, { recursive: true });
const server = spawn("python", ["-I", join(HERE, "persist_panel.py"), "0.5"], { stdio: "ignore" });
const profile = mkdtempSync(join(tmpdir(), "hive-edge-"));
const files = mkdtempSync(join(tmpdir(), "hive-attach-"));
const notes = join(files, "delivery notes.txt"), picture = join(files, "plan.png");
writeFileSync(notes, "Deliver to the Dalry workshop on the 14th.\nTotal: 318.50\n");
writeFileSync(picture, Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0x0d]), Buffer.alloc(3000, 7)]));
const edge = spawn(EDGE, ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
  "--window-size=1230,1000", "--no-first-run", "--disable-extensions", "about:blank"], { stdio: "ignore" });

let ws, nextId = 1;
const pending = new Map();
function send(method, params = {}) {
  const id = nextId++;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
}
async function js(expression) {
  const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true, userGesture: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
async function shot(name) {
  const r = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(SHOTS, name), Buffer.from(r.data, "base64"));
}
async function clickAt(x, y) {
  await send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", clickCount: 1 });
  await sleep(40);
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", clickCount: 1 });
  await sleep(250);
}
// A real click at the middle of the first element that matches (and, with `text`, whose words include it).
async function click(selector, text) {
  const p = await js(`(() => { const all = [...document.querySelectorAll(${JSON.stringify(selector)})];
    const e = ${text ? `all.find(x => x.innerText.includes(${JSON.stringify(text)}))` : "all[0]"}; if (!e) return null;
    e.scrollIntoView({ block: "nearest" }); const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
  if (!p) throw new Error(`nothing to click: ${selector} ${text || ""}`);
  await clickAt(p.x, p.y);
}
async function type(words) {
  await click("#ask");
  await send("Input.insertText", { text: words });
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
  await sleep(300);
}
async function until(expression, seconds, every = 300) {
  const end = Date.now() + seconds * 1000;
  let last;
  while (Date.now() < end) {
    try { last = await js(expression); } catch { last = null; }
    if (last) return last;
    await sleep(every);
  }
  return false;
}
const text = sel => js(`(document.querySelector(${JSON.stringify(sel)}) || { innerText: "" }).innerText.replace(/\\s+/g, " ").trim()`);
const thread = () => text("#thread");
// Put files into the page's own file chooser, as picking them in the window would.
async function choose(paths) {
  const doc = await send("DOM.getDocument", {});
  const node = await send("DOM.querySelector", { nodeId: doc.root.nodeId, selector: "#attachfile" });
  await send("DOM.setFileInputFiles", { nodeId: node.nodeId, files: paths });
}

try {
  let target;
  for (let i = 0; i < 80 && !target; i++) {
    try {
      await fetch(PANEL);                                           // the test panel must be up first
      const r = await fetch(`http://127.0.0.1:${PORT}/json/new?${PANEL}`, { method: "PUT" });
      target = await r.json();
    } catch { await sleep(250); }
  }
  if (!target) throw new Error("the test panel or Edge did not start");
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  ws.onmessage = event => {
    const m = JSON.parse(event.data);
    if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result); }
  };
  await send("Page.enable"); await send("Runtime.enable"); await send("DOM.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1230, height: 1000, deviceScaleFactor: 1, mobile: false });
  await send("Browser.grantPermissions", { origin: "http://127.0.0.1:9496", permissions: ["clipboardReadWrite", "clipboardSanitizedWrite"] });

  // 1. the + button
  expect("1. the page loads", await until(`document.getElementById("pill").textContent !== "checking..." && !!document.getElementById("chip-persist").innerText`, 25), await text("#pill"));
  const row = await js(`(() => { const r = id => document.getElementById(id).getBoundingClientRect(), a = r("attach"), t = r("ask"), s = r("planit"), box = document.querySelector(".box.talk").getBoundingClientRect();
    return { plusLeftOfBox: a.right <= t.left + 1, sameRow: a.bottom <= t.bottom + 1 && a.top >= t.top - 1, inside: a.left >= box.left && s.right <= box.right + 1,
             askWidth: Math.round(t.width), page: document.documentElement.scrollWidth, win: innerWidth, label: document.getElementById("attach").innerText }; })()`);
  expect("1. a + button sits left of the box, on the box's own row, and the box keeps its room at 1230 wide", row.label === "+" && row.plusLeftOfBox && row.sameRow && row.inside && row.askWidth > 420 && row.page <= row.win, row);
  expect("1. no attached files show to begin with", (await js(`getComputedStyle(document.getElementById("attached")).display`)) === "none");

  // 2. attaching
  await choose([notes, picture]);
  expect("2. two files chosen: two chips appear above the box, by name", await until(`document.querySelectorAll("#attached .att").length === 2`, 10), await text("#attached"));
  const chips = await text("#attached");
  expect("2. the text file's chip gives its name and size", /delivery notes\.txt 1 KB/.test(chips), chips);
  expect("2. the picture's chip says the agents cannot read it", /plan\.png 3 KB · not text: the agents cannot read it/.test(chips) && await js(`document.querySelectorAll("#attached .att.no").length === 1`), chips);
  const fit = await js(`(() => { const a = document.getElementById("attached").getBoundingClientRect(), box = document.querySelector(".box.talk").getBoundingClientRect(); return { inside: a.left >= box.left && a.right <= box.right + 1, page: document.documentElement.scrollWidth, win: innerWidth }; })()`);
  expect("2. the chips stay inside the box and nothing scrolls sideways", fit.inside && fit.page <= fit.win, fit);
  await shot("extras-1-attached.png");
  await click("#attached .att.no button");
  expect("2. the × on a chip takes that file off the message", (await js(`document.querySelectorAll("#attached .att").length`)) === 1 && /delivery notes/.test(await text("#attached")), await text("#attached"));

  // 3. Send carries the file; Persistent on, so the scripted job runs to its report
  await click("#chip-persist"); await click(".menu .mi", "Persistent mode");
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
  await type("Check these delivery notes against the papers.");
  expect("3. after Send the chips are gone", await until(`document.querySelectorAll("#attached .att").length === 0`, 10), await text("#attached"));
  const you = await until(`(() => { const m = document.querySelector("#thread .msg.you"); return m && /Attached files/.test(m.innerText) ? m.innerText : ""; })()`, 15);
  expect("3. the message in the conversation names the attached file by its full path on this PC", /Check these delivery notes/.test(you) && /attachments\\\d{8}-\d{13}\\delivery notes\.txt/.test(you), you || await thread());
  expect("3. it tells the foreman which folder to give the agents, with read access", /give the agents this folder with read access: .*attachments\\\d{8}-\d{13}\)/.test(you), you);
  expect("3. the picture that was taken off is not in the message", !/plan\.png/.test(you), you);
  const saved = await js(`(async () => { const s = await api("/api/state"); return s.turns[s.turns.length - 1].said; })()`);
  const path = (saved.match(/- (.*delivery notes\.txt)/) || [])[1] || "";
  let kept = "";
  try { kept = readFileSync(path, "utf8"); } catch {}
  expect("3. the file is on disk at that path, whole", kept.startsWith("Deliver to the Dalry workshop"), path);

  // 4. Copy
  expect("4. the job ends by itself with its report in the conversation", await until(`/Seven articles name the/.test(document.getElementById("thread").innerText)`, 60), await thread());
  expect("4. a Copy button is under the report, first in its row", await until(`(() => { const b = document.querySelector('#thread [data-act="copy"]'); return b && b.parentElement.firstElementChild === b && b.innerText === "Copy"; })()`, 10),
    await js(`[...document.querySelectorAll("#thread button")].map(b => b.innerText).join(" | ")`));
  await click('#thread [data-act="copy"]');
  expect("4. the button says Copied", await until(`document.querySelector('#thread [data-act="copy"]').innerText === "Copied"`, 3, 100), await text('#thread [data-act="copy"]'));
  const clip = await js(`navigator.clipboard.readText().catch(e => "COULD NOT READ: " + e)`);
  expect("4. the clipboard holds the response as it was written, tables and all", /^Seven articles name the \w+ family/.test(clip) && clip.includes("| Date | Paper | What it says |") && clip.includes("## What was done"), clip);
  expect("4. the button goes back to Copy", await until(`document.querySelector('#thread [data-act="copy"]').innerText === "Copy"`, 4), await text('#thread [data-act="copy"]'));
  await shot("extras-2-copy.png");

  // 5. Watch the computer (in this copy the sandbox is never up, so the page must say so and open nothing)
  await click("#chip-swarm");
  const menu = await text(".menu");
  expect("5. the swarm menu has Watch the computer, saying it is for watching only", /Watch the computer… Opens the sandbox desktop that computer tasks run on, in its own window\. For watching only\./.test(menu), menu);
  const inWin = await js(`(() => { const r = document.querySelector(".menu").getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth; })()`);
  expect("5. the menu with the new row is still inside the window", inWin);
  await shot("extras-3-menu.png");
  await click(".menu .mi", "Watch the computer");
  expect("5. with the sandbox not running it says so in a line at the bottom, in plain words", await until(`(() => { const f = document.querySelector(".flash.bad"); return f && /sandbox computer is not running/.test(f.innerText) && /Computer use switched on/.test(f.innerText); })()`, 8), await text(".flash"));
  expect("5. the menu closed", (await js(`document.querySelectorAll(".menu").length`)) === 0);
  const over = await js(`(() => { const f = document.querySelector(".flash").getBoundingClientRect(), d = document.querySelector(".dock"), bars = [...d.querySelectorAll(".upbar, .jobbar, .box")].filter(e => getComputedStyle(e).display !== "none").map(e => e.getBoundingClientRect());
    return { above: bars.every(b => f.bottom <= b.top), inWindow: f.left >= 0 && f.right <= innerWidth && f.top >= 0, bottom: Math.round(f.bottom), firstBar: Math.round(Math.min(...bars.map(b => b.top))) }; })()`);
  expect("5. that line sits above the box and its bars, covering none of them", over.above && over.inWindow, over);
  await shot("extras-4-watch.png");
} catch (error) {
  expect("the test ran to the end", false, error.stack || String(error));
} finally {
  try { ws && ws.close(); } catch {}
  edge.kill(); server.kill();
  await sleep(600);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
  try { rmSync(files, { recursive: true, force: true }); } catch {}
}
console.log(failures.length ? `\n${failures.length} FAILED` : "\nALL PASS");
process.exit(failures.length ? 1 : 0);
