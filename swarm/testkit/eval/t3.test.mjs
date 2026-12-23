import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const { generateSlots } = await import(pathToFileURL(path.join(process.env.TARGET, 'src/slots.js')).href);

const MON = '2026-12-14';

test('example from the ticket', () => {
  assert.deepEqual(
    generateSlots({ date: MON, open: '08:00', close: '10:00', booked: [{ start: '09:00', end: '09:30' }] }),
    ['08:00', '08:30', '09:30'],
  );
});

test('defaults give 18 half-hour slots', () => {
  const s = generateSlots({ date: MON });
  assert.equal(s.length, 18);
  assert.equal(s[0], '08:00');
  assert.equal(s[17], '16:30');
});

test('a slot must end by closing time', () => {
  const s = generateSlots({ date: MON, durationMin: 45 });
  assert.equal(s.length, 12);
  assert.equal(s.at(-1), '16:15');
  const t = generateSlots({ date: MON, open: '08:30', close: '17:00', durationMin: 60 });
  assert.deepEqual(t, ['08:30', '09:30', '10:30', '11:30', '12:30', '13:30', '14:30', '15:30']);
});

test('booked and breaks remove overlapping slots, touching edges stay', () => {
  const s = generateSlots({
    date: MON,
    open: '08:00',
    close: '14:00',
    booked: [{ start: '09:00', end: '10:00' }, { start: '10:40', end: '10:45' }],
    breaks: [{ start: '12:00', end: '13:00' }],
  });
  assert.deepEqual(s, ['08:00', '08:30', '10:00', '11:00', '11:30', '13:00', '13:30']);
});

test('weekends return an empty list', () => {
  assert.deepEqual(generateSlots({ date: '2026-12-12' }), []);
  assert.deepEqual(generateSlots({ date: '2026-12-13' }), []);
  assert.equal(generateSlots({ date: '2026-12-11' }).length, 18);
});

test('weekday does not depend on the local time zone', () => {
  const before = process.env.TZ;
  for (const tz of ['Pacific/Kiritimati', 'Pacific/Pago_Pago', 'America/Chicago']) {
    process.env.TZ = tz;
    assert.deepEqual(generateSlots({ date: '2026-12-12' }), [], tz);
    assert.equal(generateSlots({ date: MON }).length, 18, tz);
  }
  if (before === undefined) delete process.env.TZ; else process.env.TZ = before;
});

test('bad dates throw RangeError', () => {
  for (const date of ['12/14/2026', '2026-02-30', '2026-13-01', '2026-12-1', '', undefined, 20261214]) {
    assert.throws(() => generateSlots({ date }), RangeError, String(date));
  }
});

test('close must be later than open', () => {
  assert.throws(() => generateSlots({ date: MON, open: '17:00', close: '08:00' }), RangeError);
  assert.throws(() => generateSlots({ date: MON, open: '09:00', close: '09:00' }), RangeError);
});

test('duration must be an integer from 5 to 240', () => {
  for (const durationMin of [0, 4, 241, 2.5, '30']) {
    assert.throws(() => generateSlots({ date: MON, durationMin }), RangeError, String(durationMin));
  }
  assert.equal(generateSlots({ date: MON, durationMin: 240 }).length, 2);
  assert.equal(generateSlots({ date: MON, durationMin: 5, open: '08:00', close: '08:20' }).length, 4);
});

test('zero padding and ascending order', () => {
  const s = generateSlots({ date: MON, open: '07:05', close: '09:05', durationMin: 40 });
  assert.deepEqual(s, ['07:05', '07:45', '08:25']);
});
