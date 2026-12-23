#!/usr/bin/env node
// "Use the computer" tool for an OpenCode chat: a small MCP server (stdio, no dependencies).
// The chat model calls use_computer({task}); this starts a NOCA task in the sandbox with the same runner and
// the same switches as the main launcher (menu\state.json in the noca folder), waits for it, and returns the answer.
// It does not bring the stack up or choose models: the launcher does that before it opens the chat.
// Inside a chat the task's individual actions are not shown one by one; OpenCode asks once before the tool runs
// (when Approvals is "ask"), and every action is still logged in noca\runs\<task>\approvals.jsonl.
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');   // the lab's noca folder
const WSL = '/mnt/' + ROOT[0].toLowerCase() + ROOT.slice(2).replace(/\\/g, '/');   // the same folder as WSL sees it
const STATE = path.join(ROOT, 'menu', 'state.json');
const LIMIT_S = 1800;

function state() {
  try { return JSON.parse(fs.readFileSync(STATE, 'utf8').replace(/^\uFEFF/, '')); } catch { return {}; }
}

function runTask(task) {
  return new Promise((resolve) => {
    const s = state();
    const d = new Date(); const two = (n) => String(n).padStart(2, '0');
    const stamp = two(d.getMonth() + 1) + two(d.getDate()) + two(d.getHours()) + two(d.getMinutes()) + two(d.getSeconds());
    const id = `chat-${(s.model || 'model')}-${stamp.slice(0, 4)}-${stamp.slice(4)}`;
    const qdir = path.join(ROOT, 'runs', '_queries');
    fs.mkdirSync(qdir, { recursive: true });
    const note = s.files && s.files !== 'off'
      ? `\n\nFiles the user shared with you are on the target in the folder /home/agent/shared (${s.access === 'rw' ? 'you may change them' : 'read-only: you cannot change them'}).`
      : '';
    fs.writeFileSync(path.join(qdir, `${id}.txt`), task.trim() + note, 'utf8');
    const deny = [];
    if (s.browser === false) deny.push('browser_use');
    if (s.terminal === false) deny.push('terminal_use');
    if (s.desktop === false) deny.push('computer_use');
    const args = ['-d', 'noca-operator', '--', 'env', `DENY_PROFILES=${deny.join(',')}`, 'NOCA_NATIVE_PREAPPROVE=1',
      'bash', `${WSL}/setup/task-run.sh`, id, `${WSL}/runs/_queries/${id}.txt`, 'auto',
      `chat:${s.model || '?'}`, String(LIMIT_S)];
    const t0 = Date.now();
    const child = spawn('wsl.exe', args, { windowsHide: true, env: { ...process.env, WSL_UTF8: '1' } });
    let out = '';
    child.stdout.on('data', (d) => { out += d.toString('utf8'); });
    child.stderr.on('data', (d) => { out += d.toString('utf8'); });
    child.on('error', (e) => resolve({ ok: false, text: `Could not start the computer task: ${e.message}` }));
    child.on('close', () => {
      const dir = path.join(ROOT, 'runs', id);
      let status = {}, summary = {};
      try { status = JSON.parse(fs.readFileSync(path.join(dir, 'status.json'), 'utf8')); } catch { /* no status */ }
      try { summary = JSON.parse(fs.readFileSync(path.join(dir, 'summary.json'), 'utf8')); } catch { /* no summary */ }
      const final = status.final;
      const answer = final ? (final.conclusion || JSON.stringify(final)) : null;
      const secs = Math.round((Date.now() - t0) / 1000);
      const head = `Computer task ${id}: ${summary.state || status.state || 'unknown'} after ${secs}s, ` +
        `${summary.model_requests ?? '?'} model calls, ${summary.approved ?? 0} actions run, ${summary.denied ?? 0} refused.`;
      if (answer) return resolve({ ok: true, text: `${head}\n\nResult:\n${answer}\n\nFull record: ${dir}` });
      resolve({ ok: false, text: `${head}\nNo final answer was recorded. Last output:\n${out.slice(-1500)}\nFull record: ${dir}` });
    });
  });
}

const TOOLS = [{
  name: 'use_computer',
  description: 'Give a task to a computer-use agent that controls a separate sandbox desktop with a web browser, a ' +
    'terminal and mouse/keyboard. It works on its own for up to 30 minutes and returns what it found or did. Use it ' +
    'only when the user asks you to do something on the computer or the web. Write the task as complete, plain ' +
    'instructions: the agent sees nothing of this conversation.',
  inputSchema: {
    type: 'object',
    properties: { task: { type: 'string', description: 'What to do, in full, including what to report back.' } },
    required: ['task'],
  },
}];

let busy = false;   // one computer task at a time
function send(msg) { process.stdout.write(JSON.stringify(msg) + '\n'); }

const rl = readline.createInterface({ input: process.stdin });
rl.on('line', async (line) => {
  let req; try { req = JSON.parse(line); } catch { return; }
  const { id, method, params } = req;
  if (method === 'initialize') {
    return send({ jsonrpc: '2.0', id, result: { protocolVersion: params?.protocolVersion || '2024-11-05',
      capabilities: { tools: {} }, serverInfo: { name: 'noca-computer', version: '1.0.0' } } });
  }
  if (method === 'notifications/initialized' || id === undefined) return;
  if (method === 'ping') return send({ jsonrpc: '2.0', id, result: {} });
  if (method === 'tools/list') return send({ jsonrpc: '2.0', id, result: { tools: TOOLS } });
  if (method === 'tools/call') {
    if (params?.name !== 'use_computer') {
      return send({ jsonrpc: '2.0', id, error: { code: -32602, message: `unknown tool ${params?.name}` } });
    }
    const task = String(params?.arguments?.task || '').trim();
    if (!task) return send({ jsonrpc: '2.0', id, result: { isError: true, content: [{ type: 'text', text: 'No task was given.' }] } });
    if (busy) {
      return send({ jsonrpc: '2.0', id, result: { isError: true, content: [{ type: 'text', text:
        'A computer task is already running. Do not start another: wait for its result, or tell the user it is still working.' }] } });
    }
    busy = true;
    let r;
    try { r = await runTask(task); } finally { busy = false; }
    return send({ jsonrpc: '2.0', id, result: { isError: !r.ok, content: [{ type: 'text', text: r.text }] } });
  }
  send({ jsonrpc: '2.0', id, error: { code: -32601, message: `method not found: ${method}` } });
});
