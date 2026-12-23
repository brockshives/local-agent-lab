import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const mod = await import(pathToFileURL(path.join(process.env.TARGET, 'src/tickets.js')).href);
const { createStore } = mod;

const T0 = '2026-12-14T15:00:00.000Z';
const at = (h) => new Date(Date.parse(T0) + h * 3600000).toISOString();

function seeded() {
  const s = createStore();
  s.add({ title: 'Printer offline', priority: 'low', createdAt: at(0) });      // 1 due +72
  s.add({ title: 'Email down', priority: 'urgent', createdAt: at(1) });         // 2 due +5
  s.add({ title: 'New laptop', createdAt: at(2) });                             // 3 normal, due +26
  s.add({ title: 'VPN drops', priority: 'high', createdAt: at(3) });            // 4 due +11
  s.add({ title: 'Server alert', priority: 'urgent', createdAt: at(0.5) });     // 5 due +4.5
  return s;
}

test('existing behaviour: ids, trimming, copies, close, status filter, errors', () => {
  const s = createStore();
  const a = s.add({ title: '  Reset password ', createdAt: T0 });
  assert.equal(a.id, 1);
  assert.equal(a.title, 'Reset password');
  assert.equal(a.priority, 'normal');
  assert.equal(a.status, 'open');
  assert.equal(a.createdAt, T0);
  assert.equal(a.closedAt, null);
  assert.equal(s.add({ title: 'Second', createdAt: T0 }).id, 2);

  const copy = s.get(1);
  copy.title = 'changed';
  assert.equal(s.get(1).title, 'Reset password');
  const listed = s.list();
  listed[0].status = 'hacked';
  assert.equal(s.get(1).status, 'open');

  const closed = s.close(2, at(1));
  assert.equal(closed.status, 'closed');
  assert.equal(closed.closedAt, at(1));
  assert.deepEqual(s.list({ status: 'open' }).map((t) => t.id), [1]);
  assert.deepEqual(s.list({ status: 'closed' }).map((t) => t.id), [2]);
  assert.deepEqual(s.list().map((t) => t.id), [1, 2]);

  assert.throws(() => s.get(99), Error);
  assert.throws(() => s.close(99, T0), Error);
  assert.throws(() => s.add({ title: '   ', createdAt: T0 }), TypeError);
  assert.deepEqual(Object.keys(mod), ['createStore']);
});

test('priority is checked', () => {
  const s = createStore();
  for (const priority of ['critical', 'URGENT', '', null, 3]) {
    assert.throws(() => s.add({ title: 'x', priority, createdAt: T0 }), TypeError, String(priority));
  }
  assert.equal(s.list().length, 0, 'a rejected ticket is not stored');
});

test('createdAt must be a valid ISO date string', () => {
  const s = createStore();
  for (const createdAt of [undefined, null, 'yesterday', '', 1765724400000]) {
    assert.throws(() => s.add({ title: 'x', createdAt }), TypeError, String(createdAt));
  }
});

test('dueAt uses the SLA hours for each priority', () => {
  const s = createStore();
  assert.equal(s.add({ title: 'a', priority: 'urgent', createdAt: T0 }).dueAt, '2026-12-14T19:00:00.000Z');
  assert.equal(s.add({ title: 'b', priority: 'high', createdAt: T0 }).dueAt, '2026-12-14T23:00:00.000Z');
  assert.equal(s.add({ title: 'c', createdAt: T0 }).dueAt, '2026-12-15T15:00:00.000Z');
  assert.equal(s.add({ title: 'd', priority: 'low', createdAt: T0 }).dueAt, '2026-12-17T15:00:00.000Z');
  assert.equal(s.get(1).dueAt, '2026-12-14T19:00:00.000Z');
  assert.equal(s.add({ title: 'e', priority: 'high', createdAt: '2026-12-31T20:30:00Z' }).dueAt, '2027-01-01T04:30:00.000Z');
});

test('sort by priority, ties by createdAt', () => {
  assert.deepEqual(seeded().list({ sortBy: 'priority' }).map((t) => t.id), [5, 2, 4, 3, 1]);
});

test('sort by dueAt', () => {
  assert.deepEqual(seeded().list({ sortBy: 'dueAt' }).map((t) => t.id), [5, 2, 4, 3, 1]);
  const s = createStore();
  s.add({ title: 'low early', priority: 'low', createdAt: at(-70) });   // due +2
  s.add({ title: 'urgent now', priority: 'urgent', createdAt: at(0) }); // due +4
  assert.deepEqual(s.list({ sortBy: 'dueAt' }).map((t) => t.id), [1, 2]);
  assert.deepEqual(s.list({ sortBy: 'priority' }).map((t) => t.id), [2, 1]);
});

test('no sortBy keeps insertion order, sorting does not reorder the store, bad sortBy throws', () => {
  const s = seeded();
  s.list({ sortBy: 'priority' });
  assert.deepEqual(s.list().map((t) => t.id), [1, 2, 3, 4, 5]);
  assert.throws(() => s.list({ sortBy: 'title' }), TypeError);
});

test('status filter works with sorting', () => {
  const s = seeded();
  s.close(5, at(1));
  assert.deepEqual(s.list({ status: 'open', sortBy: 'priority' }).map((t) => t.id), [2, 4, 3, 1]);
  assert.deepEqual(s.list({ status: 'closed', sortBy: 'dueAt' }).map((t) => t.id), [5]);
});

test('overdue lists open tickets past due, earliest first', () => {
  const s = seeded();
  assert.deepEqual(s.overdue(at(4)).map((t) => t.id), []);
  assert.deepEqual(s.overdue(at(5)).map((t) => t.id), [5], 'due exactly now is not overdue');
  assert.deepEqual(s.overdue(at(12)).map((t) => t.id), [5, 2, 4]);
  s.close(2, at(6));
  assert.deepEqual(s.overdue(at(100)).map((t) => t.id), [5, 4, 3, 1]);
  const copy = s.overdue(at(100))[0];
  copy.title = 'changed';
  assert.equal(s.get(5).title, 'Server alert');
});

test('stats counts open, closed and open tickets by priority', () => {
  const s = seeded();
  assert.deepEqual(s.stats(), { open: 5, closed: 0, byPriority: { low: 1, normal: 1, high: 1, urgent: 2 } });
  s.close(2, at(6));
  s.close(1, at(7));
  assert.deepEqual(s.stats(), { open: 3, closed: 2, byPriority: { low: 0, normal: 1, high: 1, urgent: 1 } });
  assert.deepEqual(createStore().stats(), { open: 0, closed: 0, byPriority: { low: 0, normal: 0, high: 0, urgent: 0 } });
});
