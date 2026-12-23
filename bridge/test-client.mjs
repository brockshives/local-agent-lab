// Drives server.mjs over stdio the way an MCP client would, and checks the answers.
//   node test-client.mjs [model]        default model: swarm-inkling
import { spawn } from 'node:child_process';
import path from 'node:path';
import readline from 'node:readline';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const model = process.argv[2] || 'swarm-inkling';
const here = path.dirname(fileURLToPath(import.meta.url));
const child = spawn(process.execPath, [path.join(here, 'server.mjs')], { stdio: ['pipe', 'pipe', 'inherit'] });
const pending = new Map();
let nextId = 1;
readline.createInterface({ input: child.stdout }).on('line', (l) => { const m = JSON.parse(l); pending.get(m.id)?.(m); pending.delete(m.id); });
const rpc = (method, params) => new Promise((res) => { const id = nextId++; pending.set(id, res); child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n'); });
const call = async (name, args) => { const r = await rpc('tools/call', { name, arguments: args }); return { text: r.result.content[0].text, isError: !!r.result.isError }; };
const code = (text) => { const m = text.match(/```(?:js|javascript)?\n([\s\S]*?)```/); return (m ? m[1] : text.split('\n[bridge:')[0]).trim(); };
let failed = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`); if (!ok) failed++; };

const init = await rpc('initialize', { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'test', version: '0' } });
check('initialize', init.result?.serverInfo?.name === 'local-models');
const tools = await rpc('tools/list', {});
check('tools/list has three tools', tools.result.tools.map((t) => t.name).join() === 'list_local_models,delegate,delegate_batch');
const models = await call('list_local_models', {});
check('list_local_models includes the swarm entries', /swarm-inkling/.test(models.text) && /swarm-qwen4/.test(models.text));
const bad = await call('delegate', { task: 'hi', model: 'no-such-model' });
check('unknown model is refused', bad.isError && /unknown model/.test(bad.text));
const badBatch = await call('delegate_batch', { tasks: [{ task: 'hi' }], model: 'qwen4' });
check('batch on a non-swarm model is refused', badBatch.isError && /swarm model/.test(badBatch.text));

// one small function, verified by running it
let t0 = Date.now();
const one = await call('delegate', { model, max_tokens: 3000, task:
  'Write a JavaScript function `chunk(arr, size)` that splits an array into consecutive pieces of length `size` ' +
  '(the last piece may be shorter). Throw RangeError if size is not a positive integer. ' +
  'Return only the function in one ```js code block, no explanation.' });
let ok = false, detail = '';
try {
  const ctx = {}; vm.createContext(ctx); vm.runInContext(code(one.text) + '\nthis.chunk = chunk;', ctx);
  const a = JSON.stringify(ctx.chunk([1, 2, 3, 4, 5], 2)) === '[[1,2],[3,4],[5]]';
  const b = JSON.stringify(ctx.chunk([], 3)) === '[]';
  let c = false; try { ctx.chunk([1], 0); } catch (e) { c = e.name === 'RangeError'; /* thrown in another realm, so compare by name */ }
  ok = a && b && c; detail = `split=${a} empty=${b} throws=${c}`;
} catch (e) { detail = 'did not run: ' + e.message; }
check('delegate returns a correct chunk()', ok, `${detail}  ${((Date.now() - t0) / 1000).toFixed(1)}s  ${one.text.match(/\[bridge:[^\]]*\]/)?.[0] || ''}`);

// four independent tasks at once
const specs = [
  ['clamp', 'clamp(n, lo, hi) returns n limited to the range lo..hi.', (f) => f(5, 0, 3) === 3 && f(-1, 0, 3) === 0 && f(2, 0, 3) === 2],
  ['isPalindrome', 'isPalindrome(s) returns true when s reads the same both ways, ignoring case and anything that is not a letter or digit.', (f) => f('A man, a plan, a canal: Panama') === true && f('ab') === false],
  ['sumBy', 'sumBy(items, key) returns the sum of item[key] over an array of objects (0 for an empty array).', (f) => f([{ a: 2 }, { a: 5 }], 'a') === 7 && f([], 'a') === 0],
  ['toKebab', 'toKebab(s) converts camelCase or space separated words to kebab-case, all lower case.', (f) => f('helloWorld') === 'hello-world' && f('Hello big World') === 'hello-big-world'],
];
t0 = Date.now();
const batch = await call('delegate_batch', { model, tasks: specs.map(([name, desc]) => ({ name, max_tokens: 3000,
  task: `Write a JavaScript function: ${desc} Return only the function in one \`\`\`js code block, no explanation.` })) });
const wall = ((Date.now() - t0) / 1000).toFixed(1);
const sections = batch.text.split(/^##### \d+\. /m).slice(1);
check('batch returned four sections', sections.length === 4, batch.isError ? batch.text.slice(0, 200) : '');
specs.forEach(([name, , test], i) => {
  let good = false, why = '';
  try { const ctx = {}; vm.createContext(ctx); vm.runInContext(code(sections[i] || '') + `\nthis.f = ${name};`, ctx); good = test(ctx.f); }
  catch (e) { why = e.message; }
  check(`batch task ${name} is correct`, good, why);
});
console.log(`batch wall time ${wall}s   ${batch.text.match(/\[bridge batch:[^\]]*\]/)?.[0] || ''}`);
console.log(failed ? `${failed} check(s) FAILED` : 'ALL CHECKS PASSED');
child.kill();
process.exit(failed ? 1 : 0);
