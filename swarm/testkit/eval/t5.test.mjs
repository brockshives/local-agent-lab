import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const { buildInvoice } = await import(pathToFileURL(path.join(process.env.TARGET, 'src/invoice.js')).href);

const labor = { desc: 'Labor', qty: 2, unitPrice: 100, taxable: false };
const router = { desc: 'Router', qty: 1, unitPrice: 300, taxable: true };

test('report 1: non-taxable labor is not taxed', () => {
  const inv = buildInvoice({ items: [labor], taxRatePct: 7, issuedOn: '2026-12-14' });
  assert.equal(inv.tax, 0);
  assert.equal(inv.total, 200);
});

test('mixed invoice taxes only the taxable lines', () => {
  const inv = buildInvoice({ items: [labor, router], taxRatePct: 7, issuedOn: '2026-12-14' });
  assert.deepEqual(inv, { subtotal: 500, discount: 0, tax: 21, total: 521, dueOn: '2027-01-13' });
});

test('discount is shared across lines before tax', () => {
  const inv = buildInvoice({ items: [labor, router], taxRatePct: 7, discountCode: 'SAVE10', issuedOn: '2026-12-14' });
  // taxable 300 keeps 90% = 270, tax 18.90
  assert.deepEqual(inv, { subtotal: 500, discount: 50, tax: 18.9, total: 468.9, dueOn: '2027-01-13' });
});

test('report 2: FLAT50 never exceeds the subtotal', () => {
  const inv = buildInvoice({ items: [{ desc: 'Cable', qty: 1, unitPrice: 30, taxable: true }], taxRatePct: 7, discountCode: 'FLAT50', issuedOn: '2026-12-14' });
  assert.equal(inv.discount, 30);
  assert.equal(inv.tax, 0);
  assert.equal(inv.total, 0);
});

test('FLAT50 on a larger invoice', () => {
  const inv = buildInvoice({ items: [router], taxRatePct: 7, discountCode: 'FLAT50', issuedOn: '2026-12-14' });
  assert.deepEqual(inv, { subtotal: 300, discount: 50, tax: 17.5, total: 267.5, dueOn: '2027-01-13' });
});

test('report 3: due dates', () => {
  const base = { items: [router], issuedOn: '2026-12-14' };
  assert.equal(buildInvoice(base).dueOn, '2027-01-13');
  assert.equal(buildInvoice({ ...base, netDays: 15 }).dueOn, '2026-12-29');
  assert.equal(buildInvoice({ ...base, netDays: 0 }).dueOn, '2026-12-14');
  assert.equal(buildInvoice({ items: [router], issuedOn: '2028-02-01', netDays: 30 }).dueOn, '2028-03-02');
});

test('all-taxable invoice with SAVE10 still works', () => {
  const inv = buildInvoice({ items: [router, { desc: 'Switch', qty: 2, unitPrice: 49.99, taxable: true }], taxRatePct: 7.25, discountCode: 'SAVE10', issuedOn: '2026-01-31' });
  assert.deepEqual(inv, { subtotal: 399.98, discount: 40, tax: 26.1, total: 386.08, dueOn: '2026-03-02' });
});

test('unknown code gives no discount, tax defaults to zero', () => {
  const inv = buildInvoice({ items: [router], discountCode: 'BOGUS', issuedOn: '2026-12-14' });
  assert.deepEqual(inv, { subtotal: 300, discount: 0, tax: 0, total: 300, dueOn: '2027-01-13' });
});

test('empty invoice has zeros and no NaN', () => {
  const inv = buildInvoice({ items: [], taxRatePct: 7, discountCode: 'FLAT50', issuedOn: '2026-12-14' });
  assert.deepEqual(inv, { subtotal: 0, discount: 0, tax: 0, total: 0, dueOn: '2027-01-13' });
});
