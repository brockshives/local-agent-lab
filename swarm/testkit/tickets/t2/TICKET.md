# Ticket T2: contact form validation

Create `src/validate.js` (ES module). It validates the contact form on a managed-IT company website.

## API

```js
export function validateContact(input)
// returns { valid, errors, data }
//   valid:  boolean, true when errors has no keys
//   errors: object with a short message string for each invalid field only
//   data:   { name, email, phone, company, message } normalized strings (always all five keys)
```

## Rules

1. The function never throws, including for `validateContact(undefined)` or `validateContact(null)`.
   Any field that is not a string (missing, null, a number) is treated as an empty string.
2. `name`: required. Trim it and collapse every run of whitespace inside it to one space.
   After that it must be 2 to 80 characters.
3. `email`: required. Trim and lowercase it. It must have no whitespace, exactly one `@`,
   a non-empty part before the `@`, and a domain after the `@` that contains at least one dot,
   has no empty labels (so no leading, trailing or double dots), and ends in a label of at least 2 letters (a-z only).
4. `phone`: optional. Trim it. If empty, `data.phone` is `''` and there is no error.
   Otherwise remove spaces, dashes, dots and parentheses. An optional leading `+1` or `1` is the US country code.
   What remains must be exactly 10 digits and the first digit must be 2 to 9.
   The normalized value is `+1` followed by the 10 digits, for example `(402) 555-0134` becomes `+14025550134`.
   Any other character (letters, etc.) makes it invalid.
5. `company`: optional. Trim it. More than 100 characters is an error.
6. `message`: required. Trim it. It must be 10 to 2000 characters.
7. For an invalid field, `data` holds the trimmed input (for `email` trimmed and lowercased, for `name` trimmed and collapsed).

## Example

```js
validateContact({ name: ' Ada  Lovelace ', email: 'ADA@Example.com', phone: '(402) 555-0134', message: 'Please call me back.' })
// { valid: true, errors: {}, data: { name: 'Ada Lovelace', email: 'ada@example.com', phone: '+14025550134', company: '', message: 'Please call me back.' } }
```

## Constraints

- Only create or edit files inside this folder. No dependencies.
- You cannot run commands. Check your work by reading it carefully against every rule above.
