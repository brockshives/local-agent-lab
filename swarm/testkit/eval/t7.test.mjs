import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const file = path.join(process.env.TARGET, 'src/report.js');
const mod = await import(pathToFileURL(file).href);
const legacy = await import(pathToFileURL(path.join(here, '..', 'tickets', 't7', 'src', 'report.js')).href);
const src = fs.readFileSync(file, 'utf8');

const row = (tech, client, minutes, billable) => ({ tech, client, minutes, billable, date: '2026-12-14' });

const week = [
  row('Priya', 'Acme Dental', 95, true),
  row('Marcus', 'Lincoln Law', 30, false),
  row('Priya', 'Lincoln Law', 125, true),
  row('alex', 'Acme Dental', 600, true),
  row('Marcus', 'Acme Dental', 7, true),
  row('Zed', 'Big Red Storage and Logistics Co', 61, false),
  row('Marcus', 'Lincoln Law', 0, true),
  row('Marcus', 'Lincoln Law', -15, true),
  row('Priya', 'Acme Dental', '45', true),
  row('Priya', 'Acme Dental', NaN, true),
];

const cases = {
  'normal week': week,
  'empty': [],
  'only ignored rows': [row('A', 'B', 0, true), row('A', 'B', 'x', false)],
  'nothing billable': [row('Sam', 'Co', 59, false), row('Sam', 'Co', 1, false)],
  'single row': [row('Sam', 'Co', 5, true)],
  'big numbers': [row('Sam', 'Co', 6000, true), row('Sam', 'Other', 6001, false)],
};

for (const [name, rows] of Object.entries(cases)) {
  test(`buildReport output is unchanged: ${name}`, () => {
    assert.equal(mod.buildReport(rows), legacy.buildReport(rows));
  });
}

test('formatHours', () => {
  assert.equal(mod.formatHours(125), '2:05');
  assert.equal(mod.formatHours(0), '0:00');
  assert.equal(mod.formatHours(600), '10:00');
  assert.equal(mod.formatHours(59), '0:59');
  assert.equal(mod.formatHours(6001), '100:01');
});

test('groupTotals by tech and by client', () => {
  assert.deepEqual(mod.groupTotals(week, 'tech'), [
    { name: 'Marcus', minutes: 37, billableMinutes: 7 },
    { name: 'Priya', minutes: 220, billableMinutes: 220 },
    { name: 'Zed', minutes: 61, billableMinutes: 0 },
    { name: 'alex', minutes: 600, billableMinutes: 600 },
  ]);
  assert.deepEqual(mod.groupTotals(week, 'client'), [
    { name: 'Acme Dental', minutes: 702, billableMinutes: 702 },
    { name: 'Big Red Storage and Logistics Co', minutes: 61, billableMinutes: 0 },
    { name: 'Lincoln Law', minutes: 155, billableMinutes: 125 },
  ]);
  assert.deepEqual(mod.groupTotals([], 'tech'), []);
});

test('input rows are not mutated', () => {
  const frozen = Object.freeze(week.map((r) => Object.freeze({ ...r })));
  assert.equal(mod.buildReport(frozen), legacy.buildReport(week));
  assert.equal(mod.groupTotals(frozen, 'tech').length, 4);
});

test('the duplication is gone', () => {
  assert.ok((src.match(/\/\s*60\b/g) || []).length <= 1, '"/ 60" appears at most once');
  assert.ok((src.match(/%\s*60\b/g) || []).length <= 1, '"% 60" appears at most once');
  assert.ok((src.match(/\bformatHours\(/g) || []).length >= 2, 'formatHours is defined and used');
  assert.ok((src.match(/\bgroupTotals\(/g) || []).length >= 2, 'groupTotals is defined and used');
  assert.deepEqual(Object.keys(mod).sort(), ['buildReport', 'formatHours', 'groupTotals']);
});
