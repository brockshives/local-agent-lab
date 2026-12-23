# Setting the lab up on a PC

Written for Claude Code to follow with the PC's owner watching, and readable by a person doing it by hand.
Work from the lab folder (the folder this file is in). Commands are PowerShell.

## The contract

- **Goal:** the owner double-clicks **Agent Swarm** and **AI Models** on the Desktop and both work.
- **Constraints:** nothing is installed system-wide by the lab itself; everything listens on 127.0.0.1 only;
  nothing starts with Windows; no model file is used unless its SHA-256 matches `setup\models.lock.json`.
- **Done when**, each with output you can show:
  1. `setup\install.ps1` ends with `Installed and checked.` and `setup\check.py` prints `RESULT: PASS`.
  2. The live proof below passes with the GPU free (a model really answers).
  3. The owner has opened both shortcuts once.

## Before you start: ask the owner

Ask these once, together, then carry on. Do not start an 80 GB download without the first answer.

1. **Which profiles?** Default is `swarm,chat` (81 GB). `swarm` alone is 31 GB. `uncensored` (70 GB more)
   installs three chat models with refusals removed by third parties; only add it if the owner asks for it by
   name. `coding` adds the OpenCode coding workers.
2. **Where do the model files go?** Default is `models\` in the lab folder. A different drive is fine
   (`-ModelsDir E:\models`). No spaces in the path, and not inside OneDrive.
3. **Is the GPU free right now?** Installing does not need it. The live proof does, and takes about 12 GB.

## Step 1: check the PC

    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
    python --version
    git --version
    node --version
    opencode --version

| Missing | Install (ask first, each is a normal installer) |
|---|---|
| Python 3.11+ (tested with 3.13) | `winget install Python.Python.3.13`, then open a new terminal |
| Git | `winget install Git.Git` |
| Node.js (only for the chat models) | `winget install OpenJS.NodeJS.LTS` |
| OpenCode (only for the chat models; tested with 1.18.21) | `npm install -g opencode-ai@1.18.21` |
| NVIDIA driver | from nvidia.com or the NVIDIA app. The llama.cpp build is the CUDA 13.5 one and needs a recent driver |

The lab folder must have no spaces in its path. If it does, or it is inside OneDrive, move it first.

## Step 2: install

    powershell -ExecutionPolicy Bypass -File setup\install.ps1 -Profiles swarm,chat

Add `-ModelsDir <folder>` if the owner chose one. The script prints nine numbered steps. It is safe to run
again at any point: finished downloads are kept and a partial one carries on. The download is the long part
(81 GB for the default profiles); run the installer in the background and report progress from its output.

What each step leaves behind:

| Step | Result |
|---|---|
| 1 | Stops with a list if something from Step 1 above is missing |
| 2 | `local.json`: where the models folder is, and Blender's path if Blender was found |
| 3 | `llama.cpp\` and `llama-swap\`, unpacked from archives that matched `setup\tools.lock.json` |
| 4 | Model files, each `OK ... sha256 matches`. A `FAIL` line says what was expected and what was seen |
| 5 | `gguf_check_report.json`: a read-only scan of every model file. It must flag nothing |
| 6 | `hive\voice\venv`: offline speech-to-text for the swarm's Speak button (CPU only) |
| 7 | `config.yaml` (what llama-swap serves), the local models added to OpenCode's config, `launchers\bat\` |
| 8 | Desktop shortcuts: Agent Swarm, AI Models, one per installed chat model |
| 9 | `setup\check.py`: everything that can be checked without loading a model |

Step 7 changes one file outside the lab: `%USERPROFILE%\.config\opencode\opencode.json`. It adds the `local`
provider and the launchers' chat agents, leaves every other key alone, and saves the previous file next to it
as `opencode.json.bak-<time>`. Tell the owner before it runs if they already use OpenCode.

If a step fails, read its `EXPECTED ... SAW ...` line, fix that one thing and run the installer again. Do not
edit a check to make it pass. The same failure twice means stop and tell the owner what you saw.

## Step 3: prove it runs (needs the GPU, about five minutes)

Close anything heavy on the GPU first (a game, a render, another model). Then:

    python -I hive\servers.py plan lean 1          # what it will take: about 12 GB
    python -I hive\servers.py up lean 1            # one Inkling worker
    python -I hive\hive.py run hive\jobs\selftest  # two steps, under a minute on the PC this was built on
    python -I hive\servers.py down

Expected: `hive\jobs\selftest\run\REPORT.md` shows step `order` passed and step `vault` escalated (it asks
for a code that is not in the material, to prove the runner gives up instead of inventing one or retrying for
ever). That is the pass condition: one passed, one escalated with the reason.

Then the full acceptance job: 13 mixed steps, 40 seconds with four agents on the PC this was built on. Two of
the steps build Blender scenes and come back unfinished on a PC without Blender; the other 11 do not need it.

    python -I hive\servers.py up inkling 4         # about 26 GB; on a smaller card: up light 2
    python -I hive\hive.py run hive\jobs\acceptance
    python -I hive\servers.py down

For the chat models: double-click **AI Models**, leave everything at its default, press Start, ask a question.
The first answer takes 10 to 30 seconds while the model loads.

Report to the owner what passed with the output, and what did not.

## Smaller cards

Everything was measured on an RTX 5090 (32 GB). Nothing here has run on a smaller card, so treat this
section as a starting point and measure.

- `setup\check.py` prints which swarm lineups should fit your card, from the measured memory figures.
  Roughly: **Light swarm** (Gemma 4 12B + Nemotron Bolt) is 12 to 17 GB; **Inkling only** is 12 to 20 GB;
  **Inkling swarm** is 21 to 29 GB. The panel refuses a pick that does not fit what is free at that moment.
- Memory figures carry over between cards (they depend on the model and the context size). Speeds do not.
  `python -I hive\measure.py` then `python -I hive\measure.py models` measures your card (about 12 minutes,
  GPU free) and the panel uses your numbers from then on.
- Chat models: below 30 GB of GPU memory the installer writes every chat window as 32,768 tokens and leaves
  out the long-document entries. Inkling 2 Mini then needs about 18 GB. Qwen 4 35B needs about 25 GB for
  itself; on a 24 GB card it will spill into system RAM and crawl. Options: use Inkling as the main chat
  model, or lower `-ngl` for Qwen 4 in `config.template.yaml` and accept the speed. After any change run
  `python -I setup\render_config.py`, restart llama-swap, and run `python -I tuning\verify.py <model>` to see
  what is really loaded.

## Optional pieces

- **Computer control (NOCA):** `noca\SETUP-NOCA.md`. Two WSL distros and about an hour. Not needed for chat
  or the swarm.
- **Web search for swarm agents:** put `{"brave_key": "..."}` in `hive\search.json`. Without it they search
  Wikipedia only. This path was written and never run with a real key.
- **Browser chat page (Open WebUI):** with Docker Desktop running,
  `docker run -d --name open-webui -p 127.0.0.1:3210:8080 -e OPENAI_API_BASE_URL=http://host.docker.internal:9292/v1 -e OPENAI_API_KEY=none -v open-webui:/app/backend/data ghcr.io/open-webui/open-webui:v0.14.0`,
  then `http://127.0.0.1:3210`. The first account created is the admin. This command is the standard one for
  that image and was not re-run for this guide.
- **Claude Code hands tasks to the coding workers:** with the `coding` profile,
  `claude mcp add local-models --scope user -- node <lab>/bridge/server.mjs`. See `swarm\README.md`.

## How Claude Code uses the swarm afterwards

When a task is many similar steps a script can check (a summary per file, records out of documents, one
function per spec with tests), write a job folder under `hive\jobs\`, then:

    python -I hive\hive.py validate hive\jobs\<name>
    python -I hive\servers.py up inkling 4
    python -I hive\hive.py run hive\jobs\<name>        # in the background; keep working
    python -I hive\servers.py down

Read `run\REPORT.md` and `run\ESCALATED.md` at the end. The job format is in `hive\README.md`. The swarm is
extra output on top of your own work, never a reason to wait, and not for a single hard judgment call.
