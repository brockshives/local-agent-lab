# Local coding workers (optional: the `coding` profile)

Four local coding workers sharing one loaded model, managed by Claude. Claude writes the tickets and the tests,
the workers write the code, Claude runs the tests and reviews the diff. This is the older, simpler sibling of
the Agent Swarm in `hive\`: workers here are OpenCode sessions with file tools, with no scripted check loop.
Built and tested 2026-12-14 on an RTX 5090.

Install it with `setup\install.ps1 -Profiles swarm,chat,coding`.

## Pieces

| Piece | What it is |
|---|---|
| `swarm-inkling` | An entry in the lab's `config.yaml`: Inkling 2 Mini (UD-Q4_K_M, from the `chat` profile) plus the harness-hub OpenCode adapter. 4 workers, 40K context each. 26 GB of GPU memory and 257 tokens/s across four workers on the test PC. |
| OpenCode agent `worker` | Added to `%USERPROFILE%\.config\opencode\opencode.json` by the installer. Can read and edit files in its own folder. No shell, no web, nothing outside its folder. |
| `dispatch.mjs` | Runs up to four workers at once from a list of jobs. |
| `tap.mjs` | Live viewer: `node swarm\tap.mjs`, then `http://127.0.0.1:9393/`. One panel per worker with its thinking, the code it is writing and its answers, plus GPU load. Run the dispatcher with `tap/swarm-inkling` to see the workers. |
| `testkit\` | The acceptance test used to choose the setup: 9 tickets, hidden tests, reference solutions, `kit.mjs`. |
| `..\bridge\server.mjs` | A small MCP server so Claude Code can hand text-only tasks to the workers: `claude mcp add local-models --scope user -- node <lab>/bridge/server.mjs`. Tools `list_local_models`, `delegate`, `delegate_batch`. `node bridge\test-client.mjs` tests it. |

Only one llama-swap model is loaded at a time, so the workers and a chat model cannot be used in the same minute,
and neither fits on the card beside an Agent Swarm.

## Run a batch of jobs

1. Start the model endpoint if it is not running: `start-local-models.cmd` in the lab folder.
2. Give each job its own folder (a git worktree per job works well) with a `TICKET.md` that says exactly what to build.
3. Write `jobs.json`:
   ```json
   [
     { "name": "pricing", "dir": "C:\\work\\site-pricing", "prompt": "Read TICKET.md in this folder and complete it exactly. Work only inside this folder." },
     { "name": "contact", "dir": "C:\\work\\site-contact", "prompt": "Read TICKET.md in this folder and complete it exactly. Work only inside this folder." }
   ]
   ```
4. `node swarm\dispatch.mjs swarm-inkling jobs.json`
5. Run the tests yourself and read the diffs. Workers cannot run anything, so nothing they write is checked until you check it.

## What makes a ticket work

- One job per worker, touching its own files, small enough to hold in 40K tokens of context.
- Exact file names, function signatures, rules and one worked example.
- "You cannot run commands. Check your work by reading it against every rule."
- Acceptance tests kept outside the worker's folder.
- Tasks that invite checking arithmetic or geometry in its head make the model think for tens of thousands of
  tokens without writing a file. Ask for a small, concrete output and stop a worker that spins.

## Re-run the acceptance test

```
node swarm\testkit\kit.mjs verify
node swarm\testkit\kit.mjs run swarm-inkling mylabel t1,t2,t3,t4
node swarm\testkit\kit.mjs run swarm-inkling mylabel t5,t6,t7,t8
```

Results land in `swarm\runs\<label>\`. On the test PC `swarm-inkling` passed 8 of 8 tickets twice (160 of 160
hidden checks), six to ten minutes of wall time for the eight.

## Known limits

- OpenCode workers must share one `opencode serve` process (separate processes lock its database), and must be
  started with stdin closed. `dispatch.mjs` and `kit.mjs` both do this.
- llama-swap reads `config.yaml` only at start. Restarting it unloads the running model.
- Tested on small, well-specified web tickets. Not tested on a large existing codebase or on jobs lasting hours.
- A second worker model that was tried (a small Qwen 4 35B build) is not in this repository: half of its
  files are not published on their own, and it spent most of its token budget thinking.
- Not re-run since the paths were made portable.
