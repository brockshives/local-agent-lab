# Ticket T6: add priorities, due times and stats to the ticket store

`src/tickets.js` is a working in-memory help desk ticket store. Read it first. Add the features below
without breaking anything it already does (ids counting up from 1, `get` and `list` returning copies,
`close`, the status filter, errors for unknown ids and empty titles).

Dates are ISO 8601 strings in UTC such as `'2026-12-14T15:00:00.000Z'`.

## Changes

1. **Priority check.** `priority` must be `'low'`, `'normal'`, `'high'` or `'urgent'`. Default stays `'normal'`.
   `add` throws `TypeError` for anything else.
2. **Due time.** `add` requires `createdAt` to be a valid ISO date string (throw `TypeError` if it is missing or not a valid date).
   Each ticket gets a `dueAt` field: `createdAt` plus the SLA for its priority, as an ISO string from `toISOString()`.
   SLA hours: urgent 4, high 8, normal 24, low 72.
3. **Sorting.** `list({ status, sortBy })`:
   - `sortBy: 'priority'` puts urgent first, then high, normal, low. Ties are ordered by `createdAt`, earliest first.
   - `sortBy: 'dueAt'` orders by `dueAt`, earliest first.
   - no `sortBy` keeps the order the tickets were added.
   - any other `sortBy` throws `TypeError`.
   The status filter still works together with sorting.
4. **Overdue.** New method `overdue(now)`: `now` is an ISO string. Returns copies of the open tickets whose `dueAt`
   is earlier than `now`, earliest `dueAt` first. Closed tickets are never overdue.
5. **Stats.** New method `stats()` returns `{ open, closed, byPriority: { low, normal, high, urgent } }`.
   `open` and `closed` are counts. `byPriority` counts open tickets only, and always has all four keys.

## Constraints

- Keep `createStore()` as the only export. Only edit files inside this folder. No dependencies.
- You cannot run commands. Check your work by reading it carefully against every point above.
