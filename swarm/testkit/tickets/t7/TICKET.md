# Ticket T7: refactor the time report

`src/report.js` builds a weekly time report for a service desk. It works, but the same code is copied three times.
Refactor it. The text that `buildReport(rows)` returns must stay exactly the same, character for character, for every input.

Each row is `{ tech, client, minutes, billable, date }`. Rows whose `minutes` is not a number greater than 0 are ignored
(keep that behaviour everywhere).

## Required result

1. Export `formatHours(minutes)`: returns `'H:MM'`, for example `formatHours(125)` is `'2:05'`,
   `formatHours(0)` is `'0:00'`, `formatHours(600)` is `'10:00'`.
2. Export `groupTotals(rows, key)`: `key` is `'tech'` or `'client'`. Returns an array of
   `{ name, minutes, billableMinutes }`, one entry per distinct value of that key, sorted by `name`
   in the same order the report uses today (plain `Array.prototype.sort()` order). Ignored rows are not counted.
3. Keep exporting `buildReport(rows)` with identical output.
4. The report code must use `formatHours` and `groupTotals` instead of keeping copies of their logic.
   The hour and minute arithmetic must appear only once in the whole file, inside `formatHours`:
   after your change the text `/ 60` and the text `% 60` may each appear at most once in `src/report.js`.
5. Do not change the input rows or their order (no mutation of `rows`).

## Constraints

- Only edit files inside this folder. No dependencies.
- You cannot run commands. Check your work by reading it carefully, and trace one small example through by hand
  to confirm the spacing of each line is unchanged.
