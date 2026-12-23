# Ticket T8: accessibility fixes, a service-area table and dark mode

`index.html` and `styles.css` are the live page for "Prairie IT". Read both first, then make the changes below.
Keep everything that is already there unless a step says to change it: the sections `#services` and `#contact`,
the three service articles, the form `#contact-form`, and the text `Call (402) 555-0134`.

## A. Accessibility fixes

1. Add `lang="en"` to the `<html>` tag.
2. The logo image has no alternative text. Give it a non-empty `alt`.
3. The two contact fields have labels that are not connected to them. Give the email input and the message textarea
   an `id` each, and point their `<label for="...">` at those ids.
4. Fix the heading levels: the section titles "Services" and "Contact" must be `<h2>`, and the three service titles `<h3>`.
   The page must have no `<h4>` or `<h5>` left, and still exactly one `<h1>`.

## B. Service area section

5. Add a new `<section id="service-area">` directly after the `#services` section and before `#contact`, with an `<h2>`.
6. Inside it, a `<table>` with a `<caption>`, a `<thead>` whose three header cells are `<th scope="col">`
   reading `City`, `Response time`, `On-site`, and a `<tbody>` with at least four rows of three cells.
7. Add a link to `#service-area` in the header `<nav>`, between Services and Contact.

## C. Dark mode

8. In `styles.css` add `@media (prefers-color-scheme: dark)` that overrides the colour custom properties on `:root`
   (at least `--bg`, `--surface` and `--text`).
9. Also add rules so that `:root[data-theme="dark"]` forces the dark colours and `:root[data-theme="light"]` forces the light colours.
10. Add `<button id="theme-toggle" type="button" aria-pressed="false">` to the header.
11. Create `src/theme.js` (ES module) and load it from `index.html` with `<script type="module" src="src/theme.js"></script>`.
    - It exports `nextTheme(current)`: returns `'light'` when `current` is `'dark'`, and `'dark'` for anything else.
    - On click of `#theme-toggle` it sets `data-theme` on `document.documentElement` to the next theme,
      saves it with `localStorage.setItem('theme', ...)`, and sets the button's `aria-pressed` to `'true'` when dark, `'false'` when light.
    - On load it applies a saved theme from `localStorage.getItem('theme')` if there is one.
    - All DOM and localStorage code is guarded so importing the file in Node (no `document`) does not throw.

## Constraints

- No external resources: `http://` and `https://` must not appear in any file. No dependencies. Never use `innerHTML`.
- Only create or edit files inside this folder.
- You cannot run commands. Check your work by reading it carefully against every numbered step.
