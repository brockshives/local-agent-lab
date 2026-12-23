// Run several local OpenCode workers at once against one swarm model.
//   node dispatch.mjs <model> <jobs.json> [logDir]
// <model> is a swarm model id (swarm-inkling, swarm-qwen4). Prefix it with tap/ (tap/swarm-qwen4) to send the
// workers through the live viewer (start `node tap.mjs` first, then open http://127.0.0.1:9393/).
// jobs.json: [{ "name": "header", "dir": "D:\\repo-worktrees\\header", "prompt": "Read TICKET.md and complete it." }, ...]
// Each worker runs the OpenCode agent "worker" (file read/edit only, no shell, no web, nothing outside its folder).
// Up to 4 jobs run at the same time (the swarm models have 4 slots); extra jobs queue.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawn, spawnSync } from 'node:child_process';

const [model, jobsFile, logDirArg] = process.argv.slice(2);
if (!model || !jobsFile) {
  console.log('usage: node dispatch.mjs <swarm-inkling|swarm-qwen4> <jobs.json> [logDir]');
  process.exit(1);
}
const jobs = JSON.parse(fs.readFileSync(jobsFile, 'utf8'));
const logDir = logDirArg || path.join(path.dirname(path.resolve(jobsFile)), 'swarm-logs');
fs.mkdirSync(logDir, { recursive: true });

const SLOTS = 4;
const PORT = 4199;
const URL = `http://127.0.0.1:${PORT}`;
const TIMEOUT_MS = 30 * 60 * 1000;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const password = crypto.randomBytes(18).toString('hex');
const env = { ...process.env, OPENCODE_SERVER_PASSWORD: password, OPENCODE_DISABLE_CLAUDE_CODE: '1', OPENCODE_DISABLE_AUTOUPDATE: '1' };
const server = spawn('cmd.exe', ['/d', '/c', 'opencode', 'serve', '--port', String(PORT), '--hostname', '127.0.0.1'], { env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
server.stdout.resume();
server.stderr.resume();
const auth = 'Basic ' + Buffer.from(`opencode:${password}`).toString('base64');
let up = false;
for (let i = 0; i < 120 && !up; i++) {
  try { up = (await fetch(`${URL}/`, { headers: { authorization: auth } })).status < 500; } catch { /* not yet */ }
  if (!up) await sleep(500);
}
if (!up) { console.error('OpenCode server did not start'); process.exit(1); }

function runJob(job) {
  return new Promise((resolve) => {
    const t0 = Date.now();
    const logFile = path.join(logDir, `${job.name}.log`);
    const log = fs.createWriteStream(logFile);
    const child = spawn('cmd.exe', ['/d', '/c', 'opencode', 'run', '--attach', URL, '--agent', 'worker', '--model', model.includes('/') ? model : `local/${model}`, '--dir', job.dir, '--format', 'json', job.prompt], {
      cwd: job.dir, env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'],
    });
    child.stdout.pipe(log, { end: false });
    child.stderr.pipe(log, { end: false });
    const timer = setTimeout(() => spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F']), TIMEOUT_MS);
    child.on('close', (code) => {
      clearTimeout(timer);
      log.end();
      resolve({ name: job.name, exit: code, secs: Math.round((Date.now() - t0) / 1000), log: logFile });
    });
  });
}

const queue = [...jobs];
const results = [];
async function lane() {
  while (queue.length) {
    const r = await runJob(queue.shift());
    results.push(r);
    console.log(JSON.stringify(r));
  }
}
const t0 = Date.now();
await Promise.all(Array.from({ length: Math.min(SLOTS, jobs.length) }, lane));
spawnSync('taskkill', ['/PID', String(server.pid), '/T', '/F']);
console.log(JSON.stringify({ model, jobs: jobs.length, wall_secs: Math.round((Date.now() - t0) / 1000) }));
