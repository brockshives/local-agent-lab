# Local agent lab

Two things for a Windows PC with a big NVIDIA card, both running entirely on that PC:

| Shortcut | What it is |
|---|---|
| **Agent Swarm** | One to six small local models working through a job at the same time. Every step has a script that checks it; a failed step gets "expected this, saw that" and tries again; what still fails comes back to you with the evidence. You type what you want in one chat window, a foreman model turns it into a plan, you press Run. With **Persistent** switched on it needs no Run: it plans a round, runs it, a supervisor model rules on it, and it goes on round after round until the job is finished or the time you gave it is up. Claude Code can also write the job and let the swarm do the bulk work for free. |
| **AI Models** | One window for the big chat models: pick a model, thinking on or fast, and what it may touch (nothing, a folder, a sandboxed Linux desktop, or your real PC). Computer control is NVIDIA NOCA and is a separate optional install. |

Nothing here is a hosted service. The repository holds code and a pinned download list; the installer fetches
llama.cpp, llama-swap and the model files from their publishers and checks every file against a recorded
SHA-256. Everything listens on `127.0.0.1` only and nothing starts with Windows, with one exception you have to switch
on yourself: NOCA's optional "My real PC" mode, whose controllers listen on all addresses behind two firewall
rules and a scheduled task (see `noca\README.md`).

## Install

Clone it to a path with no spaces (not inside OneDrive), open that folder in Claude Code and say:

> Set this lab up on this PC. Follow SETUP.md.

Claude reads `SETUP.md`, checks the PC, tells you what it is about to download and how big it is, and runs the
installer. Or do it yourself:

    git clone <this repository's URL> C:\lab
    cd C:\lab
    powershell -ExecutionPolicy Bypass -File setup\install.ps1

| Profile | What you get | Download |
|---|---|---|
| `swarm` (default) | Agent Swarm: Inkling 2 Mini (3.5-bit), Gemma 4 12B, Qwen3.5 9B, Nemotron 3.5 Bolt E4B, offline voice | 31 GB |
| `chat` (default) | AI Models: stock Qwen 4 35B and stock Inkling 2 Mini, served by llama-swap, chatted with in OpenCode | 50 GB |
| `uncensored` | Three chat models with refusals removed by third parties. Installed only when named: `-Profiles swarm,chat,uncensored` | 70 GB |
| `coding` | Four OpenCode coding workers sharing one model (`swarm\`), plus a bridge so Claude Code can hand them tasks (`bridge\`) | 26 MB on top of `chat` |

## What it needs

- Windows 11 (built and tested on Windows 11 Home) and PowerShell 5.1, which Windows has.
- An NVIDIA GPU with a current driver. **Everything here was built and measured on one RTX 5090 (32 GB).**
  The swarm's smaller lineups need 12 to 17 GB and should fit a 16 or 24 GB card; the 35B chat model needs
  about 25 GB for itself. Nothing has been run on a smaller card yet; `SETUP.md` says what to expect and how
  to measure your own.
- Python 3.11 or newer on PATH (tested with 3.13), Git, and for the chat models Node.js and OpenCode.
  The installer tells you the exact command for anything missing.
- Disk: 31 GB for the swarm, 81 GB for swarm and chat, 151 GB with everything.
- Optional: Blender (the swarm can build and measure Blender scenes), Docker (a browser chat page), WSL 2
  (computer control).

## What is in here

| Folder | What it is | Its own guide |
|---|---|---|
| `setup\` | The installer, the pinned download lists, the self-check | `SETUP.md` |
| `hive\` | Agent Swarm: panel, job runner, foreman, model servers, offline voice, tests | `hive\README.md` |
| `noca\` | AI Models window and terminal menu, and the NOCA computer-use scripts | `noca\README.md`, `noca\SETUP-NOCA.md` |
| `launchers\` | Icons, the chat launchers and their Desktop shortcuts | |
| `swarm\`, `bridge\` | OpenCode coding workers, a live viewer of their thinking, and an MCP server for Claude Code | `swarm\README.md` |
| `tuning\`, `gguf_check.py` | Check what a chat model is really running with; read-only safety scan of model files | |
| `config.template.yaml` | The chat models' llama-swap settings, filled in by the installer | |

## What has and has not been proven

Proven on the PC it was built on: the swarm finishing real jobs (169 of 169 checked steps in 58 minutes on its
longest run), the launcher and the chat models, computer use in the sandbox, and the test suites in
`hive\tests`. Proven for this repository: a fresh clone in a different folder installs, every pinned download
link answers without a login, a model file downloads and matches its hash, and the checks that need no GPU pass.

Not proven: a live model run from a fresh clone (the GPU was busy when this was packaged; `SETUP.md` has the
five-minute proof to run first), the NOCA install on a second PC (the scripts and the order are from the working
install, never re-run from nothing), and any GPU other than the RTX 5090.

## Safety, in short

- Model files come only from the publishers' own repositories at a pinned commit, hash-checked, then scanned
  by `gguf_check.py` (read-only: chat templates and trailing bytes) before anything serves them.
- Swarm agents can write only inside their own step's folder. A job can name real folders, read or write;
  every changed file's original is kept and `hive.py undo` puts it all back. Whole drives, Windows, Program
  Files, `.ssh` and `.claude` are refused.
- On a web step each swarm agent has a real browser of its own: hidden, with an empty profile, so none of
  your sign-ins are in it. It goes only to the sites the job allows and never to the PC itself or the home
  network. Sign-in pages and "prove you are a person" checks are not got round.
- Models with refusals removed are never installed unless you ask for that profile. In plain chat they have
  no tools. With computer control the launcher's switches apply to every model; the defaults are a sandbox
  desktop with none of your logins and an approval prompt before each action.
- Whatever a local model writes, read it before you use it.

## Remove

Delete the lab folder (and the models folder if it is elsewhere), the two Desktop shortcuts, and the
`"local"` and `"tap"` providers and `chat-*` / `worker` agents from `%USERPROFILE%\.config\opencode\opencode.json`
(the installer saved the file from before as `opencode.json.bak-<time>`). Computer control has its own removal
steps in `noca\README.md`.
