import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const { calculateQuote } = await import(pathToFileURL(path.join(process.env.TARGET, 'src/quote.js')).href);

test('basic example from the ticket', () => {
  assert.deepEqual(calculateQuote({ devices: 10, plan: 'basic' }), {
    subtotal: 250, discountPct: 0, monthly: 250, setupFee: 500, total: 750,
  });
});

test('servers, add-ons, volume and term discount', () => {
  const q = calculateQuote({ devices: 30, servers: 2, plan: 'standard', addOns: ['backup', 'security'], months: 12 });
  assert.deepEqual(q, { subtotal: 2340, discountPct: 10, monthly: 2106, setupFee: 500, total: 25772 });
});

test('discount is capped at 20 and setup fee waived at 24 months', () => {
  const q = calculateQuote({ devices: 120, plan: 'premium', months: 24 });
  assert.deepEqual(q, { subtotal: 8400, discountPct: 20, monthly: 6720, setupFee: 0, total: 161280 });
});

test('volume tiers at the exact boundaries', () => {
  assert.equal(calculateQuote({ devices: 24, plan: 'basic' }).discountPct, 0);
  assert.equal(calculateQuote({ devices: 25, plan: 'basic' }).discountPct, 5);
  assert.equal(calculateQuote({ devices: 50, plan: 'basic' }).discountPct, 10);
  assert.equal(calculateQuote({ devices: 100, plan: 'basic' }).discountPct, 15);
});

test('term tiers at the exact boundaries', () => {
  assert.equal(calculateQuote({ devices: 1, plan: 'basic', months: 11 }).discountPct, 0);
  assert.equal(calculateQuote({ devices: 1, plan: 'basic', months: 12 }).discountPct, 5);
  assert.equal(calculateQuote({ devices: 1, plan: 'basic', months: 23 }).setupFee, 500);
  assert.equal(calculateQuote({ devices: 1, plan: 'basic', months: 24 }).discountPct, 8);
});

test('duplicate add-ons count once', () => {
  const a = calculateQuote({ devices: 10, plan: 'basic', addOns: ['backup', 'backup'] });
  const b = calculateQuote({ devices: 10, plan: 'basic', addOns: ['backup'] });
  assert.deepEqual(a, b);
  assert.equal(a.subtotal, 400);
});

test('rounded to cents with no floating-point tail', () => {
  const q = calculateQuote({ devices: 33, plan: 'basic', addOns: ['m365'], months: 7 });
  assert.equal(q.subtotal, 1089);
  assert.equal(q.monthly, 1034.55);
  assert.equal(q.total, 7741.85);
});

test('bad numbers throw RangeError', () => {
  assert.throws(() => calculateQuote({ devices: 0, plan: 'basic' }), RangeError);
  assert.throws(() => calculateQuote({ devices: 2.5, plan: 'basic' }), RangeError);
  assert.throws(() => calculateQuote({ devices: '10', plan: 'basic' }), RangeError);
  assert.throws(() => calculateQuote({ devices: 5, servers: -1, plan: 'basic' }), RangeError);
  assert.throws(() => calculateQuote({ devices: 5, plan: 'basic', months: 0 }), RangeError);
});

test('unknown plan or add-on throws TypeError', () => {
  assert.throws(() => calculateQuote({ devices: 5, plan: 'gold' }), TypeError);
  assert.throws(() => calculateQuote({ devices: 5, plan: 'basic', addOns: ['vpn'] }), TypeError);
});

test('defaults: no servers, no add-ons, one month', () => {
  const q = calculateQuote({ devices: 4, plan: 'premium' });
  assert.deepEqual(q, { subtotal: 280, discountPct: 0, monthly: 280, setupFee: 500, total: 780 });
});
