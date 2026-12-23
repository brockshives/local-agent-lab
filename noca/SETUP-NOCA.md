# Installing computer control (NVIDIA NOCA) on a PC

Written for Claude Code to follow with the PC's owner watching. `README.md` in this folder says what the
finished thing is and how isolated it is; read its "How isolated the sandbox is" and "Deviations from stock
NOCA" sections before you start.

**Read this first.** The scripts in `setup\` and the order below come from one working install (Windows 11
Home, RTX 5090, NOCA v0.0.1, 2026-12-20). They have **not** been re-run from nothing on a second PC, and the
registration commands in Part 4 are written from NOCA's documentation and the working install's notes, not
copied from a saved transcript. So: run one step, check its "done when" line, and only then go on. If a flag
is refused, read `... n.sh <command> --help` and adjust; do not guess twice. NOCA v0.0.1 was the current
release when this was written; a newer release may have fixed issue #68, in which case Part 3's patched build
is not needed.

Prerequisites: the lab's `chat` profile is installed and working (computer control drives the chat models),
WSL 2 is available (`wsl --version`), and about 12 GB of disk for the two distros.

## What it changes on the PC

Tell the owner before starting:

- Two new WSL distros (`noca-operator`, `noca-target`) in a folder you choose.
- `%USERPROFILE%\.wslconfig`: turns off WSLg (no shared clipboard or display between Windows and the sandbox)
  and caps the WSL virtual machine's memory so it cannot squeeze the models.
- An SSH key pair `%USERPROFILE%\.ssh\noca_tunnel_ed25519`, which can do exactly one thing: let the operator
  distro reach the model server on this PC.
- Nothing listens on the home network. Real PC mode (Part 6) is separate and needs one administrator prompt.

## Part 0: names used below

Run these in the PowerShell session you will use, from the lab folder:

    $Lab    = (Get-Location).Path
    $LabWsl = '/mnt/' + $Lab.Substring(0,1).ToLower() + ($Lab.Substring(2) -replace '\\','/')
    $Wsl    = 'C:\wsl'      # where the two distros' disks go; ask the owner, any folder without spaces

Run WSL commands from the script files as shown. Inline `bash -c '...'` from PowerShell 5.1 mangles quotes.

## Part 1: WSL settings and the two distros

1. Add to `%USERPROFILE%\.wslconfig` (create it if missing; if it exists, merge and show the owner):

       [wsl2]
       guiApplications=false
       memory=16GB

   Leave networking at the default (NAT). Mirrored networking was tried and removed: it let the sandbox reach
   every service on Windows' localhost. Use about a quarter of the PC's RAM for `memory`.
   Then `wsl --shutdown`.
2. Create the distros:

       wsl --install Ubuntu-24.04 --name noca-operator --location "$Wsl\noca-operator" --no-launch
       wsl --install Ubuntu-24.04 --name noca-target   --location "$Wsl\noca-target"   --no-launch

   Done when: `wsl --list --verbose` shows both.

## Part 2: the operator

    wsl -d noca-operator -u root -- bash "$LabWsl/noca/setup/01-operator-base.sh"
    wsl --terminate noca-operator
    wsl -d noca-operator -u root -- bash "$LabWsl/noca/setup/01-operator-base.sh"
    wsl -d noca-operator -u root -- bash "$LabWsl/noca/setup/03-operator-docker-net.sh"

`01` creates the user `noca`, switches systemd on in `/etc/wsl.conf` and installs Docker, cosign, git and curl.
systemd only takes effect after the distro restarts, which is why `01` is run, the distro terminated, and `01`
run again (it is safe to repeat). Done when its `== versions ==` block at the end lists Docker and cosign
without errors. `03` pins Docker's bridge to `10.213.0.1/24`.

The NOCA CLI. `04` compares the release installer with the copy in the tagged source before running it, so
fetch the source first:

    git clone --branch v0.0.1 --depth 1 https://github.com/NVIDIA/NOCA.git "$Lab\noca\repo"
    wsl -d noca-operator -- bash "$LabWsl/noca/setup/04-operator-noca.sh"

Done when: it prints that the installer is identical to the tagged source, and
`wsl -d noca-operator -- bash "$LabWsl/noca/setup/n.sh" version` prints `noca 0.0.1`.

The credential store (run twice, first as root, then as `noca`):

    wsl -d noca-operator -u root -- bash "$LabWsl/noca/setup/05-operator-keyring.sh"
    wsl -d noca-operator --        bash "$LabWsl/noca/setup/05-operator-keyring.sh"

The link from the operator to the model server on Windows:

    ssh-keygen -t ed25519 -N '""' -f "$env:USERPROFILE\.ssh\noca_tunnel_ed25519"
    $PubWsl = '/mnt/c' + (("$env:USERPROFILE\.ssh\noca_tunnel_ed25519.pub").Substring(2) -replace '\\','/')
    wsl -d noca-operator -u root -- bash "$LabWsl/noca/setup/06-operator-tunnel-sshd.sh" $PubWsl

(If the user folder is not on `C:`, change `/mnt/c`. If `ssh-keygen` asks for a passphrase, the empty-passphrase
quoting did not survive your shell: run it in `cmd` as `ssh-keygen -t ed25519 -N "" -f ...`.)
Done when: `06` ends with `active` and a line showing a listener on `127.0.0.1:2201`.

## Part 3: the patched CLI (NOCA issue #68)

With the stock v0.0.1 binary `noca sandbox link` fails on a Linux operator. `19` builds the CLI from the
v0.0.1 tag with one added line and prints the whole change:

    wsl -d noca-operator -- bash "$LabWsl/noca/setup/19-operator-build-patched.sh"

Done when: it prints a one-line diff (`- /dev/shm` added) and a version. `n.sh` uses that build from then on.
It reports itself as `noca dev`, so always pass `--service-tag v0.0.1` and `--base-tag v0.0.1`.

## Part 4: the sandbox desktop, then registration

The target's base script must run before the target's first restart, because it switches off Windows drives
and Windows programs inside that distro:

    wsl -d noca-target -u root -- bash "$LabWsl/noca/setup/02-target-base.sh"
    wsl --terminate noca-target

From now on the target cannot see the lab folder, so its scripts are fed to it on standard input, from `cmd`:

    cmd /c "wsl -d noca-target -u root -- bash -s < $Lab\noca\setup\08-target-start.sh"
    cmd /c "wsl -d noca-target -u root -- bash -s < $Lab\noca\setup\14-target-helpers.sh"
    cmd /c "wsl -d noca-target -u root -- bash -s < $Lab\noca\setup\23-target-share-helper.sh"

Done when: `08` lists `ssh`, `noca-vnc` and `noca-novnc` as `active`, shows listeners on 2222, 5901 and 6080,
zero Windows drive mounts, and "temporary provisioning sudo: on".

Bring the stack up. Run it without piping its output (it starts long-lived helpers that would hold the pipe open):

    powershell -ExecutionPolicy Bypass -File noca\noca-up.ps1

The first time, steps 4 and 5 will report things as missing; that is expected until the registration below.
Step 3 must say the forward is up: `wsl -d noca-operator -- bash "$LabWsl/noca/setup/07-check-llama.sh"`
should print `HTTP 200` and the model names.

Registration. `N` here stands for `wsl -d noca-operator -- bash "$LabWsl/noca/setup/n.sh"`:

| Step | Command | Done when |
|---|---|---|
| Credential backend | `N credentials configure --backend secret-service` | `N credentials doctor` says `ready` |
| Gateway | `N gateway start` | `N gateway status` says `connected` |
| Model provider | `N router provider create --name llama-swap --type local --base-url http://127.0.0.1:19292/v1` | `N router provider list` shows it. Give it no API key (NOCA issue #65) |
| Routes | `N router route add --alias noca/planning --provider llama-swap --model qwen4 --timeout 600` and the same with `--alias noca/general` | `N router route list` shows both |
| Router | `N router start` | `N router status` says `running` |
| The target | see below | `N vm services status wsl-desktop` shows computer 8000, browser 8001, terminal 8002 all ready |
| The agent sandbox | `N sandbox create --name local-cua --base-tag v0.0.1` | `N sandbox list` shows it running. If you ever destroy it, wait 30 seconds before creating it again |
| Link | `N sandbox link local-cua wsl-desktop` | `N sandbox info local-cua` shows `linked_vm: wsl-desktop` |
| Probe | `N router probe local-cua` | prints `OK ... pong` |

Registering the target needs the `agent` user's SSH password, which `08` generated inside the target as
`/root/agent-ssh-password`. Pass it on standard input so it never appears on a command line, from `cmd`:

    cmd /c "wsl -d noca-target -u root -- cat /root/agent-ssh-password | wsl -d noca-operator -- bash $LabWsl/noca/setup/n.sh vm add --kind byovm --name wsl-desktop --host 10.213.0.1 --port 2222 --user agent --password-stdin --service-tag v0.0.1"

This installs NOCA's three controllers on the target, which takes a few minutes. Four things went wrong here
on the first install, all fixed in the scripts; if one comes back, the cause is in `README.md` under
"Deviations from stock NOCA" (keep-alive, VNC unit, the login runtime directory, and a half-finished
install: stop the `noca-services-*.service` unit in the target before running `vm add` again).

Then lock the target down. Do this after every controller install or update, and before any model runs:

    cmd /c "wsl -d noca-target -u root -- bash -s < $Lab\noca\setup\22-target-lockdown.sh"

Done when: its `agent sudo -n:` line says a password is required (the agent user has no sudo), `root password:`
says `L` (locked), and `Windows drive mounts:` and `interop:` are both 0.

## Part 5: prove it

    powershell -ExecutionPolicy Bypass -File noca\noca-up.ps1
    wsl -d noca-operator -- bash "$LabWsl/noca/setup/task-run.sh" first-task "$LabWsl/noca/tasks/screenshot.txt" ask

Done when: the task ends `completed` and prints a description of the sandbox's empty desktop (48 seconds with
stock Qwen 4 on the PC this was built on). Then repeat the isolation test and show the owner the output:

    cmd /c "wsl -d noca-target -u root -- bash -s < $Lab\noca\setup\10-target-isolation-test.sh"

Finally, from the **AI Models** window: choose "A sandbox computer", leave approvals on, give it a small task.
`powershell -ExecutionPolicy Bypass -File noca\noca-down.ps1` shuts everything down.

To let the Agent Swarm use the computer too (its `use_computer` tool), nothing more is needed: `hive\noca_bridge.py`
points NOCA at the swarm's own model while such a job runs.

## Part 6 (optional, ask first): "My real PC" mode

This lets a model control the owner's actual Windows desktop. Read "My real PC mode" in `README.md` with the
owner before doing any of it; it explains why this uses a throwaway login instead of Windows' own SSH server.
It needs one administrator prompt, and the first mouse-and-keyboard task should be run by the owner, watching,
with approvals on.

    python -m venv noca\realpc\venv
    noca\realpc\venv\Scripts\python.exe -m pip install -r noca\realpc\requirements.txt
    # administrator, once (the owner approves the Windows prompt): two firewall rules, group "NOCA real PC"
    Start-Process powershell -Verb RunAs -ArgumentList '-ExecutionPolicy','Bypass','-File',"$Lab\noca\realpc\firewall-setup.ps1"
    powershell -ExecutionPolicy Bypass -File noca\realpc\bridge.ps1 start
    wsl -d noca-operator -- env WINUSER=$env:USERNAME bash "$LabWsl/noca/setup/31-realpc-ssh-test.sh"
    cmd /c "wsl -d noca-target -u root -- bash -c ""systemctl stop 'noca-services-*.service'"""
    wsl -d noca-operator -- env WINUSER=$env:USERNAME bash "$LabWsl/noca/setup/32-realpc-register.sh"

Then `N sandbox create --name real-pc --base-tag v0.0.1`, `N sandbox link real-pc my-pc`, switch it off with
`noca\realpc\realpc-off.ps1` (it prints a check that nothing is left listening), and only when that check is
clean create the marker the launcher looks for:

    Set-Content noca\realpc\ready.json '{"ready": true}' -Encoding ascii

`31` and `32` assume the Windows user folder is `C:\Users\<user name>`. From another device on the same
network, confirm ports 2022 and 8000 to 8002 on this PC are closed while the mode is on; that check was done
over a VPN on the original PC and never from the home network.

## If something fails

The diagnostic scripts in `setup\` (`00-inspect`, `09-`, `11-`, `15-`, `16-`, `17-`, `20-`, `21-`) only print
state; each says at its top which distro and user to run it as. `12-target-repair-apt.sh` and
`09b-target-fix-vnc-unit.sh` are the two repairs that were needed once. Report what failed as expected
against seen, and stop after the same failure twice.
