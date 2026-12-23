"""Lets swarm workers hand a task to NOCA's computer: the sandbox desktop, or this real PC.

  python -I noca_bridge.py on sandbox|real-pc     point NOCA at the swarm's worker model and bring it up
  python -I noca_bridge.py task "what to do" [--where sandbox|real-pc] [--tools browser,terminal,desktop] [--minutes 10]
  python -I noca_bridge.py off                    hand NOCA back to the chat launcher (and switch real-PC mode off)
  python -I noca_bridge.py status

NOCA (the lab's noca folder, see its README) normally plans with the big chat models through llama-swap. Those do not
fit on the card next to a swarm, so while the swarm uses the computer this bridge re-points NOCA's one link to
a model server (WSL 127.0.0.1:19292) at the swarm's own worker server instead. 'off' drops that link; the chat
launcher puts its own back the next time it starts. Nothing in the noca folder is edited.

Needs the swarm started with vision (servers.py up ... --vision, or the panel's computer-use tick box): NOCA
shows the model screenshots. One computer, so one task at a time.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import servers  # noqa: E402
import sysinfo  # noqa: E402

NOCA = os.path.join(os.path.dirname(HERE), "noca")
NOCA_WSL = "/mnt/" + NOCA[0].lower() + NOCA[2:].replace("\\", "/")   # the same folder as WSL sees it
NSH = NOCA_WSL + "/setup/n.sh"
STATE = os.path.join(HERE, "run", "noca.json")
SSH = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "OpenSSH", "ssh.exe")
KEY = os.path.join(os.path.expanduser("~"), ".ssh", "noca_tunnel_ed25519")
KNOWN = os.path.join(os.path.expanduser("~"), ".ssh", "noca_known_hosts")
ENV = {**os.environ, "WSL_UTF8": "1"}
SANDBOX = {"sandbox": "local-cua", "real-pc": "real-pc"}
PROFILE = {"browser": "browser_use", "terminal": "terminal_use", "desktop": "computer_use"}
LOCK = threading.Lock()


def run(args, timeout=180):
    try:
        done = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, env=ENV, creationflags=sysinfo.NO_WINDOW, stdin=subprocess.DEVNULL)
        return done.returncode, (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout} s"
    except OSError as exc:
        return 127, str(exc)


def noca(*args, timeout=120):
    return run(["wsl.exe", "-d", "noca-operator", "--", "bash", NSH, *args], timeout)


def powershell_file(path, *args, timeout=420):
    """Run one of NOCA's own scripts. Its output goes to a log file, not a pipe: these scripts start
    long-lived helpers (llama-swap, WSL keep-alives, the ssh link) that would hold a pipe open for ever."""
    os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
    log_path = os.path.join(HERE, "logs", "noca-bridge.log")
    with open(log_path, "a", encoding="utf-8") as log:
        log.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')}  {os.path.basename(path)} {' '.join(args)}\n")
        log.flush()
        start = log.tell()
        try:
            code = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path, *args],
                                  stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=timeout,
                                  env=ENV, creationflags=sysinfo.NO_WINDOW).returncode
        except subprocess.TimeoutExpired:
            code = 124
    with open(log_path, encoding="utf-8", errors="replace") as log:
        log.seek(start)
        return code, log.read().strip()[-1500:]


def served_model():
    """The model id NOCA would reach through its link right now, or None if the link is down."""
    code, out = run(["wsl.exe", "-d", "noca-operator", "--", "curl", "-s", "-m", "6", "http://127.0.0.1:19292/v1/models"], 30)
    try:
        return json.loads(out)["data"][0]["id"] if code == 0 else None
    except (ValueError, KeyError, IndexError):
        return None


def forwards():
    """[(pid, windows_port)] of the ssh links into the operator that serve WSL port 19292."""
    code, out = run(["powershell", "-NoProfile", "-Command",
                     "Get-CimInstance Win32_Process -Filter \"Name='ssh.exe'\" | ForEach-Object { \"$($_.ProcessId)|$($_.CommandLine)\" }"], 60)
    found = []
    for line in out.splitlines():
        match = re.match(r"(\d+)\|.*127\.0\.0\.1:19292:127\.0\.0\.1:(\d+)", line)
        if match:
            found.append((int(match.group(1)), int(match.group(2))))
    return found


def point_link(port):
    """Make WSL 127.0.0.1:19292 lead to Windows 127.0.0.1:<port>. Returns the model id served, or raises."""
    for pid, target in forwards():
        if target != port:
            run(["taskkill", "/PID", str(pid), "/F"], 30)
    if not any(target == port for _pid, target in forwards()):
        log = open(os.path.join(HERE, "logs", "noca-link.err.log"), "a", encoding="utf-8")
        subprocess.Popen([SSH, "-N", "-T", "-p", "2201", "-i", KEY, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
                          "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=30",
                          "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={KNOWN}",
                          "-R", f"127.0.0.1:19292:127.0.0.1:{port}", "noca@127.0.0.1"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log,
                         creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | sysinfo.NO_WINDOW)
    for _ in range(25):
        model = served_model()
        if model:
            return model
        time.sleep(1)
    raise RuntimeError("the link from NOCA to the swarm's model server did not come up (see logs\\noca-link.err.log)")


def read_state():
    try:
        with open(STATE, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def fit_noca_browser():
    """On the real PC, NOCA v0.0.1 opens its own Chromium with a window size in raw pixels, which on a
    scaled display (150% for example) is half again too big and hangs over onto the next monitor. Find that
    window and fit it to the main monitor. Returns how many windows were fitted. Touches only windows of
    the Chromium in C:\\noca-browsers."""
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p,
                                                    ctypes.POINTER(ctypes.c_ulong)]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    found = []

    def each(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):     # 4 = GW_OWNER: skip owned popups
            return True
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        if handle:
            size = ctypes.c_ulong(1024)
            buffer = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)) and \
                    "\\noca-browsers\\" in buffer.value.lower():
                found.append(hwnd)
            kernel32.CloseHandle(handle)
        return True

    callback = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(each)
    user32.EnumWindows(callback, 0)
    fitted = 0
    for hwnd in found:
        if user32.IsZoomed(hwnd):      # already maximized on a monitor
            continue
        user32.ShowWindow(hwnd, 9)                                   # 9 = SW_RESTORE
        user32.SetWindowPos(hwnd, 0, 60, 60, 1280, 800, 0x0014)      # onto the main monitor; no z-order, no activate
        user32.ShowWindow(hwnd, 3)                                   # 3 = SW_MAXIMIZE: exactly that monitor
        fitted += 1
    return fitted


def on(where="sandbox"):
    """Bring NOCA up for the swarm. Returns (ok, message)."""
    if where not in SANDBOX:
        return False, "where must be sandbox or real-pc"
    swarm = servers.read_state()
    if not swarm:
        return False, "No swarm is up. Start one with computer use switched on first."
    if not swarm.get("vision"):
        return False, ("The swarm was started without computer use, so its model cannot be shown screenshots. "
                       "Stop it and start it again with computer use ticked (or: servers.py up <lineup> <n> --vision).")
    worker = swarm["roles"]["worker"]
    port = int(worker["url"].rsplit(":", 1)[1])
    if where == "real-pc":
        code, out = powershell_file(os.path.join(NOCA, "noca-up.ps1"), "-Quiet", "-SkipTarget")
        if code == 0:
            code, out = powershell_file(os.path.join(NOCA, "realpc", "realpc-on.ps1"), "-Quiet")
        if code != 0:
            powershell_file(os.path.join(NOCA, "realpc", "realpc-off.ps1"), "-Quiet")
            return False, "NOCA's real-PC mode did not come up:\n" + out[-600:]
    else:
        code, out = powershell_file(os.path.join(NOCA, "noca-up.ps1"), "-Quiet")
        if code != 0:
            return False, "NOCA's sandbox did not come up:\n" + out[-600:]
    try:
        model = point_link(port)
    except RuntimeError as exc:
        return False, str(exc)
    for route in ("noca/planning", "noca/general"):
        code, out = noca("router", "route", "update", route, "--model", model, "--timeout", "600")
        if code != 0:
            return False, f"could not set NOCA's {route} route: {out[-300:]}"
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    servers.write_json(STATE, {"where": where, "port": port, "model": model, "label": worker["label"], "since": time.time()})
    return True, f"NOCA is up on the {'real PC' if where == 'real-pc' else 'sandbox desktop'}, planning with {worker['label']} ({model})."


def off():
    state = read_state()
    notes = []
    for pid, target in forwards():
        if target != 9292:      # ours: the chat launcher's own link goes to llama-swap on 9292
            run(["taskkill", "/PID", str(pid), "/F"], 30)
            notes.append(f"link to the swarm's model (port {target}) dropped")
    if state and state.get("where") == "real-pc":
        code, out = powershell_file(os.path.join(NOCA, "realpc", "realpc-off.ps1"), "-Quiet")
        notes.append("real-PC mode switched off" if code == 0 else "real-PC mode switch-off reported: " + out[-200:])
    try:
        os.remove(STATE)
    except OSError:
        pass
    return True, "; ".join(notes) or "nothing was on"


PLAN_REJECTED = re.compile(r", 0 actions run, [^\n]*\nResult:\s*invalid_plan\s*$")
LEFTOVER = re.compile(r"already has active task (hive-[\w-]+)")
RETRY_PAUSE = 1.2      # task names are made from the clock, to the second


def task(text, where=None, tools=("browser",), minutes=10):
    """Run one task on NOCA's computer and wait for it. Returns (ok, text for the worker, evidence folder).

    Two of NOCA's hiccups are put right here and not handed to the agent as a failure (both seen 2026-12-22):
    - NOCA's planner, a small model, sometimes rejects its own plan before doing anything ("invalid_plan", 0 actions,
      about 20 s). The same task sent again has passed, so it is sent again, three tries in all.
    - A job stopped in the middle of a computer task leaves that task active in NOCA's sandbox, and NOCA then refuses
      every new task. The leftover is one of the swarm's own (its name starts with hive-): it is stopped."""
    rejected, cleared = 0, set()
    for _ in range(4):
        ok, message, folder = task_once(text, where, tools, minutes)
        left = LEFTOVER.search(message or "")
        if left and left.group(1) not in cleared:
            cleared.add(left.group(1))      # once per leftover: if stopping it did not help, hand the refusal back
            sandbox = "real-pc" if (where or (read_state() or {}).get("where")) == "real-pc" else "local-cua"
            noca("task", "stop", sandbox, "--task-id", left.group(1))
            time.sleep(RETRY_PAUSE)
            continue
        if PLAN_REJECTED.search(message or ""):
            rejected += 1
            if rejected < 3:
                time.sleep(RETRY_PAUSE)
                continue
            return False, (f"{message}\n\nThe computer could not make a plan for this task {rejected} times in a row, before doing anything. "
                           "Make the task shorter and plainer: one or two sentences, one address, one thing to report."), folder
        return ok, message, folder
    return ok, message, folder


def task_once(text, where=None, tools=("browser",), minutes=10):
    """One try at a computer task."""
    state = read_state()
    if not state:
        return False, "The computer is not switched on for this job.", None
    where = where or state["where"]
    if where != state["where"]:
        return False, f"The computer is on in '{state['where']}' mode; this task asked for '{where}'.", None
    task_id = "hive-" + time.strftime("%m%d-%H%M%S")
    queries = os.path.join(NOCA, "runs", "_queries")
    os.makedirs(queries, exist_ok=True)
    with open(os.path.join(queries, task_id + ".txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text.strip())
    deny = ",".join(profile for name, profile in PROFILE.items() if name not in tools)
    limit = int(minutes * 60)
    env = ["env", f"DENY_PROFILES={deny}", "NOCA_NATIVE_PREAPPROVE=1"] + (["NOCA_SANDBOX=real-pc"] if where == "real-pc" else [])
    with LOCK:      # one computer: one task at a time
        started = time.time()
        watching = threading.Event()
        if where == "real-pc":      # keep NOCA's oversized Chromium window on one monitor while the task runs
            def watch():
                while not watching.wait(2.0):
                    try:
                        fit_noca_browser()
                    except Exception:
                        pass
            threading.Thread(target=watch, daemon=True).start()
        code, out = run(["wsl.exe", "-d", "noca-operator", "--", *env, "bash", NOCA_WSL + "/setup/task-run.sh",
                         task_id, f"{NOCA_WSL}/runs/_queries/{task_id}.txt", "auto", f"hive:{state['label']}", str(limit)],
                        limit + 180)
        watching.set()
    folder = os.path.join(NOCA, "runs", task_id)
    status, summary = {}, {}
    for name, target in (("status.json", status), ("summary.json", summary)):
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                target.update(json.load(handle))
        except (OSError, ValueError):
            pass
    final = status.get("final")
    answer = (final.get("conclusion") or json.dumps(final)) if isinstance(final, dict) else None
    # NOCA's own "conclusion" is often only a summary ("the text was captured and reported"). What the agent
    # actually read or did is in its step reports, in the task's event record: hand those back too.
    reports = []
    try:
        with open(os.path.join(folder, "events.json"), encoding="utf-8-sig") as handle:
            events = json.load(handle).get("events", [])
        created = [i for i, e in enumerate(events) if e.get("type") == "created"]
        for event in events[created[-1] if created else 0:]:
            response = (event.get("data") or {}).get("response")
            for part in (response.get("parts") or []) if isinstance(response, dict) else []:
                args = part.get("args") if isinstance(part, dict) else None
                if isinstance(args, str) and '"conclusion"' in args:
                    try:
                        text_part = json.loads(args).get("conclusion")
                    except ValueError:
                        text_part = None
                    if isinstance(text_part, str) and text_part.strip() and text_part not in reports and text_part != answer:
                        reports.append(text_part.strip())
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    if answer and reports:
        answer += "\n\nWhat the computer agent reported in full:\n" + "\n\n".join(reports)[-7000:]
    head = (f"Computer task {summary.get('state') or status.get('state') or 'did not finish'} after "
            f"{round(time.time() - started)} s, {summary.get('model_requests', '?')} model calls, "
            f"{summary.get('approved', 0)} actions run, {summary.get('denied', 0)} refused.")
    if answer:
        return True, f"{head}\nResult:\n{answer}", folder
    return False, f"{head}\nNo answer was recorded. Last output:\n{out[-800:]}", folder


def main(argv):
    if argv[:1] == ["on"]:
        ok, message = on(argv[1] if len(argv) > 1 else "sandbox")
    elif argv[:1] == ["off"]:
        ok, message = off()
    elif argv[:1] == ["status"]:
        ok, message = True, json.dumps({"state": read_state(), "links": forwards(), "model_through_link": served_model()}, indent=2)
    elif argv[:1] == ["task"] and len(argv) > 1:
        pick = lambda flag, default: argv[argv.index(flag) + 1] if flag in argv else default
        ok, message, folder = task(argv[1], pick("--where", None), tuple(pick("--tools", "browser").split(",")),
                                   float(pick("--minutes", "10")))
        message += f"\nEvidence: {folder}" if folder else ""
    else:
        print(__doc__)
        return 2
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
