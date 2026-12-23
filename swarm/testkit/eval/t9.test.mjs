// T9 is a design brief: these checks only cover the hard rules. The page itself is judged by eye.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const html = fs.readFileSync(path.join(process.env.TARGET, 'index.html'), 'utf8');

test('single file, no external resources', () => {
  assert.doesNotMatch(html, /https?:\/\//i);
  assert.doesNotMatch(html, /<link\b[^>]*rel\s*=\s*["']?stylesheet/i);
  assert.doesNotMatch(html, /<script\b[^>]*\bsrc\s*=/i);
  assert.doesNotMatch(html, /<img\b[^>]*\bsrc\s*=\s*["'](?!data:)/i);
});

test('document basics', () => {
  assert.match(html.trimStart(), /^<!doctype html>/i);
  assert.match(html, /<meta[^>]*name\s*=\s*["']?viewport/i);
  assert.equal((html.match(/<h1\b/gi) || []).length, 1);
  assert.match(html, /<\/html>\s*$/i, 'file is complete');
});

test('responsive and reduced motion', () => {
  assert.match(html, /@media[^{]*\b(max|min)-width/i);
  assert.match(html, /prefers-reduced-motion/i);
});

test('has animation and the five model names', () => {
  assert.match(html, /@keyframes|requestAnimationFrame|<animate\b/i);
  for (const name of ['Qwen 4 35B', 'Qwen 4 Uncensored', 'Inkling 2 Mini', 'Inkling 2 Mini Uncensored', 'Gemma 4 Heretic']) {
    assert.ok(html.includes(name), name);
  }
});

test('inline scripts parse', () => {
  const scripts = [...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)].map((m) => m[1]);
  for (const s of scripts) new vm.Script(s);
});

test('size', () => {
  console.log(`# index.html is ${html.length} characters, ${html.split('\n').length} lines`);
  assert.ok(html.length > 4000);
});
