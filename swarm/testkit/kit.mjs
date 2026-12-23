// Swarm test kit: prepares worker folders, runs OpenCode workers in parallel, scores with hidden tests.
//   node kit.mjs verify
//   node kit.mjs run   <model> <label> <t1,t2,...>
//   node kit.mjs fix   <model> <label> <t1,t2,...>     (one retry for failing tickets, with test output as feedback)
//   node kit.mjs score <label> [t1,t2,...]
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const KIT = path.dirname(fileURLToPath(import.meta.url));
const RUNS = path.join(KIT, '..', 'runs');
const ALL = ['t1', 't2', 't3', 't4', 't5', 't6', 't7', 't8'];
const EXTRA = { t4: [['reference/t1/src/quote.js', 'src/quote.js'], ['reference/t2/src/validate.js', 'src/validate.js']] };
const WORKER_TIMEOUT_MS = 20 * 60 * 1000;

const PROMPT = 'Read TICKET.md in this folder and complete it exactly. Work only inside this folder. ' +
  'When you are finished, reply with a short summary of the files you created or changed.';
const FIX_PROMPT = 'Your earlier work on TICKET.md was checked by the reviewer and some acceptance checks failed. ' +
  'Read TICKET.md and FEEDBACK.md in this folder, find the causes in your files, and fix them. ' +
  'Work only inside this folder. When you are finished, reply with a short summary of what you changed.';

function copyDir(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const e of fs.readdirSync(src, { withFileTypes: true })) {
    const s = path.join(src, e.name);
    const d = path.join(dst, e.name);
    if (e.isDirectory()) copyDir(s, d);
    else fs.copyFileSync(s, d);
  }
}

function prepare(ticket, dir) {
  fs.rmSync(dir, { recursive: true, force: true });
  copyDir(path.join(KIT, 'tickets', ticket), dir);
  for (const [from, to] of EXTRA[ticket] || []) {
    fs.mkdirSync(path.dirname(path.join(dir, to)), { recursive: true });
    fs.copyFileSync(path.join(KIT, from), path.join(dir, to));
  }
  fs.writeFileSync(path.join(dir, 'package.json'), JSON.stringify({ name: `swarm-${ticket}`, private: true, type: 'module' }, null, 2) + '\n');
}

function gitSnapshot(dir, message) {
  const run = (...a) => spawnSync('git', a, { cwd: dir, encoding: 'utf8' });
  if (!fs.existsSync(path.join(dir, '.git'))) run('init', '-q');
  run('add', '-A');
  run('-c', 'user.name=swarm', '-c', 'user.email=swarm@localhost', 'commit', '-q', '--allow-empty', '-m', message);
}

function score(ticket, dir) {
  const r = spawnSync(process.execPath, ['--test', '--test-reporter=tap', path.join(KIT, 'eval', `${ticket}.test.mjs`)], {
    env: { ...process.env, TARGET: dir },
    encoding: 'utf8',
    timeout: 120000,
  });
  const out = (r.stdout || '') + (r.stderr || '');
  const num = (k) => Number(new RegExp(`^# ${k} (\\d+)`, 'm').exec(out)?.[1] ?? 0);
  const pass = num('pass');
  const fail = num('fail');
  const failures = [];
  const lines = out.split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const m = /^not ok \d+ - (.*)$/.exec(lines[i]);
    if (!m) continue;
    const detail = [];
    for (let j = i + 1; j < lines.length && j < i + 40; j++) {
      if (/^(not ok|ok) \d+/.test(lines[j])) break;
      if (/^\s+(error|expected|actual|code|name):/.test(lines[j]) || /^\s+(error: )?\|-?$/.test(lines[j]) || /^\s{6,}\S/.test(lines[j])) {
        detail.push(lines[j].trim());
      }
    }
    failures.push({ test: m[1], detail: detail.filter((d) => !/^at |node:internal|\.test\.mjs/.test(d)).slice(0, 10) });
  }
  return { ticket, pass, fail, ok: fail === 0 && pass > 0 && r.status === 0, failures };
}

function writeFeedback(dir, result) {
  const lines = ['# Reviewer feedback', '', `${result.fail} acceptance check(s) failed, ${result.pass} passed. Failing checks:`, ''];
  for (const f of result.failures) {
    lines.push(`## ${f.test}`);
    for (const d of f.detail) lines.push(`    ${d}`);
    lines.push('');
  }
  lines.push('Re-read TICKET.md, find why each check fails, and fix your files. Do not edit TICKET.md or FEEDBACK.md.');
  fs.writeFileSync(path.join(dir, 'FEEDBACK.md'), lines.join('\n'));
}

// One OpenCode server for all workers: separate `opencode run` processes fight over its SQLite database.
const SERVER_PORT = 4199;
const SERVER_URL = `http://127.0.0.1:${SERVER_PORT}`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function startServer() {
  const password = crypto.randomBytes(18).toString('hex');
  const env = { ...process.env, OPENCODE_SERVER_PASSWORD: password, OPENCODE_DISABLE_CLAUDE_CODE: '1', OPENCODE_DISABLE_AUTOUPDATE: '1' };
  const child = spawn('cmd.exe', ['/d', '/c', 'opencode', 'serve', '--port', String(SERVER_PORT), '--hostname', '127.0.0.1'], { env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  child.stdout.resume();
  child.stderr.resume();
  const auth = 'Basic ' + Buffer.from(`opencode:${password}`).toString('base64');
  for (let i = 0; i < 120; i++) {
    try {
      const r = await fetch(`${SERVER_URL}/`, { headers: { authorization: auth } });
      if (r.status < 500) return { child, env };
    } catch { /* not up yet */ }
    await sleep(500);
  }
  throw new Error('OpenCode server did not start');
}

function stopServer(server) {
  spawnSync('taskkill', ['/PID', String(server.child.pid), '/T', '/F']);
}

function runWorker(server, model, dir, prompt, logFile) {
  return new Promise((resolve) => {
    const t0 = Date.now();
    const log = fs.createWriteStream(logFile);
    const child = spawn('cmd.exe', ['/d', '/c', 'opencode', 'run', '--attach', SERVER_URL, '--agent', 'worker', '--model', `local/${model}`, '--dir', dir, '--format', 'json', prompt], {
      cwd: dir,
      env: server.env,
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'pipe'], // an open stdin pipe makes `opencode run` wait forever
    });
    child.stdout.pipe(log, { end: false });
    child.stderr.pipe(log, { end: false });
    const timer = setTimeout(() => {
      spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F']);
    }, WORKER_TIMEOUT_MS);
    child.on('close', (code) => {
      clearTimeout(timer);
      log.end();
      resolve({ code, secs: Math.round((Date.now() - t0) / 1000) });
    });
  });
}

function usageFromLog(logFile) {
  // Sum token usage from OpenCode JSON events (step-finish parts carry tokens).
  let input = 0, output = 0, steps = 0, tools = 0;
  if (!fs.existsSync(logFile)) return { input, output, steps, tools };
  for (const line of fs.readFileSync(logFile, 'utf8').split(/\r?\n/)) {
    if (!line.startsWith('{')) continue;
    try {
      const ev = JSON.parse(line);
      const tok = ev.part?.tokens;
      if (ev.type === 'step_finish' || ev.part?.type === 'step-finish') {
        steps += 1;
        if (tok) { input += tok.input || 0; output += (tok.output || 0) + (tok.reasoning || 0); }
      }
      if (ev.type === 'tool_use' || ev.part?.type === 'tool') tools += 1;
    } catch { /* not JSON */ }
  }
  return { input, output, steps, tools };
}

function table(rows) {
  for (const r of rows) console.log(JSON.stringify(r));
}

const [cmd, a1, a2, a3] = process.argv.slice(2);

if (cmd === 'verify') {
  const rows = [];
  for (const t of ALL) {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), `swarm-${t}-`));
    prepare(t, tmp);
    const before = score(t, tmp);
    copyDir(path.join(KIT, 'reference', t), tmp);
    const after = score(t, tmp);
    rows.push({ ticket: t, template: `${before.pass} pass / ${before.fail} fail`, reference: `${after.pass} pass / ${after.fail} fail`, reference_ok: after.ok, template_fails: !before.ok });
    if (!after.ok) console.log(JSON.stringify(after.failures, null, 1));
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  table(rows);
} else if (cmd === 'run' || cmd === 'fix') {
  const model = a1, label = a2;
  let tickets = (a3 || ALL.join(',')).split(',');
  const base = path.join(RUNS, label);
  fs.mkdirSync(base, { recursive: true });
  const round = cmd === 'run' ? 'r1' : 'r2';
  if (cmd === 'run') {
    for (const t of tickets) { prepare(t, path.join(base, t)); gitSnapshot(path.join(base, t), 'template'); }
  } else {
    const failing = [];
    for (const t of tickets) {
      const dir = path.join(base, t);
      const res = score(t, dir);
      if (!res.ok) { writeFeedback(dir, res); failing.push(t); }
    }
    tickets = failing;
    console.log(JSON.stringify({ fix_round_for: tickets }));
  }
  const server = await startServer();
  const t0 = Date.now();
  const results = await Promise.all(tickets.map(async (t) => {
    const dir = path.join(base, t);
    const logFile = path.join(base, `${t}.${round}.log`);
    const w = await runWorker(server, model, dir, cmd === 'run' ? PROMPT : FIX_PROMPT, logFile);
    gitSnapshot(dir, `worker ${round}`);
    const s = score(t, dir);
    return { ticket: t, round, exit: w.code, secs: w.secs, ...usageFromLog(logFile), pass: s.pass, fail: s.fail, ok: s.ok, failing: s.failures.map((f) => f.test) };
  }));
  const wall = Math.round((Date.now() - t0) / 1000);
  stopServer(server);
  table(results);
  console.log(JSON.stringify({ model, label, round, tickets: tickets.length, wall_secs: wall, passed: results.filter((r) => r.ok).length }));
  fs.writeFileSync(path.join(base, `results.${round}.${Date.now()}.json`), JSON.stringify({ model, label, round, wall, results }, null, 2));
} else if (cmd === 'score') {
  const label = a1;
  const tickets = (a2 || ALL.join(',')).split(',');
  table(tickets.map((t) => {
    const s = score(t, path.join(RUNS, label, t));
    return { ticket: t, pass: s.pass, fail: s.fail, ok: s.ok, failing: s.failures.map((f) => f.test) };
  }));
} else {
  console.log('usage: node kit.mjs verify | run <model> <label> [tickets] | fix <model> <label> [tickets] | score <label> [tickets]');
}
