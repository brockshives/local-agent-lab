const PLAN_RATES = { basic: 25, standard: 45, premium: 70 };
const ADDON_RATES = { backup: 15, security: 10, m365: 8 };
const SERVER_RATE = 120;

const round2 = (n) => Math.round((n + Number.EPSILON) * 100) / 100;

function requireInt(value, min, label) {
  if (!Number.isInteger(value) || value < min) {
    throw new RangeError(`${label} must be an integer >= ${min}`);
  }
}

export function calculateQuote({ devices, servers = 0, plan, addOns = [], months = 1 } = {}) {
  requireInt(devices, 1, 'devices');
  requireInt(servers, 0, 'servers');
  requireInt(months, 1, 'months');
  if (!Object.hasOwn(PLAN_RATES, plan)) throw new TypeError(`unknown plan: ${plan}`);
  if (!Array.isArray(addOns)) throw new TypeError('addOns must be an array');

  let addOnRate = 0;
  for (const name of new Set(addOns)) {
    if (!Object.hasOwn(ADDON_RATES, name)) throw new TypeError(`unknown add-on: ${name}`);
    addOnRate += ADDON_RATES[name];
  }

  const subtotal = devices * PLAN_RATES[plan] + servers * SERVER_RATE + devices * addOnRate;
  const volume = devices >= 100 ? 15 : devices >= 50 ? 10 : devices >= 25 ? 5 : 0;
  const term = months >= 24 ? 8 : months >= 12 ? 5 : 0;
  const discountPct = Math.min(volume + term, 20);
  const monthly = round2(subtotal * (1 - discountPct / 100));
  const setupFee = months >= 24 ? 0 : 500;
  const total = round2(monthly * months + setupFee);

  return { subtotal: round2(subtotal), discountPct, monthly, setupFee, total };
}
