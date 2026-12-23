# Ticket T5: fix the invoice bugs

`src/invoice.js` calculates invoice totals for a managed-IT company's billing page. Customers have reported three problems.
Find the causes and fix them. The comment block above `buildInvoice` describes the intended behaviour and is correct.

## Reports

1. "My invoice was all labor, which is not taxable, but I was charged sales tax."
   An invoice with one non-taxable $200 labor line at 7% tax shows $14.00 tax. It should show $0.
   On a mixed invoice only the taxable lines should be taxed (after their share of any discount).
2. "I used FLAT50 on a $30 invoice and the total came out negative."
3. "Due dates are wrong. An invoice issued 2026-12-14 with net 30 terms shows a due date years in the future."
   It should be 2027-01-13.

## Rules

- Keep the function name, parameters and the shape of the returned object exactly as they are.
- Do not change behaviour that already works: SAVE10, rounding to cents, unknown discount codes giving no discount.
- An invoice with no items has subtotal 0, discount 0, tax 0, total 0 and must not produce NaN.
- Only edit files inside this folder. No dependencies.
- You cannot run commands. Check your work by reading it carefully and working the three reports through by hand.
