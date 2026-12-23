// Persistent mode in the real page, with real mouse clicks and keys, in a headless Edge. No model, no graphics card.
//
//   node tests\test_persist_ui.mjs        (run from the hive folder)
//
// It starts its own copy of the panel (tests\persist_panel.py, port 9496: the real panel code and page, scripted
// "models", its own temporary folders), so the user's panel, conversation and jobs are not touched and may be open.
// Pictures go to tests\panel-shots\persist-*.png, taken at the width he uses the window at (1230).
import { spawn } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const SHOTS = join(HERE, "panel-shots");
const EDGE = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const PANEL = "http://127.0.0.1:9496/";
const PORT = 9334;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const failures = [];
function expect(label, ok, saw) {
  console.log(`${ok ? "ok  " : "FAIL"} ${label}${!ok && saw !== undefined ? `\n       SAW: ${String(typeof saw === "string" ? saw : JSON.stringify(saw)).slice(0, 400)}` : ""}`);
  if (!ok) failures.push(label);
}

mkdirSync(SHOTS, { recursive: true });
const server = spawn("python", ["-I", join(HERE, "persist_panel.py"), "0.9"], { stdio: "ignore" });
const profile = mkdtempSync(join(tmpdir(), "hive-edge-"));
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
  const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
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
  await send("Page.enable"); await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1230, height: 1000, deviceScaleFactor: 1, mobile: false });

  // 1. the button under the box
  expect("1. the page loads", await until(`document.getElementById("pill").textContent !== "checking..." && !!document.getElementById("chip-persist").innerText`, 25), await text("#pill"));
  expect("1. a Persistent button sits under the box and says off", (await text("#chip-persist")) === "Persistent off", await text("#chip-persist"));
  const row = await js(`(() => { const chips = document.querySelector(".chips").getBoundingClientRect(), box = document.querySelector(".box").getBoundingClientRect();
    const tops = [...document.querySelectorAll(".chips .chip")].map(c => Math.round(c.getBoundingClientRect().top));
    return { right: Math.round(chips.right), boxRight: Math.round(box.right), oneRow: new Set(tops).size === 1, count: tops.length, page: document.documentElement.scrollWidth, win: innerWidth }; })()`);
  expect("1. at 1230 wide the three buttons are on one row, inside the box's width, and nothing scrolls sideways", row.count === 3 && row.oneRow && row.right <= row.boxRight + 1 && row.page <= row.win, row);
  expect("1. no job line shows when there is no persistent job", (await js(`getComputedStyle(document.getElementById("jobbar")).display`)) === "none");

  // 2. its menu
  await click("#chip-persist");
  const menu = await text(".menu");
  expect("2. the menu has the switch, How long, Start again after Windows restarts and Open the job folder",
    /Persistent mode/.test(menu) && /How long Until the job is done/.test(menu) && /Start again after Windows restarts/.test(menu) && /Open the job folder/.test(menu), menu);
  expect("2. the menu says what the mode does, in plain words", /round after round/.test(menu) && /nothing waits for you/.test(menu) && /carries on after a restart/.test(menu), menu);
  expect("2. Open the job folder is greyed out: this conversation has no job yet", await js(`[...document.querySelectorAll(".menu .mi")].find(b => b.innerText.includes("Open the job folder")).classList.contains("off")`));
  const fits = await js(`(() => { const r = document.querySelector(".menu").getBoundingClientRect(); return { top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), right: Math.round(r.right), h: innerHeight, w: innerWidth }; })()`);
  expect("2. the whole menu is inside the window", fits.top >= 0 && fits.bottom <= fits.h && fits.left >= 0 && fits.right <= fits.w, fits);
  await click(".menu .mi", "Persistent mode");
  expect("2. the switch turns it on: the button lights up and says until done", (await text("#chip-persist")) === "Persistent until done" && await js(`document.getElementById("chip-persist").classList.contains("lit")`), await text("#chip-persist"));
  expect("2. the menu stays open with the switch shown on", await js(`!!document.querySelector(".menu .mi .sw.on")`));
  expect("2. the welcome line now says what Persistent mode will do", /Persistent mode is on\. Describe the long job/.test(await thread()), await thread());
  expect("2. the box now says it is for a long job", /Describe the long job/.test(await js(`document.getElementById("ask").placeholder`)), await js(`document.getElementById("ask").placeholder`));
  await click(".menu .mi", "How long");
  await shot("persist-1-menu.png");
  const over = await js(`(() => { const m = [...document.querySelectorAll(".menu")].map(e => e.getBoundingClientRect()); if (m.length !== 2) return { menus: m.length };
    const [a, b] = m; return { menus: 2, overlap: Math.round(Math.min(a.right, b.right) - Math.max(a.left, b.left)), inside: m.every(r => r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight) }; })()`);
  expect("2. the choices open beside the menu without covering its words, all inside the window", over.menus === 2 && over.overlap <= 12 && over.inside, over);
  const fly = await js(`[...document.querySelectorAll(".menu")].map(m => m.innerText.replace(/\\s+/g, " ")).pop()`);
  expect("2. How long opens its choices beside the menu: until done, or 1 hour to 7 days", /Until the job is done/.test(fly) && /1 hour/.test(fly) && /12 hours/.test(fly) && /7 days/.test(fly) && /in your message works too/.test(fly), fly);
  await click(".menu .mi", "4 hours");
  expect("2. picking 4 hours shows on the button", (await text("#chip-persist")) === "Persistent 4 hours", await text("#chip-persist"));
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
  await sleep(200);
  expect("2. Escape closes the menu", (await js(`document.querySelectorAll(".menu").length`)) === 0);
  await send("Page.reload"); await sleep(600);
  expect("2. the choices are remembered when the window is opened again", await until(`document.getElementById("chip-persist").innerText.replace(/\\s+/g, " ").trim() === "Persistent 4 hours"`, 20), await text("#chip-persist"));

  // 3. a persistent job, start to finish
  await type("Find every newspaper article about the Hartwell family in the Ayrshire papers, 1885 to 1900.");
  expect("3. Enter starts it: the job line appears above the box", await until(`getComputedStyle(document.getElementById("jobbar")).display === "flex"`, 15), await text("#jobbar"));
  const bar = await text("#jobbar");
  expect("3. the job line says until when (4 hours from now) and which round", /Persistent job · until \S+.* · round 1/.test(bar) && /Job folder/.test(bar) && /Stop/.test(bar), bar);
  expect("3. the conversation shows his message and that the swarm runs each round by itself", await until(`/it plans and runs each round by itself/.test(document.getElementById("thread").innerText)`, 10), await thread());
  expect("3. there is no Run this plan button to press", !(await js(`[...document.querySelectorAll("#thread button")].some(b => /Run this plan/.test(b.innerText))`)));
  expect("3. round 1 ends and shows as one line, with the supervisor's ruling under it",
    await until(`!!document.querySelector("#thread .round") && !!document.querySelector("#thread .pcheck.v-on_track")`, 30), await thread());
  expect("3. the ruling says what the next round must do", /Supervisor after round 1: on track\. .*Next round: Search the Kilmarnock Standard/.test(await thread()), await thread());
  expect("3. the box now says that what he types is added to the job", /Add something while it works/.test(await js(`document.getElementById("ask").placeholder`)));

  expect("3. a Supervisor light is in the swarm lights while the job runs", /Supervisor/.test(await text("#lights")), await text("#lights"));

  // 4. saying something while it works
  await type("also check the Irvine Times");
  expect("4. a message sent mid-job is answered at once as an addition", await until(`/Added to the job\\./.test(document.getElementById("thread").innerText)`, 10), await thread());
  expect("4. the answer says where the job stands", /Where it stands: .*1 round\(s\) finished, 3 steps passed/.test(await thread()), await thread());
  const order = await js(`(() => { const t = document.getElementById("thread").innerText; return { r1: t.indexOf("Supervisor after round 1"), added: t.indexOf("Added to the job"), live: t.lastIndexOf("Stop the persistent job") }; })()`);
  expect("4. it sits where it happened: after round 1's ruling and above the line that says what is going on now", order.r1 >= 0 && order.r1 < order.added && order.added < order.live, order);
  expect("4. the job did not stop: the job line is still there", (await js(`getComputedStyle(document.getElementById("jobbar")).display`)) === "flex");
  expect("4. round 2 ends with a step not passed, and the supervisor calls it off track (amber)",
    await until(`!!document.querySelector("#thread .pcheck.v-off_track")`, 40) && /Round 2 · 1 of 3 steps passed/.test(await thread()), await thread());
  await shot("persist-2-running.png");
  await click("#thread .round > summary");
  expect("4. clicking a round opens its write-up, its plan and its Files and Report buttons",
    await js(`(() => { const d = document.querySelector("#thread .round"); return d.open && /Two articles were found in the Ayr Advertiser/.test(d.innerText) && /The plan for this round/.test(d.innerText) && d.querySelectorAll("button[data-act]").length === 2; })()`), await text("#thread .round"));
  const roundsNow = await js(`document.querySelectorAll("#thread .round").length`);
  expect("4. an opened round stays open when a later round ends and the list is drawn again",
    await until(`document.querySelectorAll("#thread .round").length > ${roundsNow}`, 40) && await js(`document.querySelector("#thread .round").open`), roundsNow);

  // 5. the end
  expect("5. the job ends by itself with the report in the conversation", await until(`/Seven articles name the Hartwell family/.test(document.getElementById("thread").innerText) && getComputedStyle(document.getElementById("jobbar")).display === "none"`, 90), await thread());
  const end = await thread();
  expect("5. four rounds and four rulings are listed, the last one finished (green)", (await js(`document.querySelectorAll("#thread .round").length`)) === 4 && await js(`!!document.querySelector("#thread .pcheck.v-finished")`), end);
  expect("5. the facts under the report are counted by code", /The supervisor ruled it finished\. 4 rounds · 10 of 12 steps passed their check/.test(end) && /4 supervisor checks/.test(end), end.slice(-600));
  expect("5. the report's table is drawn as a table", (await js(`document.querySelectorAll("#thread .md table tr").length`)) >= 4);
  expect("5. a Job folder button is under the report", await js(`[...document.querySelectorAll("#thread button[data-act='open-mission']")].length >= 1`));
  expect("5. the box goes back to describing a long job", /Describe the long job/.test(await js(`document.getElementById("ask").placeholder`)));
  await js(`document.getElementById("scroll").scrollTop = document.getElementById("scroll").scrollHeight`);
  await sleep(300);
  await shot("persist-3-finished.png");
  await click("#chip-persist");
  expect("5. the menu now offers the job folder, with what is in it", /Open the job folder This conversation's job: 4 rounds, 3 finished files/.test(await text(".menu")), (await text(".menu")).slice(-300));
  await clickAt(600, 300);

  // 6. Stop, from the job line
  await type("now do the same for the 1870s");
  expect("6. a new message with Persistent on carries the job on (round 5)", await until(`/round 5/.test(document.getElementById("jobbar").innerText)`, 20), await text("#jobbar"));
  await sleep(1500);
  await click("#jobbar button.stop");
  expect("6. Stop on the job line ends it: the line goes and a report of what there is appears", await until(`getComputedStyle(document.getElementById("jobbar")).display === "none" && /Stopped by you at/.test(document.getElementById("thread").innerText)`, 15), await thread());
  expect("6. the earlier turn still shows its own four rounds and report", (await js(`document.querySelectorAll("#thread .turn")[0].querySelectorAll(".round").length`)) === 4);

  // 7. narrower and wider windows
  for (const width of [1040, 1700]) {
    await send("Emulation.setDeviceMetricsOverride", { width, height: 1000, deviceScaleFactor: 1, mobile: false });
    await sleep(500);
    const w = await js(`(() => { const chips = document.querySelector(".chips").getBoundingClientRect(), box = document.querySelector(".box").getBoundingClientRect();
      return { right: Math.round(chips.right), boxRight: Math.round(box.right), page: document.documentElement.scrollWidth, win: innerWidth,
               oneRow: new Set([...document.querySelectorAll(".chips .chip")].map(c => Math.round(c.getBoundingClientRect().top))).size === 1 }; })()`);
    expect(`7. at ${width} wide the buttons under the box still fit on one row`, w.oneRow && w.right <= w.boxRight + 1 && w.page <= w.win, w);
  }
} catch (error) {
  expect("the test ran to the end", false, error.stack || String(error));
} finally {
  try { ws && ws.close(); } catch {}
  edge.kill(); server.kill();
  await sleep(600);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
console.log(failures.length ? `\n${failures.length} FAILED` : "\nALL PASS");
process.exit(failures.length ? 1 : 0);
