# Ticket T1: pricing engine

Create `src/quote.js` (ES module). It powers the pricing calculator on a managed-IT company website.

## API

```js
export function calculateQuote({ devices, servers = 0, plan, addOns = [], months = 1 })
// returns { subtotal, discountPct, monthly, setupFee, total }
```

## Rules

1. `devices` must be an integer >= 1. `servers` must be an integer >= 0. `months` must be an integer >= 1.
   Anything else throws `RangeError`.
2. `plan` is `'basic'`, `'standard'` or `'premium'`: 25, 45 or 70 dollars per device per month.
   Any other plan throws `TypeError`.
3. Each server costs 120 per month.
4. `addOns` is an array of `'backup'` (15 per device per month), `'security'` (10 per device per month)
   and `'m365'` (8 per device per month). An unknown add-on throws `TypeError`. A duplicate add-on counts once.
5. `subtotal` = devices x plan rate + servers x 120 + devices x (sum of add-on rates). This is per month, before discounts.
6. Volume discount by `devices`: 100 or more = 15, 50 or more = 10, 25 or more = 5, otherwise 0 (percent).
7. Term discount by `months`: 24 or more = 8, 12 or more = 5, otherwise 0 (percent).
8. `discountPct` = volume + term, capped at 20.
9. `monthly` = subtotal x (1 - discountPct / 100).
10. `setupFee` = 0 when months >= 24, otherwise 500.
11. `total` = monthly x months + setupFee.
12. `subtotal`, `monthly` and `total` are numbers rounded to 2 decimals (no floating-point tails such as 7241.849999).

## Example

`calculateQuote({ devices: 10, plan: 'basic' })` returns
`{ subtotal: 250, discountPct: 0, monthly: 250, setupFee: 500, total: 750 }`.

## Constraints

- Only create or edit files inside this folder. No dependencies.
- You cannot run commands. Check your work by reading it carefully against every rule above.
