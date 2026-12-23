function toMinutes(hhmm, label) {
  const m = typeof hhmm === 'string' ? /^([01]\d|2[0-3]):([0-5]\d)$/.exec(hhmm) : null;
  if (!m) throw new RangeError(`${label} must be HH:MM`);
  return Number(m[1]) * 60 + Number(m[2]);
}

const pad = (n) => String(n).padStart(2, '0');
const toHHMM = (mins) => `${pad(Math.floor(mins / 60))}:${pad(mins % 60)}`;

function weekdayUtc(date) {
  const m = typeof date === 'string' ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(date) : null;
  if (!m) throw new RangeError('date must be YYYY-MM-DD');
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) {
    throw new RangeError('date is not a real calendar date');
  }
  return dt.getUTCDay();
}

export function generateSlots({ date, open = '08:00', close = '17:00', durationMin = 30, booked = [], breaks = [] } = {}) {
  const day = weekdayUtc(date);
  const openMin = toMinutes(open, 'open');
  const closeMin = toMinutes(close, 'close');
  if (closeMin <= openMin) throw new RangeError('close must be later than open');
  if (!Number.isInteger(durationMin) || durationMin < 5 || durationMin > 240) {
    throw new RangeError('durationMin must be an integer from 5 to 240');
  }
  if (day === 0 || day === 6) return [];

  const blocked = [...booked, ...breaks].map((b) => ({
    start: toMinutes(b.start, 'start'),
    end: toMinutes(b.end, 'end'),
  }));

  const slots = [];
  for (let start = openMin; start + durationMin <= closeMin; start += durationMin) {
    const end = start + durationMin;
    if (!blocked.some((b) => start < b.end && end > b.start)) slots.push(toHHMM(start));
  }
  return slots;
}
