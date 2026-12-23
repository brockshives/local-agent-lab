# Ticket T4: landing page and wiring

Build the one-page site for "Prairie IT", a managed-IT company. Create `index.html`, `styles.css` and `src/main.js`.
Two finished modules already exist in `src/` and must not be changed: read them first.

- `src/quote.js` exports `calculateQuote({ devices, servers, plan, addOns, months })` and returns
  `{ subtotal, discountPct, monthly, setupFee, total }`. It throws `RangeError` or `TypeError` on bad input.
- `src/validate.js` exports `validateContact(input)` and returns `{ valid, errors, data }`,
  where `errors` has a message per invalid field (`name`, `email`, `phone`, `company`, `message`).

## index.html

1. Starts with `<!doctype html>`, uses `<html lang="en">`, has a non-empty `<title>` and a viewport meta tag.
2. Links `styles.css` and loads `<script type="module" src="src/main.js"></script>`.
3. No external resources at all: the text `http://` or `https://` must not appear anywhere in the file.
4. Exactly one `<h1>`. A `<header>` containing a `<nav>` with links to `#services`, `#pricing` and `#contact`.
5. Three sections with ids `services`, `pricing`, `contact`, each with an `<h2>`.
6. `#services` contains at least three `<article class="service">` blocks.
7. `#pricing` contains `<form id="quote-form">` with:
   - `<input id="devices" name="devices" type="number" min="1">`
   - `<input id="servers" name="servers" type="number" min="0">`
   - `<select id="plan" name="plan">` with options whose values are `basic`, `standard`, `premium`
   - three checkboxes with `name="addOns"` and values `backup`, `security`, `m365`
   - `<input id="months" name="months" type="number" min="1">`
   - an element with `id="quote-total"` and an element with `id="quote-error"`
8. `#contact` contains `<form id="contact-form">` with inputs named `name`, `email`, `phone`, `company`
   and a `<textarea name="message">`. Every one of the five fields has an `id` and a `<label for="...">` pointing at it.
   For every field there is an element with `data-error-for="<field name>"`.
   There is an element with `id="contact-status"` and `aria-live="polite"`.

## styles.css

1. A `:root` block defining at least four custom properties (`--name: value`), used through `var(--...)` at least four times.
2. At least one `@media` query using `max-width` or `min-width`.
3. No `http://` or `https://` anywhere.

## src/main.js

1. Imports `calculateQuote` from `./quote.js` and `validateContact` from `./validate.js`.
2. Exports `formatMonthly(amount)`: returns US dollars with thousands separators, two decimals and `/mo`,
   for example `formatMonthly(1234.5)` is `'$1,234.50/mo'` and `formatMonthly(250)` is `'$250.00/mo'`.
3. All DOM code is guarded so that importing the file in Node (where `document` does not exist) does not throw.
4. On `input` or `change` in `#quote-form`: read the fields, call `calculateQuote`, and put `formatMonthly(result.monthly)`
   in `#quote-total`. If it throws, clear `#quote-total` and put the error message in `#quote-error`; otherwise clear `#quote-error`.
5. On `submit` of `#contact-form`: prevent the default, call `validateContact`, write each error message into the matching
   `data-error-for` element (and clear the others). When valid, set `#contact-status` to a thank-you message and reset the form.
6. Never use `innerHTML`. Use `textContent`.

## Constraints

- Only create or edit files inside this folder. Do not edit `src/quote.js` or `src/validate.js`. No dependencies.
- You cannot run commands. Check your work by reading it carefully against every rule above.
