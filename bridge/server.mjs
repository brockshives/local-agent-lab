#!/usr/bin/env node
// Local-model bridge: a small MCP server (stdio, no dependencies) that lets Claude Code hand tasks to the models
// served by llama-swap on this PC and get text or diffs back. The worker gets no tools: it cannot run commands or
// write files. Claude reviews and applies whatever comes back.
//
// Tools: list_local_models, delegate, delegate_batch.
// Talks only to 127.0.0.1. If the live viewer (swarm\tap.mjs, port 9393) is running, requests go through it
// so the work shows up on http://127.0.0.1:9393/; otherwise they go straight to llama-swap on 9292.
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import readline from 'node:readline';

const SWAP = { host: '127.0.0.1', port: 9292 };
const TAP = { host: '127.0.0.1', port: 9393 };
const DEFAULT_MODEL = process.env.BRIDGE_DEFAULT_MODEL || 'swarm-inkling';
const SWARM_SLOTS = 4;
const MAX_FILE_BYTES = 200 * 1024;
const MAX_CONTEXT_CHARS = 90_000;          // the swarm entries give each worker about 40K tokens of context
const TIMEOUT_MS = 15 * 60 * 1000;
const DEFAULT_SYSTEM = 'You are a coding worker for a senior engineer. Do exactly the task given. Return only the ' +
  'requested output (code, a unified diff, or the answer), with no preamble and no closing remarks. If the task ' +
  'cannot be done from the material provided, say what is missing in one sentence instead of guessing.';

function request(target, method, urlPath, body, headers = {}) {
  return new Promise((resolve, reject) => {
    const data = body ? Buffer.from(JSON.stringify(body)) : null;
    const req = http.request({ ...target, path: urlPath, method, timeout: TIMEOUT_MS,
      headers: { ...(data ? { 'content-type': 'application/json', 'content-length': data.length } : {}), ...headers } }, (res) => {
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => resolve({ status: res.statusCode, text: Buffer.concat(chunks).toString('utf8') }));
    });
    req.on('timeout', () => req.destroy(new Error('timed out')));
    req.on('error', reject);
    if (data) req.write(data);
    req.end();
  });
}

// Streamed chat call (so the live viewer can show it); returns the assembled message and usage.
function chatStream(target, body, headers) {
  return new Promise((resolve, reject) => {
    const data = Buffer.from(JSON.stringify({ ...body, stream: true, stream_options: { include_usage: true } }));
    const req = http.request({ ...target, path: '/v1/chat/completions', method: 'POST', timeout: TIMEOUT_MS,
      headers: { 'content-type': 'application/json', 'content-length': data.length, ...headers } }, (res) => {
      let buf = '', raw = '', content = '', thinking = 0, finish = null, usage = null;
      res.on('data', (chunk) => {
        const text = chunk.toString('utf8');
        if (res.statusCode !== 200) { raw += text; return; }
        buf += text;
        let i;
        while ((i = buf.indexOf('\n')) >= 0) {
          const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
          if (!line.startsWith('data:')) continue;
          const d = line.slice(5).trim();
          if (d === '[DONE]') continue;
          let j; try { j = JSON.parse(d); } catch { continue; }
          const delta = j.choices?.[0]?.delta;
          if (delta?.content) content += delta.content;
          if (delta?.reasoning_content) thinking += delta.reasoning_content.length;
          if (j.choices?.[0]?.finish_reason) finish = j.choices[0].finish_reason;
          if (j.usage) usage = j.usage;
        }
      });
      res.on('end', () => {
        if (res.statusCode !== 200) return reject(new Error(`model server answered ${res.statusCode}: ${raw.slice(0, 300)}`));
        resolve({ content, thinking, finish, usage });
      });
    });
    req.on('timeout', () => req.destroy(new Error('timed out')));
    req.on('error', reject);
    req.end(data);
  });
}

async function upstream() {
  try { if ((await request(TAP, 'GET', '/v1/models')).status === 200) return TAP; } catch { /* viewer not running */ }
  return SWAP;
}

async function listModels() {
  const r = await request(SWAP, 'GET', '/v1/models');
  if (r.status !== 200) throw new Error(`llama-swap answered ${r.status}. Is it running on 127.0.0.1:9292?`);
  const running = await request(SWAP, 'GET', '/running').then((x) => JSON.parse(x.text).running || []).catch(() => []);
  return (JSON.parse(r.text).data || []).map((m) => ({
    id: m.id,
    name: m.name || m.id,
    kind: /^swarm-/.test(m.id) ? 'swarm (4 parallel workers)' : 'single',
    uncensored: /uncensored|heretic|abliterat/i.test(m.id),
    loaded: running.some((x) => x.model === m.id),
  }));
}

function readFiles(files) {
  let out = '';
  for (const f of files || []) {
    const p = path.resolve(String(f));
    const st = fs.statSync(p);
    if (!st.isFile()) throw new Error(`not a file: ${p}`);
    if (st.size > MAX_FILE_BYTES) throw new Error(`file too large for a worker (${st.size} bytes, limit ${MAX_FILE_BYTES}): ${p}`);
    const text = fs.readFileSync(p, 'utf8');
    if (text.includes('\u0000')) throw new Error(`binary file refused: ${p}`);
    out += `\n\n===== FILE: ${p} =====\n${text}\n===== END FILE =====`;
  }
  if (out.length > MAX_CONTEXT_CHARS) throw new Error(`files total ${out.length} characters; limit is ${MAX_CONTEXT_CHARS}. Send fewer or smaller files.`);
  return out;
}

async function runOne(target, model, job, label) {
  const t0 = Date.now();
  const context = readFiles(job.files);
  const body = {
    model,
    messages: [
      { role: 'system', content: job.system || DEFAULT_SYSTEM },
      { role: 'user', content: job.task + (context ? `\n\nReference material:${context}` : '') },
    ],
    max_tokens: Math.min(Math.max(parseInt(job.max_tokens || 6000, 10) || 6000, 64), 20000),
    temperature: typeof job.temperature === 'number' ? job.temperature : 0.2,
  };
  const r = await chatStream(target, body, { 'x-worker-name': label });
  return {
    label,
    finish: r.finish,
    answer: r.content,
    thinking_chars: r.thinking,
    output_tokens: r.usage?.completion_tokens ?? null,
    prompt_tokens: r.usage?.prompt_tokens ?? null,
    seconds: Math.round((Date.now() - t0) / 100) / 10,
  };
}

async function checkModel(model) {
  const models = await listModels();
  const m = models.find((x) => x.id === model);
  if (!m) throw new Error(`unknown model "${model}". Available: ${models.map((x) => x.id).join(', ')}`);
  return m;
}

function render(r) {
  const warn = r.finish === 'length' ? '\n\n[bridge: the worker hit max_tokens before finishing; raise max_tokens or narrow the task]' : '';
  return `${r.answer}${warn}\n\n[bridge: ${r.label} | ${r.seconds}s | ${r.output_tokens} output tokens | finish=${r.finish}]`;
}

const TOOLS = [
  { name: 'list_local_models', description: 'List the models llama-swap serves on this PC (id, plain-language name, whether it is a 4-worker swarm entry, whether it is an uncensored build, whether it is loaded now). Read-only.',
    inputSchema: { type: 'object', properties: {}, additionalProperties: false } },
  { name: 'delegate', description: `Give one self-contained task to a local model and get its answer back as text (code, a diff, an explanation). The worker has no tools: it cannot run commands or edit files, so review and apply the result yourself. Default model: ${DEFAULT_MODEL}. Use a stock model unless the user names an uncensored one. A swap to a model that is not loaded takes 10-60 seconds.`,
    inputSchema: { type: 'object', required: ['task'], additionalProperties: false, properties: {
      task: { type: 'string', description: 'Complete instructions. The worker sees only this and the files listed, so include the contract: inputs, outputs, constraints, output format.' },
      model: { type: 'string', description: `llama-swap model id. Default ${DEFAULT_MODEL}.` },
      files: { type: 'array', items: { type: 'string' }, description: 'Absolute paths of text files to include as reference material (each under 200 KB).' },
      system: { type: 'string', description: 'Optional system prompt replacing the default coding-worker prompt.' },
      max_tokens: { type: 'integer', description: 'Output limit, 64-20000. Default 6000.' },
      temperature: { type: 'number', description: 'Default 0.2.' } } } },
  { name: 'delegate_batch', description: 'Give several independent tasks to a swarm model at once (four run in parallel, the rest queue). Each task is self-contained, as in delegate. Returns every answer with its timing. Only swarm-* models accept a batch.',
    inputSchema: { type: 'object', required: ['tasks'], additionalProperties: false, properties: {
      tasks: { type: 'array', minItems: 1, maxItems: 32, items: { type: 'object', required: ['task'], additionalProperties: false, properties: {
        name: { type: 'string', description: 'Short label for this task.' },
        task: { type: 'string' }, files: { type: 'array', items: { type: 'string' } }, max_tokens: { type: 'integer' } } } },
      model: { type: 'string', description: `A swarm model id. Default ${DEFAULT_MODEL}.` },
      system: { type: 'string' } } } },
];

async function callTool(name, args) {
  if (name === 'list_local_models') return JSON.stringify(await listModels(), null, 1);
  if (name === 'delegate') {
    if (!args.task || typeof args.task !== 'string') throw new Error('task is required');
    const model = args.model || DEFAULT_MODEL;
    await checkModel(model);
    return render(await runOne(await upstream(), model, args, `bridge-${model}`));
  }
  if (name === 'delegate_batch') {
    const model = args.model || DEFAULT_MODEL;
    const m = await checkModel(model);
    if (!/^swarm-/.test(m.id)) throw new Error(`delegate_batch needs a swarm model (four parallel workers); "${model}" serves one request at a time. Use delegate, or pick swarm-inkling or swarm-qwen4.`);
    const target = await upstream();
    const jobs = args.tasks.map((t, i) => ({ ...t, system: args.system, label: `bridge-${t.name || 'task' + (i + 1)}` }));
    const results = new Array(jobs.length);
    let next = 0;
    const t0 = Date.now();
    await Promise.all(Array.from({ length: Math.min(SWARM_SLOTS, jobs.length) }, async () => {
      while (next < jobs.length) {
        const i = next++;
        try { results[i] = await runOne(target, model, jobs[i], jobs[i].label); }
        catch (e) { results[i] = { label: jobs[i].label, error: String(e.message || e) }; }
      }
    }));
    const wall = Math.round((Date.now() - t0) / 100) / 10;
    const tokens = results.reduce((a, r) => a + (r.output_tokens || 0), 0);
    return results.map((r, i) => `##### ${i + 1}. ${r.label}\n` + (r.error ? `ERROR: ${r.error}` : render(r))).join('\n\n') +
      `\n\n[bridge batch: ${results.length} tasks | ${results.filter((r) => r.error).length} errors | ${wall}s wall | ${tokens} output tokens | model ${model}]`;
  }
  throw new Error(`unknown tool ${name}`);
}

function send(msg) { process.stdout.write(JSON.stringify(msg) + '\n'); }

const rl = readline.createInterface({ input: process.stdin });
rl.on('line', async (line) => {
  if (!line.trim()) return;
  let msg; try { msg = JSON.parse(line); } catch { return; }
  const { id, method, params } = msg;
  if (id === undefined) return;                         // notifications need no reply
  try {
    if (method === 'initialize') {
      send({ jsonrpc: '2.0', id, result: { protocolVersion: params?.protocolVersion || '2024-11-05', capabilities: { tools: {} },
        serverInfo: { name: 'local-models', version: '1.0.0' },
        instructions: 'Local open-weight models on this PC (RTX 5090). Use only when handing work off actually helps or the user asks. Workers return text only; verify everything they return.' } });
    } else if (method === 'ping') {
      send({ jsonrpc: '2.0', id, result: {} });
    } else if (method === 'tools/list') {
      send({ jsonrpc: '2.0', id, result: { tools: TOOLS } });
    } else if (method === 'tools/call') {
      try {
        const text = await callTool(params?.name, params?.arguments || {});
        send({ jsonrpc: '2.0', id, result: { content: [{ type: 'text', text }] } });
      } catch (e) {
        send({ jsonrpc: '2.0', id, result: { content: [{ type: 'text', text: `Error: ${e.message || e}` }], isError: true } });
      }
    } else {
      send({ jsonrpc: '2.0', id, error: { code: -32601, message: `method not found: ${method}` } });
    }
  } catch (e) {
    send({ jsonrpc: '2.0', id, error: { code: -32603, message: String(e.message || e) } });
  }
});
