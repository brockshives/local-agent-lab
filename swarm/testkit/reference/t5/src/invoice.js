// Invoice totals for the billing page. Written in 2023, lightly maintained.

const DISCOUNT_CODES = {
  SAVE10: { type: 'percent', value: 10 },
  FLAT50: { type: 'flat', value: 50 },
};

function round2(n) {
  return Math.round((n + Number.EPSILON) * 100) / 100;
}

function lineTotal(item) {
  return item.qty * item.unitPrice;
}

function computeDiscount(subtotal, code) {
  const rule = DISCOUNT_CODES[code];
  if (!rule) return 0;
  if (rule.type === 'percent') return round2(subtotal * (rule.value / 100));
  return Math.min(rule.value, subtotal);
}

function addDays(isoDate, days) {
  const [y, m, d] = isoDate.split('-').map(Number);
  const due = new Date(Date.UTC(y, m - 1, d + days));
  return due.toISOString().slice(0, 10);
}

/**
 * items: [{ desc, qty, unitPrice, taxable }]
 * taxRatePct: sales tax percent, applied to taxable items only, after the discount.
 *   The discount is spread across all items in proportion to their line totals.
 * discountCode: optional. SAVE10 = 10% off the subtotal. FLAT50 = $50 off, never more than the subtotal.
 * issuedOn: 'YYYY-MM-DD'. netDays: payment terms, default 30.
 * Returns { subtotal, discount, tax, total, dueOn }.
 */
export function buildInvoice({ items, taxRatePct = 0, discountCode, issuedOn, netDays = 30 }) {
  let subtotal = 0;
  let taxableSubtotal = 0;
  for (const item of items) {
    subtotal += lineTotal(item);
    if (item.taxable) taxableSubtotal += lineTotal(item);
  }
  subtotal = round2(subtotal);

  const discount = computeDiscount(subtotal, discountCode);

  const keptShare = subtotal > 0 ? (subtotal - discount) / subtotal : 0;
  const taxableBase = taxableSubtotal * keptShare;
  const tax = round2(taxableBase * (taxRatePct / 100));

  const total = round2(subtotal - discount + tax);

  return {
    subtotal,
    discount,
    tax,
    total,
    dueOn: addDays(issuedOn, netDays),
  };
}
