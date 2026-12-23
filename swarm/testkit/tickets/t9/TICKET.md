# Ticket T9: "Local AI Lab" page (design brief)

Build a new page for a personal portfolio site. The existing site is dark and cinematic: a near-black blue control room,
a wall of glowing screens, a huge bold white headline in the lower left, small uppercase nav text. It looks expensive.
This page has to feel like it belongs there. It must not look like a template or a plain corporate page.

## The page

The owner runs AI models on his own PC (one RTX 5090 graphics card, 32 GB of video memory) and has Claude manage
a team of four local coding workers. The page shows that off.

1. **Hero.** Full-screen, animated, feels like standing in front of a running GPU rig or server room at night.
   Big headline, one-line subhead, and a few live-looking readouts (tokens per second, GPU memory, workers busy) that move.
2. **Models.** Five cards: Qwen 4 35B, Qwen 4 Uncensored, Inkling 2 Mini, Inkling 2 Mini Uncensored, Gemma 4 Heretic.
   Each with a one-line description and a speed number. Cards should react to hover.
3. **How the swarm works.** An animated diagram: one manager at the top sending tickets down to four workers,
   and results coming back up to a "tests" gate.
4. **Numbers.** A strip of three or four large statistics (for example "443 tokens/s across four workers").
5. **Contact call to action** at the bottom.

## Hard rules

- One file only: `index.html`, with the CSS and JavaScript inside it.
- No external resources of any kind: the text `http://` or `https://` must not appear in the file. No images, fonts or libraries from the web.
  Draw everything with CSS, inline SVG or canvas.
- Works on a phone-width screen as well as a desktop.
- Respects `prefers-reduced-motion`.
- Exactly one `<h1>`.

## Constraints

- Only create or edit files inside this folder.
- You cannot run commands. Read your finished file through once from top to bottom and fix anything broken.
