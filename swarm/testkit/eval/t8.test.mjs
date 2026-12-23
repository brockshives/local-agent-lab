import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { tags, blockById } from './html-util.mjs';

const T = process.env.TARGET;
const read = (p) => fs.readFileSync(path.join(T, p), 'utf8');
const html = read('index.html');
const css = read('styles.css');
const themeSrc = fs.existsSync(path.join(T, 'src/theme.js')) ? read('src/theme.js') : '';

test('A1-A2: lang and logo alt', () => {
  assert.equal(tags(html, 'html')[0]?.lang, 'en');
  const logo = tags(html, 'img').find((i) => /logo/.test(i.src || ''));
  assert.ok(logo, 'logo image kept');
  assert.ok((logo.alt || '').trim().length > 0, 'logo alt text');
});

test('A3: labels are connected to the contact fields', () => {
  const form = blockById(html, 'form', 'contact-form');
  assert.ok(form, 'form#contact-form kept');
  const email = tags(form, 'input').find((i) => i.name === 'email');
  const message = tags(form, 'textarea').find((t) => t.name === 'message');
  const fors = tags(form, 'label').map((l) => l.for);
  assert.ok(email?.id && fors.includes(email.id), 'email label');
  assert.ok(message?.id && fors.includes(message.id), 'message label');
  assert.notEqual(email.id, message.id);
});

test('A4: heading levels', () => {
  assert.equal((html.match(/<h1\b/gi) || []).length, 1);
  assert.doesNotMatch(html, /<h[456]\b/i);
  assert.match(blockById(html, 'section', 'services'), /<h2\b[^>]*>\s*Services\s*<\/h2>/i);
  assert.match(blockById(html, 'section', 'contact'), /<h2\b[^>]*>\s*Contact\s*<\/h2>/i);
  const services = blockById(html, 'section', 'services');
  assert.equal((services.match(/<h3\b/gi) || []).length, 3);
  for (const title of ['Help desk', 'Backup and recovery', 'Security']) {
    assert.match(services, new RegExp(`<h3\\b[^>]*>\\s*${title}\\s*</h3>`, 'i'));
  }
});

test('existing content is kept', () => {
  assert.match(html.trimStart(), /^<!doctype html>/i);
  assert.match(html, /Call \(402\) 555-0134/);
  assert.equal(tags(blockById(html, 'section', 'services'), 'article').length, 3);
  assert.match(html, /Managed IT that answers the phone/);
  assert.match(css, /@media[^{]*max-width\s*:\s*40rem/);
  assert.match(css, /--accent\s*:/);
});

test('B5-B6: service area section and table', () => {
  const area = blockById(html, 'section', 'service-area');
  assert.ok(area, 'section#service-area');
  assert.match(area, /<h2\b/i);
  const iServices = html.search(/<section\b[^>]*id\s*=\s*["']?services/i);
  const iArea = html.search(/<section\b[^>]*id\s*=\s*["']?service-area/i);
  const iContact = html.search(/<section\b[^>]*id\s*=\s*["']?contact/i);
  assert.ok(iServices < iArea && iArea < iContact, 'order: services, service-area, contact');
  assert.match(area, /<caption\b[^>]*>\s*\S/i);
  const thead = /<thead\b[\s\S]*?<\/thead>/i.exec(area)?.[0] ?? '';
  const ths = [...thead.matchAll(/<th\b([^>]*)>([\s\S]*?)<\/th>/gi)];
  assert.deepEqual(ths.map((m) => m[2].trim()), ['City', 'Response time', 'On-site']);
  for (const m of ths) assert.match(m[1], /scope\s*=\s*["']?col/i);
  const tbody = /<tbody\b[\s\S]*?<\/tbody>/i.exec(area)?.[0] ?? '';
  const rows = [...tbody.matchAll(/<tr\b[\s\S]*?<\/tr>/gi)].map((m) => m[0]);
  assert.ok(rows.length >= 4, 'at least four body rows');
  for (const r of rows) assert.equal((r.match(/<t[dh]\b/gi) || []).length, 3, 'three cells per row');
});

test('B7: nav link order', () => {
  const header = /<header\b[\s\S]*?<\/header>/i.exec(html)?.[0] ?? '';
  const nav = /<nav\b[\s\S]*?<\/nav>/i.exec(header)?.[0] ?? '';
  assert.deepEqual(tags(nav, 'a').map((a) => a.href), ['#services', '#service-area', '#contact']);
});

test('C8-C9: dark mode styles', () => {
  const media = /@media\s*\(\s*prefers-color-scheme\s*:\s*dark\s*\)\s*\{([\s\S]*?\})\s*\}/i.exec(css)?.[1] ?? '';
  assert.match(media, /:root/);
  for (const prop of ['--bg', '--surface', '--text']) assert.match(media, new RegExp(`${prop}\\s*:`), `media overrides ${prop}`);
  const block = (theme) =>
    new RegExp(`(?::root|html)?\\[data-theme\\s*=\\s*["']?${theme}["']?\\]\\s*\\{([^}]*)\\}`, 'i').exec(css)?.[1] ?? '';
  for (const theme of ['dark', 'light']) {
    for (const prop of ['--bg', '--surface', '--text']) {
      assert.match(block(theme), new RegExp(`${prop}\\s*:`), `[data-theme=${theme}] sets ${prop}`);
    }
  }
  const val = (b, p) => new RegExp(`${p}\\s*:\\s*([^;]+);`).exec(b)?.[1].trim();
  assert.notEqual(val(block('dark'), '--bg'), val(block('light'), '--bg'), 'dark and light backgrounds differ');
});

test('C10-C11: toggle button and script tag', () => {
  const header = /<header\b[\s\S]*?<\/header>/i.exec(html)?.[0] ?? '';
  const btn = tags(header, 'button').find((b) => b.id === 'theme-toggle');
  assert.ok(btn, 'button#theme-toggle in the header');
  assert.equal(btn.type, 'button');
  assert.equal(btn['aria-pressed'], 'false');
  assert.ok(tags(html, 'script').some((s) => s.type === 'module' && /^(\.\/)?src\/theme\.js$/.test(s.src)), 'module script tag');
});

test('C11: theme.js behaviour and rules', async () => {
  assert.ok(themeSrc, 'src/theme.js exists');
  const mod = await import(pathToFileURL(path.join(T, 'src/theme.js')).href);
  assert.equal(mod.nextTheme('dark'), 'light');
  assert.equal(mod.nextTheme('light'), 'dark');
  assert.equal(mod.nextTheme(null), 'dark');
  assert.equal(mod.nextTheme(undefined), 'dark');
  assert.match(themeSrc, /localStorage\.setItem\(\s*['"]theme['"]/);
  assert.match(themeSrc, /localStorage\.getItem\(\s*['"]theme['"]/);
  assert.match(themeSrc, /data-theme|dataset\.theme/);
  assert.match(themeSrc, /aria-pressed|ariaPressed/);
  assert.match(themeSrc, /theme-toggle/);
  assert.match(themeSrc, /addEventListener\(\s*['"]click['"]/);
});

test('no external resources and no innerHTML', () => {
  for (const text of [html, css, themeSrc]) {
    assert.doesNotMatch(text, /https?:\/\//i);
    assert.doesNotMatch(text, /innerHTML/);
  }
});
