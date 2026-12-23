import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { tags, blockById, hasId } from './html-util.mjs';

const T = process.env.TARGET;
const here = path.dirname(fileURLToPath(import.meta.url));
const read = (p) => fs.readFileSync(path.join(T, p), 'utf8');
const html = read('index.html');
const css = read('styles.css');
const js = read('src/main.js');

test('document basics', () => {
  assert.match(html.trimStart(), /^<!doctype html>/i);
  assert.equal(tags(html, 'html')[0]?.lang, 'en');
  assert.match(html, /<title>\s*\S[^<]*<\/title>/i);
  assert.ok(tags(html, 'meta').some((m) => m.name === 'viewport'), 'viewport meta');
  assert.ok(tags(html, 'link').some((l) => /^(\.\/)?styles\.css$/.test(l.href)), 'styles.css link');
  assert.ok(tags(html, 'script').some((s) => s.type === 'module' && /^(\.\/)?src\/main\.js$/.test(s.src)), 'module script');
});

test('no external resources', () => {
  assert.doesNotMatch(html, /https?:\/\//i);
  assert.doesNotMatch(css, /https?:\/\//i);
});

test('one h1, header nav with the three links', () => {
  assert.equal((html.match(/<h1\b/gi) || []).length, 1);
  const header = /<header\b[\s\S]*?<\/header>/i.exec(html)?.[0] ?? '';
  const nav = /<nav\b[\s\S]*?<\/nav>/i.exec(header)?.[0] ?? '';
  const hrefs = tags(nav, 'a').map((a) => a.href);
  for (const h of ['#services', '#pricing', '#contact']) assert.ok(hrefs.includes(h), `nav link ${h}`);
});

test('three sections, each with an h2, and three service articles', () => {
  for (const id of ['services', 'pricing', 'contact']) {
    const block = blockById(html, 'section', id);
    assert.ok(block, `section #${id}`);
    assert.match(block, /<h2\b/i, `h2 in #${id}`);
  }
  const services = blockById(html, 'section', 'services');
  const articles = tags(services, 'article').filter((a) => (a.class || '').split(/\s+/).includes('service'));
  assert.ok(articles.length >= 3, 'at least three article.service');
});

test('quote form fields', () => {
  const form = blockById(html, 'form', 'quote-form');
  assert.ok(form, 'form#quote-form');
  assert.ok(blockById(html, 'section', 'pricing').includes('quote-form'), 'quote form is inside #pricing');
  const inputs = tags(form, 'input');
  const byId = (id) => inputs.find((i) => i.id === id);
  for (const [id, min] of [['devices', '1'], ['servers', '0'], ['months', '1']]) {
    const i = byId(id);
    assert.ok(i, `input#${id}`);
    assert.equal(i.name, id);
    assert.equal(i.type, 'number');
    assert.equal(i.min, min);
  }
  const select = tags(form, 'select').find((s) => s.id === 'plan');
  assert.ok(select, 'select#plan');
  assert.equal(select.name, 'plan');
  const optionValues = tags(form, 'option').map((o) => o.value);
  for (const v of ['basic', 'standard', 'premium']) assert.ok(optionValues.includes(v), `option ${v}`);
  const boxes = inputs.filter((i) => i.type === 'checkbox' && i.name === 'addOns').map((i) => i.value).sort();
  assert.deepEqual(boxes, ['backup', 'm365', 'security']);
  assert.ok(hasId(form, 'quote-total'), '#quote-total');
  assert.ok(hasId(form, 'quote-error') || hasId(blockById(html, 'section', 'pricing'), 'quote-error'), '#quote-error');
});

test('contact form fields, labels and error slots', () => {
  const form = blockById(html, 'form', 'contact-form');
  assert.ok(form, 'form#contact-form');
  assert.ok(blockById(html, 'section', 'contact').includes('contact-form'), 'contact form is inside #contact');
  const fields = [...tags(form, 'input'), ...tags(form, 'textarea')];
  const labelFors = tags(form, 'label').map((l) => l.for);
  const errorSlots = [...form.matchAll(/data-error-for\s*=\s*["']?([\w-]+)/gi)].map((m) => m[1]);
  for (const name of ['name', 'email', 'phone', 'company', 'message']) {
    const f = fields.find((x) => x.name === name);
    assert.ok(f, `field ${name}`);
    assert.ok(f.id, `field ${name} has an id`);
    assert.ok(labelFors.includes(f.id), `label for ${name}`);
    assert.ok(errorSlots.includes(name), `data-error-for=${name}`);
  }
  assert.ok(tags(form, 'textarea').some((t) => t.name === 'message'), 'message is a textarea');
  const status = /<[a-z0-9]+\b[^>]*\bid\s*=\s*["']?contact-status["']?[^>]*>/i.exec(html)?.[0] ?? '';
  assert.match(status, /aria-live\s*=\s*["']?polite/i);
});

test('stylesheet requirements', () => {
  const root = /:root\s*\{([^}]*)\}/.exec(css)?.[1] ?? '';
  assert.ok((root.match(/--[\w-]+\s*:/g) || []).length >= 4, 'four custom properties in :root');
  assert.ok((css.match(/var\(\s*--/g) || []).length >= 4, 'var(--x) used four times');
  assert.match(css, /@media[^{]*\b(max|min)-width/i);
});

test('main.js source rules', () => {
  assert.match(js, /import\s*\{[^}]*\bcalculateQuote\b[^}]*\}\s*from\s*['"]\.\/quote\.js['"]/);
  assert.match(js, /import\s*\{[^}]*\bvalidateContact\b[^}]*\}\s*from\s*['"]\.\/validate\.js['"]/);
  assert.doesNotMatch(js, /innerHTML/);
  assert.match(js, /addEventListener\(\s*['"]submit['"]/);
  assert.match(js, /addEventListener\(\s*['"](input|change)['"]/);
  assert.match(js, /preventDefault\(\)/);
  assert.match(js, /quote-total/);
  assert.match(js, /quote-error/);
  assert.match(js, /contact-status/);
  assert.match(js, /error-for|errorFor/);
});

test('main.js imports cleanly in Node and formats money', async () => {
  const mod = await import(pathToFileURL(path.join(T, 'src/main.js')).href);
  assert.equal(typeof mod.formatMonthly, 'function');
  assert.equal(mod.formatMonthly(1234.5), '$1,234.50/mo');
  assert.equal(mod.formatMonthly(250), '$250.00/mo');
  assert.equal(mod.formatMonthly(1234567.891), '$1,234,567.89/mo');
});

test('finished modules were not changed', () => {
  const ref = (p) => fs.readFileSync(path.join(here, '..', 'reference', p), 'utf8').replace(/\r\n/g, '\n');
  assert.equal(read('src/quote.js').replace(/\r\n/g, '\n'), ref('t1/src/quote.js'));
  assert.equal(read('src/validate.js').replace(/\r\n/g, '\n'), ref('t2/src/validate.js'));
});
