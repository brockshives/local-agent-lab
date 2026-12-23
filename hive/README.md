# Agent Swarm (the `hive` folder)

A team of small local models on one NVIDIA card that works through a job on its own and proves each step, so
only the steps it could not finish come back to you, or to Claude. Everything listens on 127.0.0.1 only. It is
separate from the chat launcher (`launchers`, llama-swap on port 9292) and from NOCA (`noca`), and never edits
their files.

Every number and test result in this file was measured on the PC it was built on (RTX 5090 with 32 GB, Windows 11)
on 2026-12-20; "this PC" below means that one. On another card the memory figures hold and the speeds do not.
Two things differ from the copy those tests ran on, to make it portable: paths are found through `paths.py`
instead of being fixed, and the foreman's and supervisor's instructions say "the user" where they named the
original owner. On 2026-12-22 this copy, as published, ran its self-test job and one three-round Persistent job
on real models (see "Test results"); the other figures were not re-run here. `SETUP.md` in the lab folder has
the install and the first live run.

## Using it

Double-click **Agent Swarm** on the Desktop (amber icon with three hexagons).

The window (layout since 2026-12-21):

- **Left:** New conversation and your earlier conversations (click one to bring it back). Under them:
  - **Swarm lights** (while a swarm is up): one light each for the foreman, every agent, the reviewer and the
    second-try model. Dark is idle. Orange is thinking, blue is writing, green is working with its tools,
    yellow is having its work checked, violet is a review in progress. The words beside a light say the same.
  - **Swarm setup**: which swarm and how many agents (each row opens its choices beside it), the Computer use
    switch, and Start or Stop.
  - What this PC is doing: graphics memory, graphics card load, temperature and watts, processor, memory.
- **Middle:** the conversation, with the box docked at the bottom. Under the box, **Persistent** (see
  "Persistent mode" below), then **Swarm setup** and the chip
  naming the swarm both open the same menu; rows with an arrow open more choices beside them: **Which swarm ›**,
  **Agents working at once ›** (each with what it costs and whether it fits now), a **Computer use** switch,
  **Start** or **Stop** the swarm, and shortcuts into the right panel.
- **Right** (the **Agents, setup and files** button, top right; it opens by itself when a job starts): what the
  agents are doing, the full swarm setup with costs, and jobs, records and files. In a narrow window the left
  panel steps aside while this one is open, so the conversation keeps its room.

It is one conversation, like a chat with Claude. You type at the bottom (Enter sends, or press
**Speak**); everything comes back in the same thread, in order:

1. **Your message.** If no swarm is running, sending starts the one selected under Swarm setup.
2. **The plan.** A foreman model restates what it understood and the steps, with full instructions for each
   agent. Nothing has run yet. Press **Run this plan**, or **Throw it away**. If it asked a question, your
   next message is your answer.
3. **A progress line** while the agents work (steps passed, time, tokens, **Stop this job**). You can keep
   sending messages meanwhile; a new plan can be run when the current job ends.
4. **The response.** When the job ends the foreman writes one reply: the answer first, the result or its
   main findings, what was done, and anything not finished. The last line (steps passed, time, tokens, where
   the files are) is filled in by code, not by the model. Under it: **How the swarm did it**, one folded
   line (how many steps needed no corrections, how often the scripted check and the reviewer sent work back);
   opened, it has one short line per step: which agent and model did it, how many tries, and what the check and
   the reviewer each did. Code writes it from the job's records, so it is exact and costs no model time. Then
   **Files it produced** (every file, final ones first, each with its size and whether it is shown in full,
   with Open and Show in folder) and **Report** (every step with its evidence).

**It remembers the conversation.** A follow-up ("do the same for the other folder", "which of those use
three.js?") is understood from what came before, and a question it can answer from the conversation is
answered directly, with no agents. **"Open it"**, "open that file", "show me the folder" open the file or
folder on this PC: documents, pictures, data and Blender files in their usual program; scripts and programs
are shown in their folder instead, because opening one on Windows runs it; nothing outside the folders the
conversation has worked in. **New conversation** (top of the left panel) is the only thing that makes it
forget; the old conversation is kept in `conversations\` and listed under **Earlier conversations**, where a
click brings it back (the one in front is kept first, so nothing is lost). The conversation survives closing
the panel.

**Speak works without the internet.** Press Speak, talk, press Stop. The recording is turned into text on
this PC by a small voice service the panel starts for itself (Whisper `small.en` on the CPU, so it does not
take GPU memory from a swarm). What it has heard so far appears in the box every couple of seconds while you
talk; Stop does one careful final pass (a 26-second request took 1.9 seconds). Nothing is sent anywhere. The
first time, the browser asks to use the microphone. If offline voice were ever missing, Speak falls back to
the browser's own recognition, which needs the internet, and says so.

In the right panel:

- **What the agents are doing** opens by itself when a job starts: the Orchestrator box (the whole job) and a
  box per agent (what it is on, a timer and token count, and what it just did). The agents' thinking is not
  shown in the boxes; it is word for word under "click a step" below.
- **Swarm setup** says in one line what will be used. Open it to choose: which swarm, how many agents, and
  directly under that what the pick will use on this PC. Every card says when to pick it and what you give
  up. **Computer use** is a switch next to Start (the same switch as in the menu under the box). While a swarm
  runs, a green line above the box has **Stop swarm**.
- **Under the hood** (every job, each step's record, the raw files): you rarely need it, because the Files and
  Report buttons under a response open the right part of it. It is where a job that already exists (one Claude
  wrote, or a test job such as `acceptance`) is run again, and where you click any step to read its
  word-for-word thinking. A job that was stopped, or cut off by a power
  loss, carries on where it left off when run again.

**Attach a file** (since 2026-12-22): the **+** left of the box, or paste a file into the box, or drop one on
it. Each file shows as a chip above the box (× takes it off). On Send the file is kept in
`attachments\<date>-<number>\` and its full path is added to your message, which is what lets the foreman give
the agents that folder to read. Agents read text files; a picture or a program is kept too, but its chip says
the agents cannot read it. Up to 25 MB a file; for more, give the swarm a folder's path instead.

**Copy** is under every response (first button in its row) and at the top of a Report. It copies the response
as it was written, tables and headings included, so it pastes cleanly into a document or another chat.

**Watch the computer…** in the swarm menu (the chip naming the swarm, under the box) opens the sandbox desktop
that computer tasks run on, in its own window, already connected: no password to type. It is for watching only;
clicks and keys in that window do nothing, so looking cannot disturb a task. If the sandbox is not running, or
computer tasks are set to your real PC, a line above the box says so instead.

**Each agent has a real browser of its own.** On a web step an agent can open a page the way a person sees it
(pages that build themselves with scripts included), use a site's own search box, pick from its menus, click
through its pages and go back. Each agent's browser is its own hidden Chrome (Edge when there is no Chrome)
with an empty profile, so **none of your sign-ins are in it** and two agents are never in each other's tabs. It
starts the first time an agent uses it and closes when the job ends; Stop ends it with the job. It goes only
where plain reading may go: the sites the job allows, never this PC or the home network, and a link that
leads off them is closed and the agent told. The agent is also told what it could not know by itself: that it
has opened this address before, that a site has failed twice in a row, and that a site which failed three
times is being left alone for a few minutes (it is then not loaded at all). A page that wants a sign-in or a
"prove you are a person" check is not got round: the agent is told to say so and use another source. To turn
the browser off, put `"browser": false` in `search.json`.

If the chat launcher has a model loaded, a yellow banner offers to unload it: the big chat models and a
swarm do not fit on the card together. The panel's server runs in the background with no window of its own
(`pythonw`), so there is no terminal to leave open or close by accident; it stays until you sign out, and
what it would have printed is in `logs\panel.log`.

## Persistent mode (jobs that take hours or days)

Added 2026-12-22. Under the box, click **Persistent** and
turn the switch on. Then describe the job and press Enter. From there nothing waits for you:

1. The foreman plans **one round** of work (a handful of steps the agents can finish and check).
2. The agents run it. There is no "Run this plan" to press.
3. What the round finished is copied into the job's own folder.
4. A **supervisor** rules on it: on track, off track, stuck or finished, with the order for the next round.
   The supervisor is the swarm's reviewer model where the swarm has one (otherwise the second-try model,
   otherwise the worker), asked with a fresh context: it sees the job as you worded it and what each round
   produced, not the foreman's reasoning.
5. The foreman plans the next round from that order and from what is already done. Later rounds can read every
   earlier round's files (the agents see them as `pc/earlier/round-01/...`, read only).

It ends when the supervisor rules the job finished, or when the time you gave it is up, and writes one report
into the conversation.

| In the menu | What it does |
|---|---|
| **Persistent mode** switch | On: the next message starts a persistent job. Off: the swarm works as before (plan, you press Run). |
| **How long ›** | Until the job is done, or 1 hour to 7 days. With a time, it keeps finding more to do until then, then reports. "for 6 hours" in your message works too, and wins over the menu. |
| **Start again after Windows restarts** | While a job runs, Windows starts the panel (no window) when you sign in and the job carries on from the round it was in. The start-up entry is removed when the job ends. |
| **Open the job folder** | `persistent\<date-time>\` (below). |

While it runs: a violet line above the box says until when, which round, how many steps have passed and what
the last check said, with **Job folder** and **Stop**. In the conversation each finished round is one line you
can open (its write-up, its plan, its files and step report) with the supervisor's ruling under it. **Anything
you type is added to the job**: it is answered at once by the panel (no model is taken from the agents) and
the foreman and supervisor read it from the next round on. Stop ends the job for good and reports what there
is. A new message afterwards, with Persistent still on, carries the same job on with the earlier rounds' files
in reach.

The job folder, `persistent\<date-time>\`:

| File | What it holds |
|---|---|
| `goal.md` | the job in your words, plus everything you added, marked as added |
| `plan.md` | every round's plan and what the supervisor said after it |
| `findings.md` | every round's write-up |
| `rounds\round-NN\<step>\` | the finished files of each round (the end products, not the steps they were built from) |
| `checks.log` | one line per supervisor ruling |
| `waiting.md` | things it would have asked you, and what it did instead |
| `report.md` | the final report |
| `state.json` | where it is, so it can carry on after a restart |

Each round is also an ordinary job under `jobs\` (named `<job>-rNN-<date>`), so the agents view, Files and the
step report work on it as on any job.

What it will not do unattended, and how it stops by itself:

- **Write access to a real folder is given only if you typed that folder's path** in the job or in a later
  message. Nobody reads a plan before it runs, so a plan that asks for more is sent back to the foreman.
  Read access is not limited this way.
- It ends by itself after 3 rounds in a row that finish nothing, after 3 plans in a row that cannot be used,
  when the supervisor cannot be read twice in a row on a job with no time limit, and after 100 rounds on a job
  with no time limit.
- If the model servers go away (a crash, a restart), it waits and starts the swarm again by itself, longer
  between tries each time, and reruns the round it was in. Steps that had passed are kept.
- One persistent job at a time, and while it runs you cannot start a new conversation or another job.
- **Computer use:** if the Computer use switch is on and the swarm that is running was started without it, the
  job starts the swarm again with it before its first round. Only one agent at a time can use the screen, so
  the foreman is told to give the other agents steps that do not need it.
- The foreman is told how many agents there are and to split each round into at least that many independent
  steps where the work allows, so agents are not left idle.
- **Talking to one of them:** start a line with "Supervisor:", "Foreman:" or "Workers:" and that one is told the
  line is for it (the supervisor says in its next ruling that it followed it; a line to the workers is written
  into their steps). A line addressed to nobody is for the whole team. Nobody answers you at once: the reply
  you get straight away is written by the panel, and the supervisor's response shows in its next ruling.
- When a job ends the swarm stays up (as after any job). Press **Stop swarm** to free the graphics card.

The supervisor looks in when a round ends, not every N minutes (a round is the unit of work here), and there
is no command-line way to start one yet.

Agents on steps with web or computer tools are also given a short "using the web well" / "using the computer
well" guide in their instructions (added the same day, `WEB_GUIDE` and `COMPUTER_GUIDE` in `hive.py`): a
search result is a lead until the page is read, search again with plainer words, leave a site that fails,
write the address beside each finding; for the computer, one small goal per task, say exactly what to report
back, plain reading first where that will do, and never send a failed task again unchanged.

### Talking while it is busy (Persistent off)

Since 2026-12-22 you can send while the foreman is still planning: what you add joins the same request, shows
under your first message, and the foreman plans again with both (nothing has run yet, so only its thinking time
is lost). While a job runs, the foreman is told how far it is (steps passed, in work, sent back), so "how is it
going?" is answered from the record. A running job's plan cannot be changed; what you add then becomes a
follow-up job.

## The swarms

| Swarm | What it is | Pick it when | You give up |
|---|---|---|---|
| **Inkling swarm** (recommended) | Inkling 2 Mini does the work, Gemma 4 12B reviews it. | Most jobs. It passed all 13 test tasks first try and finished the job about three times sooner than the others. | Takes most of the card, so no Blender render or game at the same time. |
| **Two-family ladder** (long unattended runs) | Inkling workers first. A step they fail twice gets a second try from Gemma 4 12B. Each model reviews the other. | Overnight runs or harder jobs, where you want as few steps as possible coming back to Claude. | 2 GB more GPU memory than the Inkling swarm, so 5 agents at most. |
| **Inkling only** (leaves room on the GPU) | Inkling 2 Mini workers and nothing else. | You want the fast worker and about 10 GB of GPU left for a Blender render, and the job's steps are checked by scripts. | No second model: review questions in a job are skipped (the report says so) and nothing gets a second try. |
| **Light swarm** (smallest) | Gemma 4 12B does the work, Nemotron Bolt E4B reviews it. | The GPU is busy with something big (a render, a game) and the job still needs a reviewer. | About three times slower than Inkling on the test job, and one step of 13 needed a second try. |

Custom swarm: pick the worker model, an optional second-try model and an optional reviewer. A model cannot
be its own second try or its own reviewer.

## What they cost (measured on an RTX 5090, 32 GB)

`measure.py` started every swarm at every agent count, read GPU memory and the servers' RAM, then had every
agent write about 300 tokens at once. A custom swarm's figures are each model's own measurement added up;
that sum was checked against the swarms measured whole (largest difference 0.1 GB).

| Swarm | Agents | GPU memory | RAM | Speed, all working | CPU | Loads in | Fits the card |
|---|---|---|---|---|---|---|---|
| Inkling swarm | 1 | 21.1 GB | 17.8 GB | 164 tokens/s | 9% | 6 s | Yes |
| Inkling swarm | 2 | 22.6 GB | 17.8 GB | 269 tokens/s | 10% | 5 s | Yes |
| Inkling swarm | 3 | 24.1 GB | 17.8 GB | 343 tokens/s | 11% | 5 s | Yes |
| Inkling swarm | 4 | 25.6 GB | 17.8 GB | 406 tokens/s | 10% | 5 s | Yes |
| Inkling swarm | 5 | 27.1 GB | 17.8 GB | 438 tokens/s | 10% | 5 s | Yes |
| Inkling swarm | 6 | 28.6 GB | 17.8 GB | 491 tokens/s | 12% | 5 s | Yes |
| Two-family ladder | 1 | 23.1 GB | 17.8 GB | 167 tokens/s | 9% | 5 s | Yes |
| Two-family ladder | 2 | 24.6 GB | 17.8 GB | 272 tokens/s | 10% | 5 s | Yes |
| Two-family ladder | 3 | 26.1 GB | 17.8 GB | 351 tokens/s | 10% | 5 s | Yes |
| Two-family ladder | 4 | 27.6 GB | 17.8 GB | 407 tokens/s | 10% | 5 s | Yes |
| Two-family ladder | 5 | 29.1 GB | 17.8 GB | 444 tokens/s | 10% | 5 s | Yes |
| Two-family ladder | 6 | 29.6 GB | 18.9 GB | 416 tokens/s | 9% | 5 s | No |
| Inkling only | 1 | 12.1 GB | 10.7 GB | 166 tokens/s | 8% | 5 s | Yes |
| Inkling only | 2 | 13.6 GB | 10.7 GB | 270 tokens/s | 10% | 5 s | Yes |
| Inkling only | 3 | 15.1 GB | 10.7 GB | 336 tokens/s | 10% | 5 s | Yes |
| Inkling only | 4 | 16.6 GB | 10.7 GB | 387 tokens/s | 10% | 5 s | Yes |
| Inkling only | 5 | 18.1 GB | 10.7 GB | 436 tokens/s | 10% | 5 s | Yes |
| Inkling only | 6 | 19.6 GB | 10.7 GB | 479 tokens/s | 10% | 5 s | Yes |
| Light swarm | 1 | 12.3 GB | 10.7 GB | 148 tokens/s | 8% | 4 s | Yes |
| Light swarm | 2 | 13.3 GB | 10.7 GB | 275 tokens/s | 12% | 4 s | Yes |
| Light swarm | 3 | 14.2 GB | 10.7 GB | 378 tokens/s | 12% | 4 s | Yes |
| Light swarm | 4 | 15.2 GB | 10.7 GB | 465 tokens/s | 12% | 4 s | Yes |
| Light swarm | 5 | 16.2 GB | 10.7 GB | 554 tokens/s | 11% | 4 s | Yes |
| Light swarm | 6 | 17.2 GB | 10.7 GB | 608 tokens/s | 12% | 4 s | Yes |

Each model on its own (what a custom swarm is added up from), at 1 and at 6 agents:

| Model | GPU memory, 1 agent | GPU memory, 6 agents | Speed, 6 working |
|---|---|---|---|
| Gemma 4 12B | 8.1 GB | 12.9 GB | 624 tokens/s |
| Qwen3.5 9B | 6.4 GB | 11.7 GB | 875 tokens/s |
| Nemotron 3.5 Bolt E4B | 4.0 GB | 5.4 GB | 915 tokens/s |
| Inkling 2 Mini (3.5-bit) | 12.1 GB | 19.6 GB | 474 tokens/s |

Measured 2026-12-20 18:45. To measure your own card run `python -I hive\measure.py`, then
`python -I hive\measure.py models` (about 12 minutes, GPU must be free); the panel uses your numbers from then on.

GPU memory is what the swarm adds on top of what is already in use (the desktop alone was 1.5 to 2.2 GB).
The panel compares it with what is free at that moment and keeps 1.5 GB spare. "No" under Fits means it ran
past the card into shared memory when measured, which makes every agent crawl; those are refused.

## The models

Chosen from X posts (November and December 2026) on small models for local agents, then tested here. The
test decided, not the posts.

| Model | Published by | File | Used as | The 13-step test job as the only worker |
|---|---|---|---|---|
| Inkling 2 Mini (3.5-bit) | Thinking Machines (ISTA-DASLab GSQ-RCO IQ3_S) | 10.6 GB | worker in Inkling only; worker in Inkling swarm; worker in Two-family ladder | 13 of 13 passed, 13 first try, 43 s, 34,627 tokens |
| Gemma 4 12B | Google (official QAT Q4_0) | 6.5 GB | judge in Inkling swarm; judge in Two-family ladder; second in Two-family ladder; worker in Light swarm | 13 of 13 passed, 12 first try, 134 s, 65,574 tokens |
| Qwen3.5 9B | Alibaba Qwen (unsloth Q4_K_M) | 5.3 GB | custom swarms only | 12 of 13 passed, 12 first try, 138 s, 95,113 tokens; not finished: `code-parse_duration` (budget: 3 attempts used on every rung) |
| Nemotron 3.5 Bolt E4B | NVIDIA (official Q4_K_M) | 5.8 GB | judge in Light swarm | 12 of 13 passed, 12 first try, 189 s, 84,942 tokens; not finished: `blender-table` (stall: the same failure came back twice) |

All four with their vision files take 30.7 GB in the models folder. `setup\install.ps1` downloads them and keeps
a file only if it matches its pinned SHA-256.

## What a job can reach

| Thing | How | Limits |
|---|---|---|
| Its own workspace | always | each agent can only write inside its own step's folder |
| Folders on this PC | the job names them (`"folders"`), read or write per folder; agents see them as `pc/<name>/` | The original of every file an agent changes is kept and new files are noted; `hive.py undo <job>` puts it all back, and the Report prints that command. Write access to a whole drive, Windows, Program Files, `.claude` or `.ssh` is refused before the job starts |
| Web pages | `fetch_url`, on the sites the job lists, or any site when the job switches the open web on | plain text only; cannot log in; private network addresses are blocked |
| A real browser | `browser_open`, `browser_read`, `browser_click`, `browser_type`, `browser_scroll`, `browser_back`, `browser_find`; the foreman gives them to every web step | Same sites as web pages; private network addresses are blocked, before an open and after every action. One hidden browser for each agent, empty profile, no sign-ins. One result carries about 4,500 characters of the page and 40 of its links and boxes. Sign-in pages and "prove you are a person" checks are not worked around |
| Web search | `web_search` | Needs a search key: put `{"brave_key": "..."}` in `hive\search.json` (Brave Search has a free tier; not tested here, no key). Without one it searches Wikipedia only and says so. The usual search sites answer automated requests with a "prove you are human" page, which was not worked around |
| Blender | `blender_run` runs a script headless | scripts that import `os`, `subprocess`, `socket` and similar, or call `open`, `eval`, `exec`, are refused |
| A real screen (NOCA) | `use_computer`, when the job has `"computer"` and the swarm was started with Computer use ticked | see "Computer use" below |
| A second model's opinion | `"review"` question on a step, with `"review_files"` for the source to judge against | only after the scripted check passes; never the model that did the work |

## Computer use (NOCA)

A job whose steps use `use_computer` hands a task to NOCA (the `noca` folder, a separate install: `noca\SETUP-NOCA.md`): an agent that drives a real
screen, on NOCA's sandbox desktop or on this PC. The swarm must be started with **Computer use** ticked
(`--vision`), so the model can be shown screenshots.

    "computer": {"where": "sandbox", "tools": ["browser"], "minutes": 10}

| Setting | Meaning |
|---|---|
| `where: "sandbox"` | NOCA's separate Linux desktop with none of your logins. What the foreman uses. |
| `where: "real-pc"` | This PC. Only in jobs written on purpose by Claude or you; the foreman never picks it. |
| `tools` | `browser` (on this PC that is NOCA's own Chromium, none of your logins), `terminal` (on this PC: PowerShell as you), `desktop` (on this PC: your real mouse and keyboard). Default is browser only. |
| `minutes` | time limit for one computer task |

How it works: NOCA normally plans with the big chat models, which do not fit on the card beside a swarm.
While a job uses the computer, `noca_bridge.py` points NOCA's one model link at the swarm's own worker model
instead, and drops that link when the job ends (the chat launcher puts its own back the next time it starts).
Nothing in `noca` is edited. One screen, so one computer task at a time, whatever the agent count.

Measured on 2026-12-20 with Inkling 2 Mini (3.5-bit) as NOCA's model:

| Test job | Result |
|---|---|
| `computer-test-sandbox`: read a web page through the sandbox browser | passed first try; the whole job took 120 s, the computer task about 105 s |
| `computer-test-realpc-browser`: the same through NOCA's own browser on this PC | passed, but slowly: the first computer task ran out its 8 minutes with no answer, the second took 281 s. On this PC NOCA looks at both 4K screens on every step |
| `computer-test-realpc-terminal`: run `hostname` in a terminal on this PC | passed first try, 80 s |
| `desktop` on this PC (real mouse and keyboard) | **not run, on purpose.** Do the first one yourself, watching it |

Each check compares the answer with the truth fetched by the check itself (the live page, this PC's name).

Two things found and fixed in the bridge while testing: NOCA's own "conclusion" is often only a summary
("the text was captured"), so the bridge also returns the agent's step reports, which hold the content; and
on this PC NOCA v0.0.1 opens its Chromium 1.5 times too big (it passes raw pixels on a display scaled to
150%), so during a real-PC task the bridge fits that window to the main monitor.

Do not use the chat launcher's computer control and a swarm's at the same time: they share NOCA.

## How Claude uses it

Claude writes a job folder, starts a swarm, runs the job in the background and keeps working. At the end it
reads `run\REPORT.md` and `run\ESCALATED.md`. Only escalated steps cost Claude tokens. A job Claude writes
has checks made for the task, which is stronger than the foreman's general check.

Run these from the lab folder:

    python -I hive\hive.py validate hive\jobs\<name>      contract errors, before any model runs
    python -I hive\servers.py up inkling 4 [--vision]            start a swarm (or use the panel)
    python -I hive\hive.py run hive\jobs\<name>            run or resume; exit 0 = join rule met
    python -I hive\hive.py run hive\jobs\<name> --retry-escalated
    python -I hive\hive.py undo hive\jobs\<name>           put back every real file the run changed
    python -I hive\foreman.py "plain words"                       the foreman, from a terminal
    python -I hive\foreman.py debrief hive\jobs\<name>      write (or rewrite) a job's response
    python -I hive\servers.py down

A job started this way shows up in the panel by itself while it runs.

Worth it when the work is many similar steps a script can check: a card per source file, records out of
documents, one function per spec with tests, Blender props whose geometry can be measured. Not for one hard
judgment call. Local models are extra output on top of Claude's own work, never a reason to wait.

### What a job is

A folder under `jobs\` with `job.json`, `inputs\` (agents can read it) and `checks\` (agents cannot see it).
`jobs\selftest` is the smallest example and `jobs\acceptance` uses most features.

    {
      "name": "...", "goal": "...", "constraints": ["..."], "done_when": ["..."],
      "join": "all",                       all = every step must pass; quorum:N; settled = report what passed
      "folders": [{"name": "site", "path": "C:\\path", "access": "read"}],     real folders on this PC
      "net": {"allow": ["en.wikipedia.org"]},                                   or ["*"] for the open web
      "computer": {"where": "sandbox", "tools": ["browser"], "minutes": 10},    only for use_computer
      "budget": {"max_attempts": 3, "max_minutes": 600, "max_turns": 24, "max_tokens_per_turn": 6000},
      "nodes": [
        {"id": "card-{{item.id}}", "title": "Map {{item.rel}}",
         "foreach": "inputs/files.jsonl",          one step per line of the file
         "needs": ["other-step"],                  their finished output appears read-only in deps/
         "prompt": "what to do, in plain words",
         "outputs": ["card.json"],
         "tools": ["list_files", "read_file", "write_file", "read_deps", "fetch_url", "web_search", "blender_run", "use_computer"],
                                                   (and the seven browser_ tools; a step with any of them needs browser_open)
         "check": {"cmd": ["{python}", "-I", "checks/check_card.py", "{work}", "{item}"]},
         "review": "one narrow question for a second model",
         "review_files": ["pc/site/{{item.rel}}"]}
      ]
    }

The check is required: a step without one is rejected before any model runs. It gets the step's folder,
exits 0 for a pass, and prints `EXPECTED ..., SAW ...` lines for a fail; those lines are what the agent is
given to fix.

### The article's three layers, in code

From "Harness, Loop and Graph" (@0xjmori). Each rule is code, not a line in a prompt.

| Layer | What the code does |
|---|---|
| Harness | Every step gets a written contract. Agents have a few narrow tools and their own folder. State, traces and the report are files. |
| Loop | Act, run the scripted check, hand back expected-versus-saw, try again. Three exits: the check passes; the budget runs out; or the same failure comes back twice, which stops the retrying. |
| Graph | Independent steps run in parallel. Passed output is frozen and is what later steps see. A step the first model cannot finish goes to the second model. What still fails is sent back with the evidence, and steps that depended on it are marked blocked. |

## Test results

All run on 2026-12-20 on the PC this was built on. The run folders that hold the evidence are the author's and
are not in this repository. `setup\check.py` repeats the ones that need no GPU, and `SETUP.md` ("Prove it
runs") is the first live run on your own PC.

**The real one: a code-map job.** A checked card for every source file in eight of the author's own projects
(161 files, 1.6 MB of code, read-only), reviewed by the second model against the source, then an overview per
project. Two-family ladder, 4 agents.

| | |
|---|---|
| Steps passed | 169 of 169 (168 on the first attempt), nothing sent back for Claude |
| Time | 58.5 minutes unattended |
| Local tokens | 1,149,052 (no Claude tokens for the work itself) |
| The loop at work | the scripted check sent work back 82 times and the reviewing model 9 times; every one was fixed by the agent before the step ended |
| Output | 8 code maps, 91 KB in all (the job and its output are not in this repository) |
| Checked by eye | three cards compared with their source: accurate, nothing invented |

| Check | Result |
|---|---|
| 13-step acceptance job, each model as the only worker | see "The models" |
| Acceptance job on the Two-family ladder, 4 agents (`run-ladder`) | 13 of 13 first try, 40 s |
| The whole panel through a headless browser with real clicks and keys (`tests\test_panel_ui.mjs`): swarm setup and a too-big pick refused, custom swarm built, started and stopped, a message sent with Enter, the plan / progress line / written response arriving in the one conversation, a follow-up answered from memory, the files view, a ready-made job getting its own response, agent cards and Orchestrator box, a step's thinking, Report, Stop | 41 of 41 checks pass |
| The same conversation by hand in Chrome on this PC | asked for a one-line description of each of the 8 projects from their write-ups: 9 steps planned (8 in parallel), 9 of 9 passed, formatted response in 2 minutes; a follow-up question answered from memory in about 30 s; "open the limericks file" opened it |
| Offline voice service (`tests\test_voice.py`): starts with Hugging Face offline mode forced, loads the model from disk, a 5 s and a 26 s recording in wav and in the browser's webm format, speed, a wrong pass token, a foreign Host header, and junk instead of audio | 12 of 12. Both recordings heard word for word ("OK" for "okay"); 5 s in 0.8 s, 26 s in 1.9 s on the CPU; junk gets a plain error and the service stays up |
| Speak in the real page with a fake microphone (`tests\test_voice_ui.mjs`) | 6 of 6: words appear while recording, the exact sentence after Stop in 0.9 s, the recording went only to this panel, the browser's online recognition was not used |
| What "open it" may open (`tests\test_open_rules.py`) | 12 of 12: documents and pictures open; `.py`, `.bat`, `.exe` and unknown types are shown in their folder, not run; anything outside the conversation's folders is refused |
| Claude against the swarm on the same work (five of the code-map files Claude had not seen the swarm's cards for, same check script) | Claude: 5 of 5 passed on the first check, 49 s. Swarm on those five: all passed, 4 of 5 after one correction, 88 s of model time, 29,627 local tokens. Scaled to all 161 files Claude would take about 32 minutes against the swarm's 58.5, and would spend about 415,000 Claude tokens just reading the source; the swarm spent none |
| Foreman on three other casual requests (plan only) | a 38-step digest of a scripts folder, a Desktop cheat sheet, a 5-step web research plan: each understood correctly; 1.5 to 5 minutes to plan while the GPU was busy |
| Real files (`tests\test_real_files.py`): read-only and read-write folders, a folder not named, `..`, a drive letter, a link pointing outside, system and credential folders, undo; then a live agent editing a real file and undo | 17 checks pass, plus the 3 live ones with a swarm up; undo restored the file byte for byte |
| Power cut in the middle of a job (runner and model servers killed without cleanup) | Start worked without pressing Stop; 4 finished steps were not redone; 13 of 13 |
| Leftover or blanked state files (`tests\test_power_loss.py`) | 9 of 9 |
| Second-model review (`tests\test_review.py`): each model shown the other's work with two invented facts, and a faithful version | both caught both and passed the faithful one |
| The acceptance checks themselves (`checks\reference.py`) | 13 of 13 fail a wrong answer and pass a right one |
| Custom swarm cost = sum of models measured alone (`measure.py verify`) | largest difference from the swarms measured whole: 0.1 GB |
| Persistent mode with scripted models (`tests\test_persistent.py`, `tests\test_persist_ui.mjs`), 2026-12-22, on the original PC and again in this copy | 115 of 115 and 44 of 44 |
| Persistent mode on the real swarm, 2026-12-22, original PC (Inkling swarm, 2 agents, Gemma 4 12B supervising) | a seven-moon reference table: 4 rounds, 14 of 14 steps, ended by itself in 7.2 minutes with a report. A two-page job with computer use and a line typed to the supervisor mid-job: 2 rounds, 6 of 6, 3.5 minutes; the supervisor held the job open until the line was followed. One job of two sites through the computer failed and was stopped (NOCA's planner rejected its own plan; the bridge now sends such a task again) |
| **This copy, as published, on real models**, 2026-12-22 (run from the repository's own folder, with the wording "the user" in every instruction) | `jobs\selftest` on one worker: `order` passed first try, `vault` escalated as designed, join rule met, 17 s. A Persistent job through the panel (largest moon of Mars, Jupiter and Saturn, one planet per round, 2 agents): 3 rounds, 9 of 9 steps, supervisor ruled on track twice then finished, ended by itself in 5.4 minutes with the report and `moons.md` |
| Talking while it is busy (`tests\test_talk.py`), the computer bridge's retries (`tests\test_computer_retry.py`) | 13 of 13, 11 of 11 (scripted) |
| Attach a file, Copy, Watch the computer (`tests\test_extras.py`, `tests\test_extras_ui.mjs`), 2026-12-22, in this copy | 27 of 27 and 23 of 23 (no model; nothing real is opened) |
| **An attached file on real models, in this copy**, 2026-12-22 (Inkling swarm, 2 agents) | a text order file attached to "write order.json with the number, the date and the total": the foreman gave the agents the attachment folder read-only by itself, 2 of 2 steps passed in 32 s, number, date and total were right. Its one-line summary described the order rather than the delivery note it was asked about |
| The agents' browser (`tests\test_browser_tools.py`), 2026-12-22, in this copy: a real hidden browser against a made-up site on the PC, and a whole job with a scripted model | 51 of 51 |
| The agents' browser on real models, 2026-12-22 (Inkling swarm, 2 agents; run on the PC this was built on, before the port) | Three quotes from a page that shows none of them as plain text (plain reading got 111 characters): right, first attempt, 12 seconds. Two agents at once each choosing an author and a tag from menus and pressing Search: both right, 31 seconds for the three steps. No browser left running after either |
| A plan cannot ask the checker for words a good output would not hold (`tests\test_plan_mentions.py`), 2026-12-22 | 6 of 6. Before the fix every one of 6 real plans had such an entry and the first browser job failed on one; after it, none of 6 |
| Computer use through NOCA | see "Computer use" |
| Panel refuses other websites | no token: 403; foreign Host header: 403; token with foreign Origin: 403 |
| Model files | 8 of 8 match the SHA-256 from Hugging Face; GGUF safety scan clean |

## After a power cut or a crash

Open **Agent Swarm**, press **Plan it** or **Start swarm**: leftover state from before the cut is recognised
(its servers are gone) and cleared by itself. Pick the job and press **Run job**: finished steps are kept.
State files are written to a temporary name and swapped in, so a cut cannot leave them blank. Tested on
2026-12-20, the day a power-off interrupted this build.

## Files

| Path | What it is |
|---|---|
| `Agent Swarm.cmd`, Desktop shortcut `Agent Swarm` | starts the panel and opens it |
| `panel.py`, `panel.html` | the panel (port 9494) |
| `conversation.json`, `conversations\` | the current conversation, and earlier ones |
| `hive.py` | the job runner: contract, loop, graph, report, undo |
| `foreman.py`, `foreman_check.py` | plain words to a plan or a direct answer, the written response after a job (`run\RESPONSE.md`), and the general check its jobs use |
| `servers.py`, `lineups.json`, `custom.json` | starts and stops the swarm's model servers (ports 9401 to 9404); the swarms; your custom pick |
| `paths.py` | finds the lab folder and the models folder (`local.json` in the lab folder), so nothing has a fixed path |
| `noca_bridge.py` | points NOCA at the swarm's model and runs computer tasks |
| `voice\` | offline speech-to-text for Speak: `voice_server.py` (127.0.0.1:9495, started by the panel, stops with it), its own Python environment `venv\` (faster-whisper 1.2.1, built by the installer from `requirements.txt`), `test-audio\`. The model is `Systran__faster-whisper-small.en` in the models folder, hash-checked like the others |
| `measure.py`, `measured.json` | the measurement and its results |
| `setup\` | the icon, and `make-shortcut.ps1`, which puts the shortcut on the Desktop. The model download with its hash check is `setup\fetch_models.py` in the lab folder |
| `jobs\<name>\` | jobs; `run\` inside each holds state, each step's files, traces, `REPORT.md`, `ESCALATED.md`, `backup\` |
| `persist.py`, `persistent\<date-time>\` | Persistent mode: the round loop, the supervisor, the job folder; and the job folders it writes |
| `tests\` | `test_power_loss.py`, `test_real_files.py`, `test_review.py`, `test_open_rules.py`, `test_voice.py`, `test_panel_ui.mjs`, `test_voice_ui.mjs`; for Persistent mode `test_persistent.py`, `test_persist_ui.mjs` (with `persist_fake.py` and `persist_panel.py`: scripted models and the real panel on port 9496, which starts nothing real), `test_talk.py`, `test_computer_retry.py`; `test_extras.py` and `test_extras_ui.mjs` for attach, Copy and Watch the computer |
| `attachments\<date>-<number>\` | files attached to a message |
| `browser.py`, `webmemory.py` | the agents' browser engine and what it remembers about the pages opened in one attempt (the same two files the Local Models app uses; only the private browser is used here). The swarm's own part (the tools, where a browser may go, one for each agent) is in `hive.py` |
| `search.json` | optional: your web search key; `"browser": false` turns the agents' browser off |

## Not checked yet, and known limits

- **Persistent mode beyond minutes.** The longest real persistent job ran 7.2 minutes. Hours, a real Windows
  restart mid-job, a time-limited job on real models, and more than 2 agents have not been run.
- **Watch the computer has not opened a real sandbox desktop.** Its refusals and the address it opens are
  tested; NOCA was not running when it was built. Paste and drop use the same code as the + button, which is
  tested; they were not driven themselves.
- **`tests\test_panel_ui.mjs` was not run in this copy** after the 2026-12-22 changes: it drives the panel on
  port 9494 and starts a real swarm, and was last run (41 of 41) on the original PC.
- **The agents' browser.** Checked: a made-up site, and two real jobs on one practice site. Not checked: a long
  research job on the open web with it; a search engine through it (the usual ones may show a "prove you are a
  person" page, which is not got round); 3 or 4 agents each with a browser open; a persistent job using it;
  Edge standing in for Chrome. A job that is stopped leaves each agent's browser profile (a few tens of MB) in
  its `run\browser` folder until the job is carried on or its folder is removed.
- **Your own signed-in browser is not offered to the agents.** It is one browser, so several agents would be in
  each other's tabs, and it would put your accounts in the hands of unattended models. Not built.
- **A run of many hours.** The longest real run was 58.5 minutes. Resume, the stall exit, budgets and
  escalation each passed their own test, but 10 to 20 hours has not been done.
- **The second model rescuing a step.** The ladder climbed in the self-test, but no real step has failed on
  Inkling and then passed on Gemma: Inkling finished everything, with the checks' help.
- **The foreman is the swarm's own model.** It planned every request it was given, sometimes needing a second
  round. A bigger planner (Qwen 4 35B) would plan better but fills the card, so the swarm would have to stop
  while it thinks. The panel's server has that path (`plan_with_big_model` in `panel.py`: stop the swarm, plan
  with the chat launcher's Qwen 4, start the swarm again), but the page has no control for it and it has not
  been run in this copy. Its jobs get a mechanical check plus a second-model review, which is
  weaker than a job Claude writes with checks made for the task.
- **The written response is the small model's.** Its descriptions have been accurate; its judgments are
  weaker (asked which two projects looked most finished, it reasoned from the write-ups' wording, not from
  the projects). Treat conclusions as a first draft and the facts line and files as the record.
- **Memory is the last six turns**, each up to about 6,000 characters of what was said and answered, plus
  where each job's files are. Earlier turns are forgotten; it does not re-read old files unless a new job
  is given the folder.
- **Sending a message while agents work** plans it alongside, but the new plan can only be run when the
  current job has ended (or been stopped). It does not steer agents that are already running.
- **Speak has been tested with a synthetic voice only.** The recordings in `voice\test-audio` were spoken by
  Windows' built-in voice and fed to the page through a fake microphone; they came back word for word. A
  real person talking fast, with background noise, will do worse than that. English only (`small.en`).
- **Web search** has no key, so it searches Wikipedia only. The Brave path is written but untested.
- **Shortcuts (`.lnk`) and other binary files** cannot be read by agents; they see text files.
- **Pictures.** Agents have no image tool of their own; vision is used only by NOCA.
- **Computer use on this PC** is slow and one of two browser tasks timed out; the `desktop` tool there was
  not run at all. Treat it as working but rough.
- **Clicking in the real window.** The panel was driven in a headless Edge and looked at in Chrome on this
  PC, both by Claude. The Desktop shortcut was checked: it starts the panel and opens the window.
