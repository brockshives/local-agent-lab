# Ticket T3: appointment slots

Create `src/slots.js` (ES module). It lists the free appointment start times for one day on a managed-IT company website.

## API

```js
export function generateSlots({ date, open = '08:00', close = '17:00', durationMin = 30, booked = [], breaks = [] })
// returns an array of 'HH:MM' start times, ascending
```

## Rules

1. `date` is a `'YYYY-MM-DD'` string and must be a real calendar date. Anything else
   (wrong format such as `'12/14/2026'`, or impossible dates such as `'2026-02-30'`) throws `RangeError`.
2. Saturdays and Sundays return `[]`. Work out the weekday from the date string in UTC so the result
   does not depend on the computer's time zone.
3. `open` and `close` are 24-hour `'HH:MM'` strings. `close` must be later than `open`, otherwise throw `RangeError`.
4. `durationMin` must be an integer from 5 to 240, otherwise throw `RangeError`.
5. Candidate slots start at `open` and step by `durationMin`. A slot is offered only if it ends at or before `close`.
6. `booked` and `breaks` are arrays of `{ start: 'HH:MM', end: 'HH:MM' }`. A slot is removed if it overlaps any of them.
   Overlap means `slotStart < end && slotEnd > start`. Touching edges is not an overlap.
7. Times in the result are zero-padded, for example `'08:00'`, `'16:30'`.

## Example

`generateSlots({ date: '2026-12-14', open: '08:00', close: '10:00', booked: [{ start: '09:00', end: '09:30' }] })`
returns `['08:00', '08:30', '09:30']`. (2026-12-14 is a Monday.)

## Constraints

- Only create or edit files inside this folder. No dependencies.
- You cannot run commands. Check your work by reading it carefully against every rule above.
