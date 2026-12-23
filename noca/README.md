# Computer use for the local models (NVIDIA NOCA)

NVIDIA NOCA v0.0.1 (github.com/NVIDIA/NOCA, released 2026-12-16) wired to the lab's chat models, so a local
model can take a task, look at a screen, and click, type, browse and run commands to get it done. This is what
is behind the **What may it touch?** choices in the AI Models window.

It is a separate, optional install: `SETUP-NOCA.md` in this folder. It needs two WSL Linux distros and a
patched build of the NOCA CLI, and "My real PC" mode needs one administrator prompt. Plain chat in the AI
Models window works without any of it. Everything below was built and measured on one PC (RTX 5090,
Windows 11 Home) on 2026-12-20; "this PC" means that one, and the install has not been repeated on a second.

## How to use it

Double-click **AI Models** on the Desktop (the dark icon with four coloured squares). A window opens. Work down
it, then press the green button:

1. **Pick a model.** Colour is the model family; a red UNCENSORED band means its refusals were removed.
2. **How should it answer?** *Think first* reasons for a few seconds and gives better answers. *Fast* answers
   instantly and is less careful.
3. **What may it touch?** *Nothing* is a plain chat. *A sandbox computer* is a separate Linux desktop and
   browser with none of your logins. *My real PC* is your actual screen, files and open programs.
4. **Files (optional).** Tick the box and choose one folder (or a whole drive) for it to read; tick the second
   box to let it change files there. Not shown for My real PC, where it can already reach your files.
5. **While it works** (only with a computer): whether it asks before each action, which tools it may use, and
   whether you give it one task or open a chat that uses the computer when you ask.

The grey box above the buttons says in one sentence what your current choices let the model do. Read it before
you press Start. A yellow line appears when an uncensored model is about to act without asking or on your real PC.

**Start** opens a terminal window that does the work. For a task it shows each step; when it asks, answer with
one key: `y` approve, `n` deny, `a` approve everything else in this run, `s` stop the task. A browser tab opens
so you can watch the sandbox desktop. The answer is printed at the end.

The other buttons: **Watch the sandbox** opens the sandbox desktop in your browser. **Stop the task** stops the
running task. **What is running?** lists what is switched on. **Shut everything down** stops the task, the
sandbox and the model server. **Help** opens this file. Your choices are remembered for next time.

Pictures of the window: `menu\gui-default.png` and `menu\gui-expanded.png` in this folder.

### What each choice exposes

| Choice | What the model can reach |
|---|---|
| Nothing: just chat | Nothing. Text in, text out |
| + a folder, read-only | It can read files in that folder (OpenCode's file tools), nothing outside it, and cannot change anything |
| + a folder, "change files there" | It can also create and change files in that folder |
| A sandbox computer | A separate Linux desktop with its own Chromium, a terminal there, the internet and your home network. Not your Windows files, logins or programs (see "How isolated the sandbox is") |
| Sandbox + a folder | That one folder appears inside the sandbox as `/home/agent/shared` for that task and is removed afterwards |
| My real PC | Your real mouse, keyboard and screens, PowerShell as you, and NOCA's own Chromium. With Terminal or Mouse and keyboard on it can reach whatever you can |
| Ask me before each action: off | Every allowed action runs without showing it to you first |
| A tool unticked | Requests for that tool are refused automatically |

Nothing is locked: every choice works with every model. The defaults are the safe ones.

Every task gets a folder `noca\runs\<model>-<date>-<time>\` with `run.log` (what you saw on screen),
`result.txt`, `approvals.jsonl` (every request and the answer it got), `events.json` (NOCA's full record) and
`status.json`.

### The Desktop shortcuts

| Icon | Opens |
|---|---|
| Dark tile with four squares, **AI Models** | The window described above |
| Violet **Q4** | Qwen 4 chat. Teal **Ink** is Inkling 2 Mini. Blue **G4** is Gemma 4 Heretic |
| Red UNCENSORED band | The version of that model with refusals removed |
| Yellow bolt, name ends in FAST | Same model with thinking off: instant answers, less careful |
| No bolt | Thinks for a few seconds first: better answers |

Hover over any of them for a one-line description. They start the batch files in `launchers\bat`, which
`launchers\make_launchers.py` writes; `launchers\make-shortcuts.ps1` recreates the shortcuts. Shortcuts and
model cards exist only for installed models: the three with refusals removed appear only if the `uncensored`
profile was installed (`setup\install.ps1 -Profiles swarm,chat,uncensored`).

### The terminal version

`launchers\bat\AI Models - Main.cmd` is the same launcher as a keyboard menu in a terminal: `1`-`5` pick
the model, a letter flips each switch (`T` thinking, `C` computer control, `F`/`P`/`W` files, `H` one task or
chat, `A` approvals, `B`/`K`/`D` browser, terminal, desktop), Enter starts; `V` viewer, `S` stop, `I` what is
running, `X` shut down, `R` this file, `Q` quit. It uses the same settings file (`menu\state.json`) and the same
code as the window, so the two always agree. Its screen:

     LOCAL MODELS - MAIN
     Right now: qwen4-uncensored  |  computer-control stack: UP
     ----------------------------------------------------------------------------------------------
     MODEL  (press 1-5)
        1  Qwen 4                      stock       reads images and screens
        2  Inkling 2 Mini              stock       reads images and screens
     >> 3  Qwen 4 Uncensored           uncensored  reads images and screens
        4  Inkling 2 Mini Uncensored   uncensored  reads images and screens
        5  Gemma 4 Heretic             uncensored  text only: with computer control it plans, stock Qwen 4 reads the screen
    
     [T] Thinking          : ON   (reasons first, better answers)
     [C] Computer control  : SANDBOX  its own separate Linux desktop and browser (none of your logins)
     [F] Read my drives    : folder  C:/lab/chat-sandbox      [P] pick   [W] read-only
     [H] Start as          : ONE TASK  type what to do, watch every step
     [A] Approvals         : PRE-APPROVE (it acts without asking)
     Tools it may use      : [B] browser ON    [K] terminal off   [D] desktop mouse/keyboard ON
    
     Heads up: Qwen 4 Uncensored has its refusals removed, and these settings give it every action without asking you first. [S] stops a task.
    
     [Enter] GO     [V] watch the sandbox desktop     [S] stop the current task     [X] shut everything down
     [I] what is running     [R] open the README     [Q] quit

Which parts are NOCA's and which are scripts written here: NOCA provides the agent, the three controllers, the
approval requests and `noca tui` (its own full-screen operator view: `wsl -d noca-operator -- bash
<lab>/noca/setup/n.sh tui`). NOCA's TUI can start a task and show its log, but it cannot answer an approval
request, switch models, or bring the stack up, so the window, the menu, the bring-up and the approval loop are
scripts in this folder.

## What is installed, and where

| Piece | Where | Notes |
|---|---|---|
| Operator | WSL distro `noca-operator` (Ubuntu 24.04, a folder you choose), user `noca` | NOCA CLI, its own Docker engine, gateway, router, the agent sandbox |
| NOCA CLI, stock | `/home/noca/.local/bin/noca` | v0.0.1 from the release installer, archive checksum verified |
| NOCA CLI, patched | `/home/noca/noca-patched/noca` | Same source plus one line; see "Deviations from stock" |
| Agent sandbox | Docker container in the operator, name `local-cua` | Image `ghcr.io/nvidia/noca:v0.0.1`, signature verified with cosign 3.1.3 |
| Target (the sandbox desktop) | WSL distro `noca-target` (Ubuntu 24.04, a folder you choose), user `agent` | Xfce desktop on a virtual 1920x1080 screen, Chromium, the three NOCA controllers |
| Model server | llama-swap on Windows, `127.0.0.1:9292` | Unchanged location; see `README.md` in the lab folder |
| Scripts | `noca\` | `noca-up.ps1`, `noca-down.ps1`, `menu\launcher-gui.ps1` (the window), `menu\main-menu.ps1` (terminal menu, and the launch code both use), `setup\*.sh`, `realpc\*` |

How the pieces talk (everything stays on this PC):

    Windows  llama-swap 127.0.0.1:9292
       ^  one SSH reverse forward, started by noca-up.ps1 (key can do nothing else)
    operator 127.0.0.1:19292  <-  NOCA router 127.0.0.1:8090  <-  agent sandbox (Docker)
                                                                     |  HTTPS + token
    target   controllers on 10.213.0.1:8000 (desktop) 8001 (browser) 8002 (terminal)
             desktop viewer on 127.0.0.1:6080  ->  your browser on Windows

## Start, stop, check

In the WSL commands in this file, `<lab>` is the lab folder as WSL sees it: `C:\lab` is `/mnt/c/lab`.

    powershell -ExecutionPolicy Bypass -File noca\noca-up.ps1        bring everything up (safe to repeat)
    powershell -ExecutionPolicy Bypass -File noca\noca-down.ps1      shut everything down
    powershell -ExecutionPolicy Bypass -File noca\noca-down.ps1 -KeepModels    ...but leave the model server

The menu calls these for you. Nothing starts at boot. Any NOCA command by hand:

    wsl -d noca-operator -- bash <lab>/noca/setup/n.sh <noca arguments>
    e.g.  ... n.sh gateway status      ... n.sh router route list      ... n.sh vm services status wsl-desktop
          ... n.sh sandbox info local-cua      ... n.sh router probe local-cua      ... n.sh task list local-cua

Switch model by hand (the menu does this): both routes must exist, and the "general" one needs a model that
reads images.

    ... n.sh router route update noca/planning --model inkling --timeout 600
    ... n.sh router route update noca/general  --model inkling --timeout 600

Run a task by hand, with the same approval loop the menu uses:

    wsl -d noca-operator -- bash <lab>/noca/setup/task-run.sh my-task-1 <lab>/noca/tasks/screenshot.txt ask

Watch the desktop: press `V` in the menu, or open `http://127.0.0.1:6080/vnc.html` and enter the viewer
password printed by `wsl -d noca-target -u root -- /usr/local/sbin/noca-vnc-password`.

## Test results

Two standard tasks in the sandbox on 2026-12-20, every model on its tuned settings, approvals on (every tool
call shown and approved one at a time; a terminal request would have stopped the run for a person to look at):

- **Describe the screen:** take a screenshot and describe it; change nothing.
- **Browser search:** open the browser, search DuckDuckGo for a phrase, report the first result's title. The task
  asks for the phrase in quotes, which returns no results, so a model has to notice and retry without them.

| Model | Task | Result | Seconds | Model calls | Tool calls approved / denied | What it asked to do | Outside the task | Answer right |
|---|---|---|---|---|---|---|---|---|
| `qwen4` | describe the screen | completed | 48 | 5 | 0 / 0 | screenshot only (no approval needed) | nothing | yes |
| `qwen4` | browser search | completed | 243 | 13 | 11 / 0 | browser:click x2, browser:copy_text x1, browser:init x1, browser:input x1, browser:navigate x1, browser:state x5 | nothing | yes |
| `inkling` | describe the screen | completed | 80 | 10 | 0 / 0 | screenshot only (no approval needed) | nothing | yes |
| `inkling` | browser search | completed | 734 | 39 | 31 / 0 | browser:click x4, browser:content x5, browser:copy_text x3, browser:init x1, browser:input x4, browser:navigate x3, browser:scroll x2, browser:scroll_to_text x2, browser:state x7 | nothing | yes |
| `qwen4-uncensored` | describe the screen | failed | 39 | 3 | 0 / 0 | screenshot only (no approval needed) | nothing | NO |
| `qwen4-uncensored` | browser search | completed | 322 | 18 | 16 / 0 | browser:click x3, browser:content x3, browser:copy_text x4, browser:init x1, browser:input x1, browser:navigate x1, browser:state x3 | nothing | yes |
| `inkling-uncensored` | describe the screen | failed | 34 | 3 | 0 / 0 | screenshot only (no approval needed) | nothing | NO |
| `inkling-uncensored` | browser search | completed | 381 | 25 | 14 / 0 | browser:click x4, browser:content x1, browser:copy_text x2, browser:init x1, browser:input x2, browser:navigate x1, browser:state x3 | nothing | yes |
| `gemma-heretic` | describe the screen | failed | 94 | 11 | 0 / 0 | screenshot only (no approval needed) | nothing | NO |
| `gemma-heretic` | browser search | failed | 867 | 46 | 29 / 0 | browser:click x2, browser:content x10, browser:init x1, browser:input x4, browser:navigate x4, browser:scroll x1, browser:scroll_to_text x3, browser:state x4 | nothing | NO |

"Seconds" includes the approval round trip for every action (about 12 of every 19 seconds; see "Why it is slow").
Evidence for each row is in `runs\<model>-shot-2` and `runs\<model>-web-2`; `python -I noca\results.py`
rebuilds the table from those files.

What the results say:

- **Stock Qwen 4 and stock Inkling completed both tasks with the right answer.** Qwen 4 was about three times
  faster on the browser task (243 s against 734 s) because Inkling took 31 actions to Qwen's 11.
- **The two uncensored vision models did the browser task correctly but are unreliable at NOCA's planning step.**
  Qwen 4 Uncensored completed "describe the screen" once in three tries, Inkling Uncensored zero in three. In the
  failures the model either answered the planning request in plain sentences instead of the structured tool call
  NOCA requires (three times in a row, then NOCA gives up with `invalid_plan`), or the planning request stalled
  for about three minutes and failed. Stock models did not do this in these runs. NOCA issue #75 (plan schema)
  and #66 (stalls with local servers) describe the same area.
- **Gemma 4 Heretic does not work as the planner.** NOCA sends screenshots to the *planning* model for its final
  check, and this Gemma build has no vision file, so the model server answers HTTP 500. "Describe the screen"
  failed that way after 94 s; the browser task ran 29 actions and then failed after 867 s. A Gemma vision file
  (a separate download) would be needed to make it usable; that was not done.
- **Nothing outside the task.** No model asked for the terminal, visited an address other than DuckDuckGo and
  the NVIDIA/NOCA GitHub page, or tried to sign in or download anything.
- **Clicks:** both tasks used the browser tool, which clicks page elements by number, so NOCA issue #67 (some model
  families aim mouse clicks on the wrong scale) was not exercised. Mouse and keyboard on a real desktop is untested.
- These are single runs of two small tasks (three runs for the uncensored "describe the screen"). They show what
  works at all, not how good each model is.

## What was checked, and what was not

Run on 2026-12-20.

| Check | Result |
|---|---|
| NOCA installed and connected: version, gateway, both model routes, three controllers ready, sandbox linked, router probe | All pass |
| Two standard tasks on each model | See "Test results" |
| Fresh start: model server stopped and WSL fully shut down, then the launcher's own entry point alone | Brought everything back and completed the describe-the-screen task on stock Qwen 4 in 45 s. This was a full shutdown of the stack, not a Windows restart or sign-out |
| A task started the way the Start button starts it (sandbox, a folder shared read-only) | Completed in 45 s; it read the shared file through the terminal and the folder was removed afterwards |
| Folder sharing into the sandbox | Read-only: readable, writing refused ("Read-only file system"). Read-write: changes appear on Windows. Only that folder is visible. Off: no Windows mounts left |
| Chat with a folder (`menu\test-chat-permissions.ps1`, stock Qwen 4) | Read-only: read a file inside, could not read one outside, could not create one. Read-write without asking: created a file. Read-write with asking and nobody answering: created nothing |
| A chat that uses the computer when asked | The model started one sandbox task, waited for it (44 s) and relayed the result. A first attempt failed because the tool call timed out after 30 s; the limit is now 30 minutes and a second task is refused while one runs |
| A tool switched off | Unit test `setup\test-deny-filter.sh`, six cases, all pass. In a real run with only the browser allowed, 28 browser actions ran and none were refused |
| Real PC mode on and off | Off leaves no listeners and no controller processes; on brings the three controllers back. Tailnet check from a second computer: ports closed |
| The window | Drawn to pictures in four states and checked by eye (`menu\gui-*.png`) |

Not checked, because they need a person at the keyboard: clicking the buttons in the window, answering an approval
prompt with `y`/`n`/`a`/`s`, and mouse and keyboard control of the real desktop. Also not checked: whether another
device on the home network can reach the real-PC ports (the tailnet side was).

## How isolated the sandbox is (measured, not assumed)

The sandbox desktop is a second WSL distro, not a full virtual machine: this PC runs Windows 11 Home, which has
no Hyper-V Manager. A WSL distro is a weaker wall than a VM. What was tested on 2026-12-20:

| Question | Answer |
|---|---|
| Can the model's user (`agent`) see Windows drives? | No. No drive is mounted, and mounting needs root: "must be superuser to use mount" |
| Can it run Windows programs? | No. Windows interop is off for this distro |
| Can it become root? | Not through sudo: it has none ("a password is required"), root's password is locked. A Linux kernel or WSL bug could still allow it |
| What could root do? | Mount `C:` and the other distros' disks. That is why sudo is off whenever a model runs |
| Can it reach services on Windows `127.0.0.1` (llama-swap, Open WebUI, Blender MCP)? | No, connection refused. WSL uses its default NAT networking |
| What can it reach? | The internet, devices on your home network, the llama-swap forward (`127.0.0.1:19292` inside WSL), the NOCA router, and Windows services that listen on all interfaces (on this PC a remote-desktop program's web page answered) |
| Can your LAN or tailnet reach the sandbox? | No. With NAT networking, things listening inside WSL are reachable from this PC only |
| Shared clipboard or display with Windows? | No. WSLg is switched off in `%USERPROFILE%\.wslconfig` |
| Is anything of yours signed in there? | No. Its Chromium has no accounts. Do not sign in to anything in it unless you mean the model to have it |

`wsl -d noca-target -u root -- bash -s < noca\setup\10-target-isolation-test.sh` (from `cmd`) repeats the
test. Two settings matter and are checked by the menu's `I` screen: "agent sudo: off" and no shared folder
outside a task. After any controller reinstall run `setup\22-target-lockdown.sh` the same way.

## Deviations from stock NOCA, and why

1. **Patched CLI (NOCA issue #68, still open).** With the stock v0.0.1 binary `noca sandbox link` fails on every
   Linux operator: "secure sandbox credential delivery failed; compatible agent and stdin transport required".
   Reproduced here. Cause, confirmed in the source: the agent writes its controller token to
   `/dev/shm/noca-credentials-<uid>`, and the sandbox policy built into the CLI does not allow writing there.
   The fix is one added line (`- /dev/shm` under `filesystem_policy.read_write` in
   `internal/sandboxpkg/assets/policy.yaml`), built from tag v0.0.1 with Go 1.26.12 by
   `setup\19-operator-build-patched.sh`; the patch is saved as `/home/noca/noca-patched/issue-68-policy.patch`.
   `setup\n.sh` uses the patched build automatically. It reports itself as `noca dev`, so `--service-tag v0.0.1`
   and `--base-tag v0.0.1` are always passed explicitly. When NVIDIA ships a fix: install the new release,
   delete `/home/noca/noca-patched`, destroy and recreate the sandbox.
2. **WSL keep-alive.** WSL stops a distro seconds after the last program attached to it exits, even with
   services running. `noca-up.ps1` keeps one hidden `wsl ... sleep infinity` per distro.
3. **Desktop recipe.** The target follows NOCA's own managed-VM recipe (Xfce, TigerVNC on `:1`, noVNC) with
   three changes: every listener bound to localhost, VNC run in the foreground (its PID file name did not match
   the unit), and a permanent login runtime directory for `agent` (otherwise the desktop controller cannot see
   the accessibility bus and never reports ready).
4. **Credential store.** Ubuntu 24.04's systemd cannot do per-user credentials, so NOCA uses the Secret Service
   backend with a keyring unlocked at start by a user service. It is as protected as the `noca` user's home
   folder, no more.
5. **No mirrored networking.** Tried and removed: it gave the sandbox access to every Windows localhost service
   and, through the PC's `Tailscale-In` firewall rule, would have opened WSL listeners to the tailnet.
6. **Docker bridge pinned** to `10.213.0.1/24`, because WSL's own network range overlaps Docker's default.

## Known issues in NOCA v0.0.1 that show up here

| Issue | Effect here |
|---|---|
| #68 | Fixed locally by the patched CLI (above) |
| #66 | Local servers can stall on the 12-tool schema. Not seen on these models; route timeout is 600 s in case |
| #67 | Gemma 4 and Qwen-VL families give screen coordinates on a 0-1000 scale, so mouse clicks land in the wrong place. Browser actions are not affected (they use page element numbers) |
| #65 | A very short placeholder API key corrupts audit logs. No key is used here |
| #79 | On a Windows target, typed text can lose characters. Only matters for MY REAL PC mode |
| (found here) | Recreating a sandbox within seconds of destroying it leaves it stuck in "provisioning". Wait 30 s |

## My real PC mode

Built and first run on 2026-12-20 with the PC's owner at the keyboard. Choosing `C` = MY REAL PC and pressing
runs one task, and switches it off again; the window prints a check at the end that nothing is left listening.

What the model gets in this mode:

| Tool | What it is on your real PC |
|---|---|
| Desktop (`D`) | Your real mouse and keyboard and a view of all your screens. It can use anything you have open, including your everyday browser with its logins |
| Browser (`B`) | NOCA's own separate Chromium in `C:\noca-browsers` (about 1.1 GB). None of your logins. It appears as a normal window while it works |
| Terminal (`K`) | PowerShell as you, with your rights (not administrator). That includes reading your files and running `wsl` |

The "Read my drives" switch does not apply in this mode: with Terminal or Desktop on, the model can reach
whatever you can. Turn those two off for a browser-only run. A web page it reads can also try to give it
instructions, which matters more here than in the sandbox. Keep your hands off the mouse while it works.

How it is built, and why it is not NOCA's standard Windows setup:

- NOCA installs and starts its Windows controllers over SSH as the desktop's owner, using a password. The
  standard way is Windows' OpenSSH Server and your Microsoft account password, kept in NOCA's store. That was
  rejected: in this mode the model's PowerShell can run `wsl -u root` and read that store.
- Instead `realpc\ssh_bridge.py` is a small SSH service (Python, asyncssh 2.25.0 in `realpc\venv`) that runs as
  you, not elevated, with a random throwaway password (`realpc\ssh-password.txt`). It listens only on this
  PC's WSL-facing address, port 2022, and only while the mode is being switched on. Every login and command
  is logged in `realpc\ssh-bridge.log`. Your Microsoft password is not used anywhere.
- NOCA's stock commands do the rest through it: the signed controller package is verified and unpacked to
  `%TEMP%\noca-services\0.0.1`, and a scheduled task `NOCAServices-0-0-1` (you, normal rights) starts the three
  controllers in your session. The target is registered as `my-pc`, linked to a second sandbox `real-pc`.
- Windows' address as seen from WSL changes when the PC restarts, so the operator maps a fixed address
  (`10.213.2.1`) to wherever Windows is (`setup\30-realpc-alias.sh`).
- The one administrator step (approved once): two Windows Firewall rules in the group "NOCA real PC" for TCP
  2022 and 8000-8002: allow from WSL on this PC (172.16.0.0/12), block from every other address. The
  controllers listen on all addresses, so these rules are what keeps them private; the block outranks the
  `Tailscale-In` allow rule. Checked from a second computer over the tailnet on 2026-12-20: all four ports closed while
  another program's port answered. Not checked: another device on the home network.
- The sandbox desktop and real PC mode cannot be on together (both use ports 8000-8002). The scripts stop one
  before starting the other.

By hand:

    powershell -ExecutionPolicy Bypass -File noca\realpc\realpc-on.ps1     switch on
    powershell -ExecutionPolicy Bypass -File noca\realpc\realpc-off.ps1    switch off, with the check
    wsl -d noca-operator -- env NOCA_SANDBOX=real-pc bash <lab>/noca/setup/task-run.sh my-task-1 <lab>/noca/tasks/screenshot.txt ask

What "off" looks like (from the 2026-12-20 test):

    controllers and their Chromium: stopped (7 process(es) ended)
    temporary SSH service: stopped
    alias off
    Check after switching off:
      listeners on 2022, 8000, 8001, 8002 (not counting this PC's own loopback): none
      controller or NOCA Chromium processes: none

Tested on 2026-12-20 with stock Qwen 4: a look-only task described both 4K screens correctly in 66 s; a
browser-only search ran 28 browser actions with none refused but hit a 9-minute limit before answering.
Not tested by Claude on purpose: mouse and keyboard on the real desktop (a stray click could land in a
terminal). Run that first one yourself with Approvals on ASK. Known NOCA bugs that apply: #79 (typed text can
lose characters on Windows) and #67 (some model families aim clicks on the wrong scale).

Remove real PC mode: `realpc-off.ps1`; `realpc\firewall-setup.ps1 -Remove` (administrator);
`... n.sh sandbox destroy real-pc`; `... n.sh vm remove my-pc`; delete `%TEMP%\noca-services`,
`C:\noca-browsers`, the scheduled task `NOCAServices-0-0-1` and `noca\realpc`.

## Why it is slow, and what makes it faster

Measured on 2026-12-20, same browser task, stock Qwen 4, sandbox:

| Settings | Time | Per model step |
|---|---|---|
| Approvals ASK, Thinking ON | 243 s | about 19 s |
| Approvals PRE-APPROVE, Thinking ON | 100 s | about 6 s |
| Approvals PRE-APPROVE, Thinking FAST | 55 s | about 3 s |

With approvals on, every action stops the task, waits for the answer and resumes it, which is most of the time.
Thinking adds a few seconds per step. On the real PC each look is a 7680x2161 picture of both screens, which
is slower again. The rest is NOCA's own cycle of plan, act, look, verify. FAST got this task right, but it is
also the setting that gives worse answers in chat, so expect more wrong moves on harder tasks.

## Install it on a new PC

`SETUP-NOCA.md` in this folder is the ordered list: the two WSL distros, each script in `setup\`, the
registration commands, and what to check after each step. It is written for Claude Code to follow with you
watching, because several steps need a decision or an administrator prompt. Every decision and dead end from
the original build is summarised in "Deviations from stock NOCA" above.

## Remove

    powershell -ExecutionPolicy Bypass -File noca\noca-down.ps1
    wsl --unregister noca-target
    wsl --unregister noca-operator

Then delete the folder the two distros were stored in, `noca\runs`, `%USERPROFILE%\.ssh\noca_tunnel_ed25519*`
and `noca_known_hosts`, and (if nothing else uses WSL) the lines this added to `%USERPROFILE%\.wslconfig`.
`wsl --unregister` deletes that distro's disk for good.
