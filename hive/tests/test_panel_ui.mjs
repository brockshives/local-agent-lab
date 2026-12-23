// Drives the real Agent Swarm panel in a headless Edge with real mouse clicks, start to finish:
// numbers shown -> pick agents and lineup -> Start swarm -> Run job -> Report -> Stop swarm.
//
//   node tests\test_panel_ui.mjs [quick]        (run from the hive folder; the panel must be running, the swarm off)
//
// "quick" stops after the checks that need no model (numbers, picking, the slow-click check).
// Screenshots go to tests\panel-shots\. Needs Node 22+ (built-in WebSocket) and Microsoft Edge. No packages.
import { spawn } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const SHOTS = join(HERE, "panel-shots");
const EDGE = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const PANEL = "http://127.0.0.1:9494/";
const PORT = 9333;
const quick = process.argv.includes("quick");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const failures = [];
function expect(label, ok, saw) {
  console.log(`${ok ? "ok  " : "FAIL"} ${label}${saw !== undefined ? `\n       SAW: ${String(saw).slice(0, 300)}` : ""}`);
  if (!ok) failures.push(label);
}

mkdirSync(SHOTS, { recursive: true });
const profile = mkdtempSync(join(tmpdir(), "hive-edge-"));
const edge = spawn(EDGE, ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
  "--window-size=1700,1300", "--no-first-run", "--disable-extensions", "about:blank"], { stdio: "ignore" });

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
  const r = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
  writeFileSync(join(SHOTS, name), Buffer.from(r.data, "base64"));
}
// A real mouse click at the middle of the element. holdMs = how long the button stays down.
async function click(selector, holdMs = 40) {
  const p = await js(`(() => { const e = document.querySelector(${JSON.stringify(selector)}); if (!e) return null;
    e.scrollIntoView({ block: "center" }); const r = e.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2, disabled: !!e.disabled }; })()`);
  if (!p) throw new Error("no element " + selector);
  await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: p.x, y: p.y });
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: p.x, y: p.y, button: "left", clickCount: 1 });
  await sleep(holdMs);
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: p.x, y: p.y, button: "left", clickCount: 1 });
  await sleep(250);
  return p;
}
async function until(expression, seconds, every = 500) {
  const end = Date.now() + seconds * 1000;
  let last;
  while (Date.now() < end) {
    try { last = await js(expression); } catch { last = null; }    // the page may still be loading
    if (last) return last;
    await sleep(every);
  }
  return false;
}
const text = id => js(`document.getElementById(${JSON.stringify(id)}).innerText`);

try {
  let target;
  for (let i = 0; i < 60 && !target; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/new?${PANEL}`, { method: "PUT" });
      target = await r.json();
    } catch { await sleep(250); }
  }
  if (!target) throw new Error("Edge did not start");
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  ws.onmessage = event => {
    const m = JSON.parse(event.data);
    if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result); }
  };
  await send("Page.enable"); await send("Runtime.enable");

  // 1. the page loads and shows live numbers
  const loaded = await until(`document.getElementById("pill").textContent !== "checking..." && document.querySelectorAll(".meter").length >= 4`, 20);
  expect("1. the panel loads and shows four live meters (GPU memory, RAM, SSD, CPU)", !!loaded, await text("pill"));
  // the panel refreshes its picture of the swarm every couple of seconds: give it that long to notice a swarm that was just stopped
  await until(`document.getElementById("pill").textContent === "Swarm is off"`, 15);
  expect("1. it says the swarm is off", (await text("pill")) === "Swarm is off", await text("pill"));
  await js(`fetch("/api/new-conversation", { method: "POST", headers: { "X-Hive-Token": TOKEN, "Content-Type": "application/json" }, body: "{}" }).then(r => r.json())`);
  expect("1. a new conversation starts empty and says so", await until(`/nothing remembered yet/.test(document.getElementById("convinfo").textContent)`, 8), await text("convinfo"));

  // 1a. the layout (2026-12-21): a side panel on the left, the conversation, the box docked at the bottom with a
  //     menu chip under it, and a panel on the right that holds the agents, the setup and the files.
  expect("1a. the left panel shows the PC's live numbers", await until(`/Graphics memory\\s+[\\d.]+ \\/ [\\d.]+ GB/.test(document.getElementById("pc").innerText) && /Processor\\s+\\d+%/.test(document.getElementById("pc").innerText)`, 10), await text("pc"));
  const dock = await js(`(() => { const b = document.querySelector(".box").getBoundingClientRect(), t = document.getElementById("thread").getBoundingClientRect(); return { boxBottom: Math.round(b.bottom), page: innerHeight, threadAbove: t.top < b.top }; })()`);
  expect("1a. the box is docked at the bottom of the window, under the conversation", dock.page - dock.boxBottom < 80 && dock.threadAbove, JSON.stringify(dock));
  expect("1a. the chip under the box names the swarm and the agent count", /^.+ \d agents?$/.test((await text("chip-swarm")).replace(/\s+/g, " ").trim()), await text("chip-swarm"));
  expect("1a. the right panel is closed to begin with", (await js(`getComputedStyle(document.getElementById("drawer")).display`)) === "none");
  expect("1a. the conversation that was just set aside is listed under Earlier conversations", await until(`document.querySelectorAll("#recents .recent").length >= 1`, 12), await text("recents"));
  await click("#drawerbtn");
  expect("1a. 'Agents, setup and files' opens the right panel, and the page is still there", (await js(`getComputedStyle(document.getElementById("drawer")).display`)) === "flex" && (await js(`document.querySelector(".main").getBoundingClientRect().width`)) > 400);
  // 1a2. at the size the app opens (and narrower), the right panel must not crush the conversation:
  //      The user's window was about 1230 wide and the conversation was squeezed into a strip.
  for (const width of [1230, 1040]) {
    await send("Emulation.setDeviceMetricsOverride", { width, height: 1000, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    const room = await js(`(() => { const m = document.querySelector(".main").getBoundingClientRect(), d = document.getElementById("drawer").getBoundingClientRect(), b = document.querySelector(".box").getBoundingClientRect(); return { main: Math.round(m.width), drawer: Math.round(d.width), box: Math.round(b.width), drawerRight: Math.round(d.right), page: innerWidth }; })()`);
    expect(`1a2. in a window ${width} wide, with the right panel open, the conversation keeps at least 500 of room and nothing hangs off the edge`,
      room.main >= 500 && room.box >= 440 && room.drawer >= 380 && room.drawerRight <= room.page, JSON.stringify(room));
  }
  await send("Emulation.clearDeviceMetricsOverride");
  await sleep(400);
  // Swarm setup is folded in the right panel; open it the way a person would, by its heading.
  await click("#setupwrap > summary");
  expect("1b. Swarm setup is folded by default and says what will be used", /will use: .+ agents?, [0-9.]+ GB of GPU memory/.test(await text("setupsum")), await text("setupsum"));
  // 2. picking agents and a lineup updates the cost line with MEASURED numbers
  await click('#counts button[data-n="4"]'); await click('.lineup[data-l="inkling"]');
  let summary = await text("summary");
  expect("2. '4' + 'Inkling swarm' shows measured GPU memory, RAM, SSD and speed",
    /^4 agents, Inkling swarm: GPU memory \d+\.\d GB, RAM \d+\.\d GB, SSD \d+\.\d GB.*Measured on this PC\..*tokens a second/s.test(summary), summary);
  const meters = await js(`[...document.querySelectorAll(".meter")].map(m => m.innerText.replace(/\\n+/g, " | "))`);
  expect("2. the GPU meter says whether it fits", /This swarm needs \d+\.\d GB \(measured on this PC\): (fits|does not fit)/.test(meters[0]), meters.join("\n            "));
  expect("2. the CPU meter shows the measured figure under a running swarm", /about \d+% \(measured\)/.test(meters[3]), meters[3]);
  await shot("1-off-4-inkling.png");

  // 3. a combination that does not fit the card is refused in words
  await click('#counts button[data-n="6"]'); await click('.lineup[data-l="ladder"]');
  const six = await js(`document.querySelector(".meter .sub").innerText`);
  expect("3. '6' + 'Two-family ladder' is shown as too big for this card", /too big for this card/.test(six), six);
  await shot("2-too-big.png");

  // 4. a slow click (button held down across a screen refresh) must still count
  await click('#counts button[data-n="2"]', 1900);
  summary = await text("summary");
  expect("4. a slow click on '2' (held 1.9 s, longer than one screen refresh) still selects 2", /^2 agents/.test(summary), summary);

  // 4b. the chooser explains itself, and the custom swarm can be built
  const cards = await js(`[...document.querySelectorAll(".lineup")].map(c => ({ key: c.dataset.l, when: /Pick it when:/.test(c.innerText), gives: /You give up:/.test(c.innerText) }))`);
  expect("4b. five swarms are offered and every card says when to pick it and what you give up",
    cards.length === 5 && cards.every(c => c.when && c.gives), cards.map(c => c.key).join(", "));
  expect("4b. a 'Not sure?' guide sits above the cards", /Not sure\?/.test(await js(`document.querySelector(".guide").innerText`)));
  await click('#counts button[data-n="2"]'); await click('.lineup[data-l="custom"]');
  expect("4b. choosing Custom swarm opens the builder", (await js(`document.getElementById("custombox").style.display`)) === "block");
  const setSel = (id, value) => js(`(() => { const s = document.getElementById(${JSON.stringify(id)}); s.value = ${JSON.stringify(value)}; s.dispatchEvent(new Event("change")); })()`);
  await setSel("c-worker", "qwen9"); await sleep(1200);
  await setSel("c-second", ""); await sleep(1200);
  await setSel("c-judge", "bolt");
  const built = await until(`/Qwen3\\.5 9B for every worker.*Bolt E4B reviews/.test(document.querySelector('.lineup[data-l="custom"]').innerText) && document.getElementById("summary").innerText`, 12);
  expect("4b. the custom pick (Qwen workers, Bolt reviewer) is saved and its cost is added up from measurements",
    !!built && /^2 agents, Custom swarm: GPU memory \d+\.\d GB.*Added up from each model's own measurement/s.test(built), built || await text("summary"));
  const opts = await js(`({ second: [...document.getElementById("c-second").options].map(o => o.value), judge: [...document.getElementById("c-judge").options].map(o => o.value) })`);
  expect("4b. the worker's own model is not offered as its second try or its reviewer", !opts.second.includes("qwen9") && !opts.judge.includes("qwen9"), JSON.stringify(opts));
  await shot("2b-custom.png");
  if (!quick) {
    await click("#start");
    const cup = await until(`document.getElementById("pill").textContent.startsWith("Swarm is up: Custom swarm, 2 agents")`, 120);
    expect("4c. the custom swarm starts", !!cup, await text("pill"));
    const chips = await js(`fetch("/api/state", { headers: { "X-Hive-Token": TOKEN } }).then(r => r.json()).then(s => Object.entries(s.status.roles).map(([r, v]) => r + "=" + v.model + "x" + v.slots).join(", "))`);
    expect("4c. it is serving exactly what was picked", chips === "worker=qwen9x2, judge=boltx2", chips);
    await click("#stop2");
    expect("4c. and stops", !!(await until(`document.getElementById("pill").textContent === "Swarm is off"`, 90)), await text("pill"));
  }

  // 4d. the same choices from the menu under the box: rows with an arrow open more choices beside them
  const menuItem = label => `[...document.querySelectorAll(".menu .mi")].reverse().find(b => b.querySelector(".l").textContent.trim().startsWith(${JSON.stringify(label)}))`;
  const clickItem = async label => {
    const p = await js(`(() => { const e = ${menuItem(label)}; if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
    if (!p) throw new Error("no menu row " + label);
    await send("Input.dispatchMouseEvent", { type: "mousePressed", x: p.x, y: p.y, button: "left", clickCount: 1 });
    await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: p.x, y: p.y, button: "left", clickCount: 1 });
    await sleep(300);
  };
  await click("#chip-setup");
  expect("4d. the Swarm setup button under the box opens the menu", (await js(`document.querySelectorAll(".menu").length`)) === 1 && /Which swarm/.test(await js(`document.querySelector(".menu").innerText`)));
  await click("#chip-setup");
  expect("4d. clicking it again closes the menu", (await js(`document.querySelectorAll(".menu").length`)) === 0);
  await click("#chip-swarm");
  expect("4d. the chip opens a menu with Which swarm, Agents, Computer use and Start", /Which swarm.*Agents working at once.*Computer use.*Start the swarm now/s.test(await js(`document.querySelector(".menu").innerText`)), await js(`(document.querySelector(".menu") || {}).innerText`));
  await clickItem("Agents working at once");
  expect("4d. the Agents row opens a second menu beside it with 1 to 6, each with its cost", (await js(`document.querySelectorAll(".menu").length`)) === 2 && /3 agents\s+[\d.]+ GB of GPU memory/.test(await js(`document.querySelectorAll(".menu")[1].innerText`)), await js(`document.querySelectorAll(".menu")[1]?.innerText`));
  // 4g. the numbers needed to choose are in the same place as the choices
  const verdict = /(fits · [\d.]+ GB spare|[\d.]+ GB short|too big for this card)/;
  const agentsFly = await js(`(() => { const m = document.querySelectorAll(".menu")[1]; return { info: (m.querySelector(".minfo") || {}).innerText || "", bars: m.querySelectorAll(".minfo .bar").length, rows: [...m.querySelectorAll(".mi")].map(b => b.innerText.replace(/\\s+/g, " ")) }; })()`);
  expect("4g. the Agents choices start with this PC's graphics memory and memory, in use and free, with a bar each and what the current pick needs",
    /Graphics memory\s+[\d.]+ of [\d.]+ GB in use · [\d.]+ GB free/.test(agentsFly.info) && /needs [\d.]+ GB: /.test(agentsFly.info) && verdict.test(agentsFly.info) &&
    /Memory\s+[\d.]+ of [\d.]+ GB in use/.test(agentsFly.info) && agentsFly.bars === 2, agentsFly.info.replace(/\s+/g, " "));
  expect("4g. each agent count says what it needs (GPU memory and RAM) and exactly how it fits right now",
    agentsFly.rows.length === 6 && agentsFly.rows.every(r => /[\d.]+ GB of GPU memory, [\d.]+ GB of RAM/.test(r) && verdict.test(r)), agentsFly.rows.join(" | "));
  await clickItem("3 agents");
  expect("4d. choosing 3 agents there changes the setup and the chip", /^3 agents/.test(await text("summary")) && /3 agents/.test(await text("chip-swarm")), `${await text("summary")} | ${await text("chip-swarm")}`);
  await clickItem("Which swarm");
  const whichFly = await js(`(() => { const m = document.querySelectorAll(".menu")[1]; return { info: (m.querySelector(".minfo") || {}).innerText || "", rows: [...m.querySelectorAll(".mi")].map(b => b.innerText.replace(/\\s+/g, " ")) }; })()`);
  expect("4g. the Which swarm choices start with the same numbers, and every swarm says what it needs with 3 agents and exactly how it fits",
    /Graphics memory\s+[\d.]+ of [\d.]+ GB in use · [\d.]+ GB free/.test(whichFly.info) && whichFly.rows.length === 5 &&
    whichFly.rows.every(r => /With 3 agents: [\d.]+ GB of GPU memory, [\d.]+ GB of RAM/.test(r) && verdict.test(r)), whichFly.info.replace(/\s+/g, " ") + " || " + whichFly.rows.join(" | "));
  // the verdict is the same sum the setup panel shows for the pick
  const agree = await js(`(() => { const info = document.querySelectorAll(".menu")[1].querySelector(".minfo .mnote").innerText, panel = document.querySelector(".meter .sub").innerText; const a = /fits · ([\\d.]+) GB spare/.exec(info), b = /fits, ([\\d.]+) GB spare/.exec(panel); return { info, panel: panel.slice(0, 160), same: a && b ? Math.abs(+a[1] - +b[1]) <= 0.3 : /short|too big/.test(info) === /does not fit|too big/.test(panel) }; })()`);
  expect("4g. the menu's verdict agrees with the setup panel's for the same pick", agree.same === true, JSON.stringify(agree));
  await clickItem("Light swarm");
  expect("4d. choosing Light swarm there changes the setup and the chip", /^3 agents, Light swarm/.test(await text("summary")) && /Light swarm/.test(await text("chip-swarm")), `${await text("summary")} | ${await text("chip-swarm")}`);
  await clickItem("Computer use");
  expect("4d. the Computer use switch in the menu and the one in Swarm setup are the same switch", (await js(`document.getElementById("computer").checked`)) === true && (await js(`!!document.querySelector(".menu .sw.on")`)));
  await clickItem("Computer use");
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
  expect("4d. Esc closes the menu, and Computer use is off again", (await js(`document.querySelectorAll(".menu").length`)) === 0 && (await js(`document.getElementById("computer").checked`)) === false);
  await shot("2c-menu-choices.png");

  // 4f. the same setup as a card in the left panel: rows open their choices beside them
  expect("4f. the left panel has a Swarm setup card showing the swarm and the agent count", /Swarm setup\s+Which swarm\s+Light swarm\s+Agents at once\s+3\s+Computer use\s+Start the swarm/.test((await text("swarmcard")).replace(/\s+/g, " ")), (await text("swarmcard")).replace(/\s+/g, " "));
  await click('#swarmcard [data-s="agents"]');
  const side = await js(`(() => { const m = document.querySelector(".menu"), c = document.getElementById("swarmcard").getBoundingClientRect(); if (!m) return null; const r = m.getBoundingClientRect(); return { beside: r.left >= c.right, onPage: r.bottom <= innerHeight && r.top >= 0, text: m.innerText.replace(/\\s+/g, " ") }; })()`);
  expect("4f. its Agents row opens the choices beside the left panel, fully on the page, with this PC's numbers on top",
    !!side && side.beside && side.onPage && /1 agent/.test(side.text) && /^Graphics memory [\d.]+ of [\d.]+ GB in use · [\d.]+ GB free/.test(side.text), JSON.stringify(side).slice(0, 300));
  await clickItem("5 agents");
  expect("4f. choosing 5 agents there changes the setup everywhere", /^5 agents, Light swarm/.test(await text("summary")) && /5 agents/.test(await text("chip-swarm")) && /Agents at once\s+5/.test(await text("swarmcard")), `${await text("summary")} | ${await text("chip-swarm")}`);
  await click('#swarmcard [data-s="computer"]');
  expect("4f. the card's Computer use switch is the same switch as the others", (await js(`document.getElementById("computer").checked`)) === true && (await js(`!!document.querySelector("#swarmcard .sw.on")`)) && (await js(`document.querySelectorAll(".menu").length`)) === 0);
  await click('#swarmcard [data-s="computer"]');
  expect("4f. and off again", (await js(`document.getElementById("computer").checked`)) === false);
  await shot("2d-left-card.png");

  // 4e. an earlier conversation comes back with a click, and the one in front is kept
  const kept = await js(`document.querySelectorAll("#recents .recent").length`);
  if (kept) {
    const title = await js(`document.querySelector("#recents .recent span").textContent`);
    await click("#recents .recent");
    const back = await until(`[...document.querySelectorAll("#thread .turn")].filter(e => e.id !== "turn-note").length >= 1 && document.getElementById("thread").innerText`, 10);
    expect("4e. clicking an earlier conversation brings its messages back", !!back && back.replace(/\s+/g, " ").includes(title.replace(/…$/, "").slice(0, 30)), `${title} | ${(back || "").replace(/\s+/g, " ").slice(0, 120)}`);
    await click("#newconv");
    expect("4e. New conversation sets it aside again and starts empty", await until(`/nothing remembered yet/.test(document.getElementById("convinfo").textContent) && document.querySelectorAll("#recents .recent").length === ${kept}`, 12), await text("convinfo"));
  }

  await click('#counts button[data-n="4"]'); await click('.lineup[data-l="inkling"]');
  if (quick) throw "quick";

  // 5. Start swarm
  const before = await text("pill");
  await click("#start");
  const up = await until(`document.getElementById("pill").textContent.startsWith("Swarm is up")`, 180);
  expect("5. Start swarm brings the swarm up", !!up, `${before} -> ${await text("pill")}`);
  await shot("3-up.png");
  // 5a. Swarm lights in the left panel: one per member of the swarm, all dark while nothing is happening
  const dark = await until(`(() => { const b = document.getElementById("lights"); return getComputedStyle(b).display !== "none" && !b.querySelector(".lrow.on") && b.innerText.replace(/\\s+/g, " "); })()`, 10);
  expect("5a. with the swarm up and idle, the lights list the foreman, four agents and the reviewer, all dark",
    /^Swarm lights Foreman Idle Agent 1 Idle Agent 2 Idle Agent 3 Idle Agent 4 Idle Reviewer Idle$/.test(dark || ""), dark || await text("lights"));
  const tips = await js(`[...document.querySelectorAll("#lights .lrow")].map(r => ({ who: r.querySelector("b").textContent, name: r.querySelector("b").title, act: r.querySelector("span:last-child").title }))`);
  expect("5a. hovering a name in the lights says which model it is and what its job is; hovering the action explains it",
    tips.length === 6 && /^The foreman is Inkling 2 Mini.*the same model as the agents/.test(tips[0].name) &&
    tips.filter(t => /^Agent/.test(t.who)).every(t => /^Agent \d is Inkling 2 Mini/.test(t.name) && /Waiting for a step/.test(t.act)) &&
    /^The reviewer is Gemma 4 12B.*never reviews its own work/.test(tips[5].name) && tips[5].act.length > 10, JSON.stringify(tips).slice(0, 500));
  // from here on, note every light that comes on, so quick ones (a review lasts seconds) are not missed
  await js(`(() => { window.__lit = new Set(); window.__litTimer = setInterval(() => document.querySelectorAll("#lights .lrow.on").forEach(r => window.__lit.add(r.querySelector("b").textContent.replace(/ \\d+$/, "") + ":" + r.className.replace("lrow on ", ""))), 120); })()`);

  // 5b. tell it what you want: the foreman turns plain words into a plan, shown before anything runs
  //     One conversation: what you send, the plan, the progress and the written response all appear in it.
  const lastTurn = `(() => { const t = [...document.querySelectorAll("#thread .turn")].filter(e => e.id !== "turn-note"); return t[t.length - 1]; })()`;
  expect("5b. one box to say what you want, with Speak and Send",
    await js(`!!document.getElementById("ask") && !!document.getElementById("mic") && !document.getElementById("planit").disabled && document.getElementById("planit").textContent === "Send"`));
  const turnsBefore = await js(`[...document.querySelectorAll("#thread .turn")].filter(e => e.id !== "turn-note").length`);
  await js(`(() => { const a = document.getElementById("ask"); a.focus(); a.value = "write me three short limericks, each about a different farm animal, then put all three into one file with a title"; })()`);
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
  const thinking = await until(`(() => { const t = ${lastTurn}; return t && /Working out a plan/.test(t.innerText) ? t.innerText + " || " + document.getElementById("orch").innerText : ""; })()`, 20, 300);
  expect("5b. Enter sends it: your message appears in the conversation and the swarm says it is planning", /^You\s+write me three short limericks.*Working out a plan/s.test(thinking || ""), (thinking || "").replace(/\s+/g, " ").slice(0, 160));
  expect("5b. the box is cleared after sending", (await js(`document.getElementById("ask").value`)) === "");
  const planned = await until(`(() => { const t = ${lastTurn}; if (!t) return ""; return t.querySelector('[data-act="run"]') ? t.innerText : (/could not plan/.test(t.innerText) ? "FAILED " + t.innerText : ""); })()`, 300, 1000);
  expect("5b. the plan comes back in the same conversation, with a Run button; nothing has run", !!planned && !planned.startsWith("FAILED") && /step\(s\)/.test(planned) && /Run this plan/.test(planned) && /nothing has run yet/.test(planned), (planned || "nothing").replace(/\s+/g, " ").slice(0, 380));
  expect("5b. it is one more turn in the thread, not a separate area", (await js(`[...document.querySelectorAll("#thread .turn")].filter(e => e.id !== "turn-note").length`)) === turnsBefore + 1);
  await shot("3b-plan.png");
  if (planned && !planned.startsWith("FAILED")) {
    await click('#thread [data-act="run"]');
    const working = await until(`(() => { const t = ${lastTurn}; return /Working…/.test(t.children[1].innerText) ? t.children[1].innerText : ""; })()`, 30, 300);
    expect("5b. while they work, a progress line shows in the conversation", /Working… \(\d+ of \d+ steps passed/.test(working || ""), (working || "").replace(/\s+/g, " ").slice(0, 140));
    const answer = await until(`(() => { const t = ${lastTurn}, m = t.children[1].querySelector(".md"); return m && t.children[1].querySelector('[data-act="files"]') ? { text: m.innerText, heads: m.querySelectorAll("h2, h3, h4").length, lists: m.querySelectorAll("li").length, raw: /^#|\\*\\*/m.test(m.innerText), buttons: [...t.children[1].querySelectorAll("button")].map(b => b.innerText) } : null; })()`, 360, 1000);
    expect("5b. the written response arrives in the conversation: formatted, with the facts line and Files / Report buttons",
      !!answer && /(\d+) of \1 steps passed their check/.test(answer.text) && /limerick/i.test(answer.text) && !answer.raw && answer.buttons.length === 2,
      answer ? `${answer.heads} headings, ${answer.lists} list items | ${answer.text.replace(/\s+/g, " ").slice(0, 260)} ... ${answer.text.replace(/\s+/g, " ").slice(-150)}` : "no response appeared");
    await shot("3c-response.png");
    // 5d. how the swarm worked as a unit: one folded line under the response, written by code from the records
    const team = await until(`(() => { const t = ${lastTurn}, d = t.querySelector(".teamfold"); return d ? { open: d.open, head: d.querySelector("summary").innerText, rows: [...d.querySelectorAll("li")].map(l => l.textContent) } : null; })()`, 15);
    expect("5d. under the response one folded line says how the swarm did it; inside is one short line per step: which agent and model, how many tries, what the check and the reviewer did",
      !!team && !team.open && /^How the swarm did it: \d+ steps · \d+ needed no corrections · the scripted check sent work back .+ · the reviewer asked for fixes /.test(team.head) &&
      team.rows.length >= 2 && team.rows.every(r => /: Agent \d, .+, \d+ tr(y|ies), /.test(r) && r.length < 420) && team.rows.some(r => /reviewed and passed by|the reviewer asked for fixes/.test(r)),
      team ? team.head + " || " + team.rows.join(" || ") : "no fold appeared");
    const lit = await js(`[...window.__lit].sort()`);
    expect("5a. while that job was planned, worked on and reviewed, the right lights came on: the foreman's, agents', and the reviewer's",
      lit.includes("Foreman:think") && lit.some(l => /^Agent:(think|write|work|wait)$/.test(l)) && lit.includes("Reviewer:review"), lit.join(", "));
    expect("5a. when the job is over every light is dark again", await until(`!document.querySelector("#lights .lrow.on")`, 20), await text("lights"));
    // a follow-up in the same conversation is answered from memory: no plan, no agents
    await js(`(() => { const a = document.getElementById("ask"); a.focus(); a.value = "which three animals did you write the limericks about? just answer"; })()`);
    await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
    await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
    const followup = await until(`(() => { const t = ${lastTurn}; return t && /which three animals/.test(t.innerText) && (/No agents were needed/.test(t.innerText) || t.querySelector('[data-act="run"]')) ? { text: t.innerText, planned: !!t.querySelector('[data-act="run"]') } : null; })()`, 240, 1000);
    expect("5c. a follow-up is answered from the conversation's memory, without planning a job",
      !!followup && !followup.planned && /No agents were needed/.test(followup.text), followup ? followup.text.replace(/\s+/g, " ").slice(0, 300) : "no reply");
    expect("5c. the header says the conversation is remembered, and there is a New conversation button",
      /remember/.test(await text("convinfo")) && await js(`!!document.getElementById("newconv")`), await text("convinfo"));
    await click('#thread [data-act="files"]');
    const files = await until(`document.getElementById("results").style.display === "block" && document.getElementById("more").open && document.getElementById("results").innerText.slice(0, 80)`, 10);
    expect("5b. 'Files it produced' opens the files for that job", !!files, files || "");
    // 5e. The user does not want the job list, step table and log in the panel: the files show on their own
    const shown = await js(`(() => { const vis = e => !!e && e.getBoundingClientRect().height > 0; return { files: vis(document.getElementById("results")), heading: vis(document.querySelector("#more > summary")), jobs: vis(document.getElementById("job")), steps: vis(document.getElementById("nodes")), log: vis(document.querySelector(".logwrap")) }; })()`);
    expect("5e. the files show on their own; the job list, the step table and the log are not in the panel", shown.files && !shown.heading && !shown.jobs && !shown.steps && !shown.log, JSON.stringify(shown));
  }
  // the rest of this test drives the troubleshooting view, which is opened from the swarm menu
  await click("#chip-setup");
  await clickItem("Troubleshooting view");
  expect("5e. 'Troubleshooting view' in the swarm menu brings the job list, steps and log back", await until(`document.getElementById("job").getBoundingClientRect().height > 0 && document.getElementById("nodes").getBoundingClientRect().height > 0 && document.querySelector(".logwrap").getBoundingClientRect().height > 0`, 5));
  await js(`document.getElementById("more").open = true`);
  await js(`(() => { const s = document.getElementById("job"); s.value = "acceptance"; s.dispatchEvent(new Event("change")); })()`);
  await sleep(1800);

  // 6. Run job (acceptance), watch live workers, wait for the end
  await js(`(() => { const s = document.getElementById("job"); s.value = "acceptance"; s.dispatchEvent(new Event("change")); })()`);
  await sleep(1800);
  await click("#runjob");
  const live = await until(`document.querySelectorAll(".worker").length`, 60, 300);
  expect("6. Run job shows live worker cards", live >= 1, `${live} worker cards`);
  // 6b. each agent's card reads like a status line: what it is on, a clock and tokens, and what it just did.
  //     Since 2026-12-21 there is no block of thinking text in the card; the word-for-word thinking is still under "click a step" (6c).
  const card = await until(`(() => { for (const c of document.querySelectorAll(".worker:not(.resting)")) { const acts = c.querySelectorAll(".acts li:not(.muted)").length; if (acts >= 1) return { title: c.querySelector(".wtitle").innerText.replace(/\\s+/g, " "), status: c.querySelector(".wstatus").innerText, acts: [...c.querySelectorAll(".acts li")].map(l => l.innerText), blocks: c.querySelectorAll(".gist").length, text: c.innerText }; } return null; })()`, 90, 250);
  expect("6b. an agent card shows its step in words, a clock and token count, and its recent actions",
    !!card && /^Agent \d/.test(card.title) && /\((\d+m )?\d+s · [\d.]+k? tokens · try \d/.test(card.status),
    card ? `${card.title} | ${card.status} | ${card.acts.join(" / ")}` : "no full card appeared");
  expect("6b. the actions are plain words, not raw tool calls", !!card && card.acts.every(a => !/[{}]/.test(a)) && card.acts.some(a => /^(Read|Wrote|Looked|Check|Second|Ran|Searched)/.test(a)), card && card.acts.join(" / "));
  const lamps = await js(`[...document.querySelectorAll("#lights .lrow b")].map(b => b.textContent).join(", ")`);
  expect("6b. while the job runs there is a light for the foreman, every one of the four agents (busy or not) and the reviewer", lamps === "Foreman, Agent 1, Agent 2, Agent 3, Agent 4, Reviewer", lamps);
  const busyTip = await until(`(() => { const r = [...document.querySelectorAll("#lights .lrow.on")].find(r => /^Agent/.test(r.querySelector("b").textContent)); return r ? r.querySelector("span:last-child").title : ""; })()`, 30, 250);
  expect("6b. hovering a busy agent's action says what the action means and which step it is on", /^(Thinking|Writing|Working|The scripted check|A second model|Waiting).* Its step: .+\./.test(busyTip || ""), busyTip);
  expect("6b. the card has no block of thinking text", !!card && card.blocks === 0 && !/Thinking: /.test(card.text), card && card.text.slice(0, 200));
  const fitsCard = await js(`(() => { const d = document.querySelector(".drawerbody").getBoundingClientRect(); const over = [...document.querySelectorAll(".worker, .worker .acts li, .worker .wtitle, #orch")].filter(l => l.getBoundingClientRect().right > d.right + 1).map(l => l.className + " " + Math.round(l.getBoundingClientRect().right)); return { edge: Math.round(d.right), over }; })()`);
  expect("6b. no agent card, title or action line runs past the edge of the panel", fitsCard.over.length === 0, JSON.stringify(fitsCard));
  const orch = await js(`(() => { const o = document.getElementById("orch"); return o.style.display === "block" ? o.innerText.replace(/\\s+/g, " ") : ""; })()`);
  expect("6b. the Orchestrator box shows the job, its clock, and the step counts", /^Orchestrator .*Running… \((\d+m )?\d+s · .* local tokens.*\d+ of 13 steps passed their check/.test(orch), orch.slice(0, 260));
  await shot("4-running.png");
  const workers = await js(`[...document.querySelectorAll(".worker .head")].map(h => h.innerText.replace(/\\n+/g, " "))`);
  console.log("       workers mid-run: " + workers.join(" || "));
  const finished = await until(`/is not running: 13 of 13 steps passed/.test(document.getElementById("jobhead").innerText)`, 420, 1000);
  expect("6. the job ends with 13 of 13 steps passed their check", !!finished, await text("jobhead"));
  await shot("5-done.png");

  // 6c. click a finished step to read how it was thought through
  await click('#nodes tr[data-node="extract-c03"] td');
  const trace = await until(`(() => { const b = document.getElementById("trace"); const t = b.querySelector("pre.think"); return b.style.display === "block" && t ? { thinks: b.querySelectorAll("pre.think").length, tools: b.querySelectorAll("pre.tool").length, pass: !!b.querySelector("pre.pass"), color: getComputedStyle(t).color, head: b.innerText.slice(0, 60), sample: t.innerText.slice(0, 200) } : null; })()`, 15);
  expect("6c. clicking a step shows its saved thinking (orange), its tool calls and the check result",
    !!trace && trace.thinks >= 1 && trace.tools >= 1 && trace.pass && trace.color === "rgb(240, 147, 95)",
    trace ? `${trace.head.replace(/\s+/g, " ")} | ${trace.thinks} thinking blocks, ${trace.tools} tool calls | "${trace.sample.replace(/\s+/g, " ")}"` : "the step's detail did not open");
  await shot("5b-step-thinking.png");
  await click("#closetrace");
  expect("6c. Close hides it again", (await js(`document.getElementById("trace").style.display`)) === "none");

  // 7. Report
  await click("#showreport");
  await sleep(800);
  const report = await text("report");
  expect("7. Report shows the job's report with 13 done", /\| 13 \| 13 \|/.test(report), report.slice(0, 200));

  // 7b. Results: what the job actually produced
  if ((await js(`document.getElementById("results").style.display`)) !== "block") await click("#showresults");
  const res = await until(`(() => { const b = document.getElementById("results"); return b.style.display === "block" && b.querySelectorAll("pre").length ? { n: b.querySelectorAll("pre").length, head: b.innerText.slice(0, 90) } : null; })()`, 15);
  expect("7b. Results shows what the job produced (its end products, readable in the window)", !!res && res.n >= 3 && /produced/.test(res.head), res ? `${res.n} results | ${res.head.replace(/\s+/g, " ")}` : "nothing shown");
  await shot("5c-results.png");
  const jobTurn = await until(`(() => { const t = [...document.querySelectorAll("#thread .turn")].filter(e => e.id !== "turn-note"); const l = t[t.length - 1], m = l && l.children[1].querySelector(".md"); return m && /acceptance/.test(l.innerText) ? m.innerText : ""; })()`, 60, 1000);
  expect("7c. a ready-made job run from the Jobs row also gets its turn and written response in the conversation",
    /13 of 13 steps passed their check/.test(jobTurn || ""), (jobTurn || "no response").replace(/\s+/g, " ").slice(0, 200));
  expect("7d. while the swarm runs there is one line with Swarm setup and Stop",
    await js(`getComputedStyle(document.getElementById("upbar")).display !== "none" && !!document.getElementById("stop2") && !!document.getElementById("togglesetup")`));

  // 8. Stop swarm
  await click("#stop2");
  const off = await until(`document.getElementById("pill").textContent === "Swarm is off"`, 90);
  expect("8. Stop swarm turns it off", !!off, await text("pill"));
  await shot("6-stopped.png");
} catch (error) {
  if (error !== "quick") { console.log("ERROR: " + (error.stack || error)); failures.push("script error"); }
} finally {
  try { ws?.close(); } catch {}
  edge.kill();
  await sleep(800);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
console.log(`\nRESULT: ${failures.length ? `FAIL (${failures.length})` : "PASS"}${quick ? " (quick part only)" : ""}   screenshots: ${SHOTS}`);
process.exit(failures.length ? 1 : 0);
