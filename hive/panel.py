"""Agent Swarm control panel: http://127.0.0.1:9494  (started by 'Agent Swarm.cmd').

Shows what the PC is using now and what a swarm would add, starts and stops the hive's model servers,
runs a job from the jobs folder and shows each worker live.

It can only do a fixed list of things: start a lineup from lineups.json (or a custom mix of the models listed
there), stop it, ask the chat server to unload its model, run or stop a job that already exists in jobs\\,
open a job's folder, show a job's report and a step's saved reasoning. Every API call needs
the per-launch token that is baked into the page, and requests whose Host or Origin is not this address are
refused, so another website cannot drive it.
"""
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I mode drops the script folder
import foreman
import hive
import paths
import persist
import servers
import sysinfo

HERE = os.path.dirname(os.path.abspath(__file__))
JOBS = os.path.join(HERE, "jobs")
PORT = int(os.environ.get("HIVE_PANEL_PORT", "9494"))   # the Desktop launcher expects 9494
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
TOKEN = secrets.token_urlsafe(24)
LOCK = threading.Lock()
STATE = {"log": [], "busy": None, "job_proc": None, "job_name": None, "sys": None, "status": None}


def log(text):
    with LOCK:
        for line in str(text).splitlines():
            STATE["log"].append(f"{time.strftime('%H:%M:%S')}  {line}")
        del STATE["log"][:-200]


def job_names():
    if not os.path.isdir(JOBS):
        return []
    names = [name for name in os.listdir(JOBS)
             if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name)
             and os.path.isfile(os.path.join(JOBS, name, "job.json"))]
    # newest first, so a job the foreman just planned is at the top of the list
    return sorted(names, key=lambda name: os.path.getmtime(os.path.join(JOBS, name, "job.json")), reverse=True)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def sampler():
    """Keeps system numbers and server status fresh without making page requests wait."""
    while True:
        try:
            snap = sysinfo.snapshot()
            status = servers.status()
            with LOCK:
                STATE["sys"], STATE["status"] = snap, status
        except Exception as exc:  # keep sampling whatever happens
            log(f"sampler: {exc!r}")
        time.sleep(1.5)


def job_view(name):
    if not name:
        return None
    run_dir = os.path.join(JOBS, name, "run")
    live = read_json(os.path.join(run_dir, "live.json"))
    state = read_json(os.path.join(run_dir, "state.json"))
    proc = STATE["job_proc"]
    running = bool(proc and proc.poll() is None and STATE["job_name"] == name)
    if not running and live and time.time() - live.get("time", 0) < 4:
        running = True
    nodes, finished = [], []
    titles = job_titles(name)
    if state:
        for node_id, entry in state["nodes"].items():
            last = entry["attempts"][-1] if entry["attempts"] else {}
            nodes.append({"id": node_id, "status": entry["status"], "attempts": len(entry["attempts"]),
                          "model": last.get("model", ""), "tokens": entry["tokens"],
                          "why": (entry.get("why") or "")[:90]})
            if entry["status"] in ("done", "escalated", "blocked") and last:
                finished.append((last.get("when", ""), {"title": titles.get(node_id, node_id), "status": entry["status"],
                                                        "tries": len(entry["attempts"]), "model": last.get("model", ""),
                                                        "why": (entry.get("why") or "")[:110]}))
    job = read_json(os.path.join(JOBS, name, "job.json")) or {}
    runs = (state or {}).get("runs") or [{}]
    return {"name": name, "running": running, "live": enrich(name, live) if running else None, "nodes": nodes,
            "goal": job.get("goal", ""), "has_report": os.path.exists(os.path.join(run_dir, "REPORT.md")),
            "recent": [item for _when, item in sorted(finished, key=lambda pair: pair[0])[-6:]],
            "planned_by": job.get("planned_by", ""), "request": (job.get("request") or "")[:400],
            "lineup": runs[-1].get("lineup", "")}


_JOB_CACHE = {}


def job_titles(name):
    """{step id: short human title} for a job, cached until its job.json changes."""
    path = os.path.join(JOBS, name, "job.json")
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return {}
    if _JOB_CACHE.get(name, (None, None))[0] != stamp:
        try:
            job = hive.load_job(os.path.join(JOBS, name))
            _JOB_CACHE[name] = (stamp, {node["id"]: hive.node_title(node) for node in job["nodes"]},
                                [{"id": node["id"], "needs": node["needs"], "outputs": node["outputs"]}
                                 for node in job["nodes"]])
        except Exception:
            _JOB_CACHE[name] = (stamp, {}, [])
    return _JOB_CACHE[name][1]


def results_view(name):
    """What a job produced: the output of every finished step that no other step builds on (the end
    products), newest job state. Text files only; long ones are cut."""
    if not name:
        return {"finals": [], "note": "Pick a job first."}
    titles = job_titles(name)
    nodes = _JOB_CACHE.get(name, (None, {}, []))[2]
    state = read_json(os.path.join(JOBS, name, "run", "state.json"))
    if not state:
        return {"finals": [], "note": "This job has not been run yet."}
    built_on = {need for node in nodes for need in node["needs"]}
    finals, working, waiting = [], [], 0
    limit = 60_000      # characters of one file shown in the window; the file on disk is always whole
    for node in nodes:
        final = node["id"] not in built_on
        if state["nodes"].get(node["id"], {}).get("status") != "done":
            waiting += 1 if final else 0
            continue
        for output in node["outputs"]:
            path = os.path.join(JOBS, name, "run", "done", node["id"], output)
            try:
                size = os.path.getsize(path)
                with open(path, "rb") as handle:
                    raw = handle.read(limit * 4 + 1)
            except OSError:
                continue
            binary = b"\x00" in raw[:4000]
            text = "" if binary else raw.decode("utf-8", "replace")
            (finals if final else working).append({
                "title": titles.get(node["id"], node["id"]), "file": output, "path": path, "bytes": size,
                "binary": binary, "text": text[:limit], "cut": len(text) > limit, "chars": len(text)})
    note = f"{waiting} end result(s) are not finished yet." if waiting else ""
    changed = hive.backup_index(os.path.join(JOBS, name, "run"))
    return {"finals": finals[:40], "working": working[:200], "more_finals": max(0, len(finals) - 40),
            "more_working": max(0, len(working) - 200), "note": note,
            "changed_files": [e["file"] for e in changed][:60], "folder": os.path.join(JOBS, name, "run", "done")}


SAFE_TO_OPEN = {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".html", ".htm", ".xml", ".yaml", ".yml", ".log",
                ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".pdf", ".docx", ".xlsx", ".pptx",
                ".blend", ".glb", ".gltf", ".obj", ".fbx", ".mp4", ".mov", ".mp3", ".wav"}


def allowed_roots():
    """Where the panel may open things: the jobs folder, and the real folders named by jobs in this conversation."""
    roots = [os.path.realpath(JOBS)]
    roots += [os.path.realpath(os.path.join(persist.ROOT, mid)) for mid in {t["mission"] for t in TURNS if t.get("mission")}]
    for turn in TURNS:
        job = read_json(os.path.join(JOBS, turn.get("job") or "-", "job.json")) or {}
        roots += [os.path.realpath(f["path"]) for f in job.get("folders", []) if os.path.isdir(f.get("path", ""))]
    return roots


def open_path(path, reveal=False):
    """Open a file in its normal program, or show it in its folder. Returns one plain sentence about what
    happened. Scripts and programs are never opened (on Windows that would run them): they are shown instead."""
    path = os.path.realpath(str(path or ""))
    if not os.path.exists(path):
        return f"I could not find {path}."
    if not any(path == root or path.startswith(root.rstrip(os.sep) + os.sep) for root in allowed_roots()):
        return f"I did not open {path}: it is outside the folders this conversation has been working in."
    if os.path.isdir(path):
        subprocess.Popen(["explorer", path])
        return f"Opened the folder {path}."
    extension = os.path.splitext(path)[1].lower()
    if reveal or extension not in SAFE_TO_OPEN:
        subprocess.Popen(["explorer", "/select,", path])
        return (f"Showed {os.path.basename(path)} in its folder." if reveal else
                f"Showed {os.path.basename(path)} in its folder instead of opening it: opening a {extension or 'file of that'} "
                f"type on Windows would run it.")
    os.startfile(path)
    return f"Opened {os.path.basename(path)} in its usual program."


def enrich(name, live):
    """Fill in each busy worker's title, clock, token count and recent actions from the job's own trace
    files when the runner did not send them (a job started by an older runner, or mid-update)."""
    for worker in (live or {}).get("workers", {}).values():
        node = worker.get("node")
        if not node:
            continue
        if not worker.get("title"):
            worker["title"] = job_titles(name).get(node, node)
        if worker.get("activity") and worker.get("started"):
            continue
        acts, started, tokens_in, tokens_out = [], None, 0, 0
        try:
            with open(os.path.join(JOBS, name, "run", "trace", f"{node}.a{worker.get('attempt', 1)}.jsonl"),
                      encoding="utf-8") as handle:
                for line in handle:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if event.get("event") == "start":
                        started = event.get("t")
                    elif event.get("event") == "model":
                        usage = event.get("usage") or {}
                        tokens_in = usage.get("prompt_tokens", tokens_in)
                        tokens_out += usage.get("completion_tokens", 0)
                    elif event.get("event") == "tool":
                        try:
                            args = json.loads(event.get("args") or "{}")
                        except ValueError:
                            args = {}
                        acts.append(hive.describe_call(event.get("name", ""), args if isinstance(args, dict) else {},
                                                       event.get("result", "")))
        except OSError:
            pass
        worker.setdefault("started", started)
        worker["started"] = worker["started"] or started
        worker["tokens"] = worker.get("tokens") or tokens_in + tokens_out
        if not worker.get("activity"):
            worker["activity"] = acts[-6:]
    return live


def live_view(name):
    """Just the workers' live state: small, so the page can ask for it several times a second."""
    live = read_json(os.path.join(JOBS, name, "run", "live.json")) if name else None
    if not live or time.time() - live.get("time", 0) > 4:
        return {"live": None}
    return {"live": enrich(name, live)}


def trace_view(name, node):
    """How one step was worked out: every attempt's reasoning, tool calls and check results, from its trace."""
    if not name or not re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", node or ""):
        return {"attempts": []}
    folder = os.path.join(JOBS, name, "run", "trace")
    attempts = []
    try:
        files = sorted((f for f in os.listdir(folder) if re.fullmatch(re.escape(node) + r"\.a\d+\.jsonl", f)),
                       key=lambda f: int(f.rsplit(".a", 1)[1].split(".")[0]))
    except OSError:
        files = []
    for file in files:
        events, head = [], {}
        try:
            with open(os.path.join(folder, file), encoding="utf-8") as handle:
                for line in handle:
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if e.get("event") == "start":
                        head = {"model": e.get("model", ""), "role": e.get("role", "")}
                    elif e.get("event") == "model":
                        events.append({"kind": "think", "turn": e.get("turn"), "seconds": e.get("seconds"),
                                       "text": e.get("thinking", ""),
                                       "said": ((e.get("message") or {}).get("content") or "")[:1500]})
                    elif e.get("event") == "tool":
                        events.append({"kind": "tool", "name": e.get("name", ""), "args": (e.get("args") or "")[:600],
                                       "result": (e.get("result") or "")[:700]})
                    elif e.get("event") == "check":
                        events.append({"kind": "check", "passed": bool(e.get("passed")),
                                       "text": (e.get("feedback") or "")[:1200]})
        except OSError:
            continue
        attempts.append({"n": int(file.rsplit(".a", 1)[1].split(".")[0]), **head, "events": events})
    return {"node": node, "attempts": attempts}


VOICE_DIR = os.path.join(HERE, "voice")
VOICE_PORT = 9495
VOICE = {"proc": None, "token": secrets.token_urlsafe(18), "lock": threading.Lock()}


def voice_available():
    """Is offline speech-to-text installed? (its own Python environment, and the model on disk)"""
    model = os.path.join(paths.models_dir(), "Systran__faster-whisper-small.en", "model.bin")
    return os.path.isfile(os.path.join(VOICE_DIR, "venv", "Scripts", "python.exe")) and \
        os.path.isfile(model)


def voice_ready():
    try:
        request = urllib.request.Request(f"http://127.0.0.1:{VOICE_PORT}/health", headers={"X-Voice-Token": VOICE["token"]})
        with urllib.request.urlopen(request, timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_voice():
    """Start the voice service if it is not running (about a second). It runs on the CPU, answers only this
    panel (a pass token made at launch), and stops by itself when the panel is closed."""
    if not voice_available():
        return False
    with VOICE["lock"]:
        if voice_ready():
            return True
        os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
        log_file = open(os.path.join(HERE, "logs", "voice.log"), "a", encoding="utf-8")
        VOICE["proc"] = subprocess.Popen(
            [os.path.join(VOICE_DIR, "venv", "Scripts", "python.exe"), os.path.join(VOICE_DIR, "voice_server.py")],
            cwd=VOICE_DIR, stdout=log_file, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            env={**os.environ, "VOICE_TOKEN": VOICE["token"], "VOICE_PARENT_PID": str(os.getpid())},
            creationflags=sysinfo.NO_WINDOW)
        for _ in range(120):
            if voice_ready():
                log("offline voice service started")
                return True
            if VOICE["proc"].poll() is not None:
                break
            time.sleep(0.5)
        log("the offline voice service did not start; see logs\\voice.log")
        return False


TURNS = []      # the conversation: what the user said, the foreman's plan, the run, the response
TURNS_FILE = os.path.join(HERE, "conversation.json")
_TURN_CACHE = {}


def load_turns():
    saved = read_json(TURNS_FILE)
    if isinstance(saved, list):
        for turn in saved[-40:]:
            if isinstance(turn, dict) and "id" in turn:
                if turn.get("status") == "thinking":      # the panel was closed while the foreman was planning
                    turn.update(status="failed", error="The panel was restarted while this was being planned. Ask again.")
                TURNS.append(turn)


def save_turns():
    try:
        servers.write_json(TURNS_FILE, TURNS[-40:])
    except OSError:
        pass


def conversation_history(exclude=None, limit=6, without_mission=None):
    """The conversation so far, in plain text, for the foreman: what the user said, what was planned and run,
    the written responses, and where each job's finished files are. `without_mission` leaves out the turns of
    one persistent job (its own foreman is given that job's record instead)."""
    lines = []
    past = [t for t in TURNS if t["id"] != exclude and t.get("status") in ("ran", "answered", "ready", "dropped", "persistent")
            and not (without_mission and t.get("mission") == without_mission)][-limit:]
    for position, turn in enumerate(past):
        room = 6000      # enough for a whole response; six turns of this still fit the model's window easily
        lines.append(f"The user said: {str(turn.get('said', ''))[:700]}")
        if turn.get("more"):
            lines.append("While you were planning the user added: " + " | ".join(str(m)[:300] for m in turn["more"][:6]))
        if turn.get("status") == "persistent":
            mission = mission_by_id(turn.get("mission"))
            if not turn.get("response"):
                lines.append("You are working on that as a persistent job (round after round, by yourself). It has not ended yet.")
            else:
                lines.append("You did that as a persistent job, round after round by yourself. Your report to the user afterwards: " +
                             str(turn["response"]).split("\n---\n")[0][:room])
            if mission:
                lines.append(f"The files that job finished are in this folder on the PC: {mission.path('rounds')}")
                if os.path.isfile(mission.path("report.md")):
                    lines.append(f"Its report, full path: {mission.path('report.md')}")
        elif turn.get("status") == "answered":
            lines.append("You answered: " + str(turn.get("response", "")).split("\n---\n")[0][:room])
        elif turn.get("job"):
            run_dir = os.path.join(JOBS, turn["job"], "run")
            ran = turn.get("status") == "ran"
            lines.append(f"You planned a job named {turn['job']}" + (", and it was run." if ran else
                         ", but it was not run." if turn.get("status") == "dropped" else "; it has not been run yet."))
            if ran:
                try:
                    with open(os.path.join(run_dir, "RESPONSE.md"), encoding="utf-8") as handle:
                        lines.append("Your report to the user afterwards: " + handle.read().split("\n---\n")[0][:room])
                except OSError:
                    now = job_progress(turn["job"])
                    if now["running"]:
                        # so "how is it going?" can be answered from the record while the agents work
                        lines.append(f"It is running now: {now['done']} of {now['total']} steps have passed their check, {now['working']} being "
                                     f"worked on, {now['sent_back']} sent back. It cannot be changed while it runs; anything the user adds to it "
                                     "now has to be a follow-up job, run after it, that builds on its files.")
                    else:
                        lines.append("It has not finished yet.")
                if os.path.isdir(os.path.join(run_dir, "done")):
                    lines.append(f"The files that job produced are in this folder on the PC: {os.path.join(run_dir, 'done')}")
                    finals = results_view(turn["job"]).get("finals", [])[:8]
                    if finals:
                        lines.append("Its finished file(s), full path: " + "; ".join(f["path"] for f in finals))
        lines.append("")
    return "\n".join(lines)


# ----------------------------------------------------------------------------- planning with the big model
# The swarm's own worker model normally makes the plan. Planning is where a mistake costs most, so the plan can
# instead be made by the strongest model on the PC (Qwen 4, through the chat launcher's model server). It does
# not fit on the card beside a swarm, so the swarm is stopped while it plans and started again afterwards.
BIG = {"id": "qwen4", "label": "Qwen 4", "url": "http://127.0.0.1:9292",
       "exe": os.path.join(paths.LAB, "llama-swap", "llama-swap.exe"), "config": os.path.join(paths.LAB, "config.yaml")}


def big_planner_info():
    """For the page: what the big planner needs. The figure is the one the Local Models app measured on this PC."""
    needs = 27.0
    for entry in (read_json(os.path.join(paths.LAB, "studio", "models.json")) or {}).get("tuned", []):
        if entry.get("id") == BIG["id"] and entry.get("needs_gb"):
            needs = entry["needs_gb"]
    return {"id": BIG["id"], "label": BIG["label"], "needs_gb": needs, "available": os.path.isfile(BIG["exe"])}


def swap_ready():
    try:
        with urllib.request.urlopen(BIG["url"] + "/v1/models", timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_swap():
    """The chat launcher's model server, started (with no window) if it is not running."""
    if swap_ready():
        return True
    if not os.path.isfile(BIG["exe"]):
        return False
    os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
    out = open(os.path.join(HERE, "logs", "llama-swap.log"), "a", encoding="utf-8")
    subprocess.Popen([BIG["exe"], "-config", BIG["config"], "-listen", "127.0.0.1:9292"], cwd=os.path.dirname(BIG["config"]),
                     stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | sysinfo.NO_WINDOW)
    for _ in range(60):
        time.sleep(0.5)
        if swap_ready():
            return True
    return False


def plan_with_big_model(text, answers, think, history, turn, lineup, agents, computer):
    """Make the plan with the big model. Returns what foreman.plan returns."""
    state = servers.read_state()
    if state:
        # A swarm is up. Its own model looks first: if this is a follow-up it can answer from the conversation,
        # that is the answer and nothing is stopped or loaded.
        turn["stage"] = "Checking whether this needs a new job"
        first = foreman.plan(text, answers, think, history=history)
        if first.get("ok") and first.get("answer"):
            turn.pop("stage", None)
            return first
        lineup, agents, computer = state["lineup"], state["agents"], bool(state.get("vision"))
        turn["stage"] = f"Stopping the swarm so {BIG['label']} fits on the graphics card"
        turn["thought"] = ""
        run_script(["servers.py", "down"])
    result = {"ok": False, "error": "planning did not start"}
    try:
        turn["stage"] = f"Loading {BIG['label']} to make the plan"
        if not ensure_swap():
            result = {"ok": False, "error": f"The model server for {BIG['label']} did not start, so the plan could not be made with it. "
                                            "Choose the swarm's own model under Who makes the plan."}
        else:
            turn["stage"] = f"{BIG['label']} is working out the plan"
            result = foreman.plan(text, answers, think, history=history,
                                  planner={"url": BIG["url"], "label": BIG["label"], "model_name": BIG["id"], "slots": agents,
                                           "vision": computer, "max_tokens": 14000})
    finally:
        turn["stage"] = f"Unloading {BIG['label']} and starting the swarm"
        before = (sysinfo.gpu() or {}).get("used_gb", 0)
        try:
            urllib.request.urlopen(BIG["url"] + "/unload", timeout=60).close()
        except Exception as exc:
            log(f"could not ask the model server to unload: {exc!r}")
        for _ in range(40):                      # the graphics memory is given back a moment after the unload
            if (sysinfo.gpu() or {}).get("used_gb", 0) < max(6, before - 8):
                break
            time.sleep(0.5)
        code = run_script(["servers.py", "up", lineup, str(agents)] + (["--vision"] if computer else []))
        turn.pop("stage", None)
        if code != 0:
            log("the swarm did not start again after planning; see the lines above")
    return result


def team_summary(name):
    """How the swarm worked as a unit on a job: one headline and one short line per step, saying who did it,
    how many tries it took, and what the scripted check and the reviewer each did. Put together by this code
    from the job's own records (state.json and the trace files); no model writes it, so it cannot be padded
    or wrong about what happened."""
    state = read_json(os.path.join(JOBS, name, "run", "state.json"))
    if not state or not state.get("nodes"):
        return None
    titles = job_titles(name)
    order = [node["id"] for node in _JOB_CACHE.get(name, (None, {}, []))[2] if node["id"] in state["nodes"]] or list(state["nodes"])
    try:
        labels = {key: model["label"] for key, model in servers.load_config()["models"].items()}
    except Exception:
        labels = {}
    times = lambda n: "once" if n == 1 else "twice" if n == 2 else f"{n} times"
    clock = lambda s: f"{int(s)} s" if s < 90 else f"{s / 60:.1f} min"
    rows, clean, check_back, review_back, unfinished = [], 0, 0, 0, 0
    for node_id in order:
        entry, title = state["nodes"][node_id], str(titles.get(node_id, node_id)).rstrip(". ")
        attempts = entry.get("attempts") or []
        if not attempts:
            if entry.get("status") in ("escalated", "blocked"):
                unfinished += 1
                rows.append(f"{title}: not done ({str(entry.get('why') or entry['status'])[:100]}).")
            continue
        checks, reviews, saw, gap = 0, 0, "", ""
        for attempt in attempts:
            try:
                with open(os.path.join(JOBS, name, "run", "trace", f"{node_id}.a{attempt['n']}.jsonl"), encoding="utf-8") as handle:
                    for line in handle:
                        try:
                            event = json.loads(line)
                        except ValueError:
                            continue
                        if event.get("event") != "check" or event.get("passed"):
                            continue
                        feedback = str(event.get("feedback") or "").strip()
                        if feedback.startswith("A reviewer found these gaps"):
                            reviews += 1
                            gap = gap or next((l.strip("- ").strip() for l in feedback.splitlines()[1:] if l.strip()), "")
                        else:
                            checks += 1
                            saw = saw or (feedback.splitlines() or [""])[0]
            except OSError:
                pass
        last = attempts[-1]
        who = labels.get(last.get("model"), last.get("model", "?"))
        agent = f"Agent {str(last['agent']).lstrip('w')}, " if last.get("agent") else ""
        bits = [f"{agent}{who}, {len(attempts)} tr{'y' if len(attempts) == 1 else 'ies'}, {clock(entry.get('seconds', 0))}"]
        if len({a.get('model') for a in attempts}) > 1:
            bits.append(f"{labels.get(attempts[0].get('model'), attempts[0].get('model'))} could not finish it, so {who} took over")
        if checks:
            bits.append(f"the scripted check sent it back {times(checks)}" + (f" ({saw[:90]})" if saw else ""))
        passed_by = re.search(r"judge \((.+?)\) passed it", str(entry.get("evidence") or ""))
        if reviews:
            bits.append(f"the reviewer asked for fixes {times(reviews)}" + (f" ({gap[:90]})" if gap else "") +
                        (f", then {passed_by.group(1)} passed it" if passed_by else ""))
        elif passed_by:
            bits.append(f"reviewed and passed by {passed_by.group(1)}")
        elif "review skipped" in str(entry.get("evidence") or ""):
            bits.append("review skipped (" + str(entry["evidence"]).split("review skipped:", 1)[1].strip()[:70] + ")")
        if entry.get("status") != "done":
            unfinished += 1
            bits.append(f"NOT finished: {str(entry.get('why') or '')[:100]}")
        elif len(attempts) == 1 and not checks and not reviews:
            clean += 1
        check_back += checks
        review_back += reviews
        rows.append(f"{title}: " + "; ".join(bits) + ".")
    headline = (f"{len(order)} step{'' if len(order) == 1 else 's'} · {clean} needed no corrections · the scripted check sent work back "
                f"{times(check_back) if check_back else '0 times'} · the reviewer asked for fixes {times(review_back) if review_back else '0 times'}" +
                (f" · {unfinished} not finished" if unfinished else ""))
    return {"headline": headline, "rows": rows[:60], "more": max(0, len(rows) - 60)}


_TEAM_CACHE = {}
ARCHIVE = os.path.join(HERE, "conversations")
ARCHIVE_NAME = re.compile(r"\d{8}-\d{6}\.json")


def conversation_list():
    """Earlier conversations (kept by New conversation), newest first, for the side panel."""
    out = []
    try:
        names = sorted((n for n in os.listdir(ARCHIVE) if ARCHIVE_NAME.fullmatch(n)), reverse=True)
    except OSError:
        return out
    for name in names[:40]:
        turns = read_json(os.path.join(ARCHIVE, name))
        if not isinstance(turns, list) or not turns:
            continue
        first = next((str(t.get("said") or "") for t in turns if isinstance(t, dict) and t.get("said")), "")
        when = f"{name[0:4]}-{name[4:6]}-{name[6:8]} {name[9:11]}:{name[11:13]}"
        out.append({"name": name, "title": " ".join(first.split())[:70] or "Conversation", "when": when, "turns": len(turns)})
    return out


def open_conversation(name):
    """Bring an earlier conversation back as the current one. The current one is kept first, so nothing is
    lost, and the one brought back leaves the kept list (it is the current conversation again)."""
    if not ARCHIVE_NAME.fullmatch(str(name or "")):
        return {"ok": False, "error": "no such conversation"}
    if any(turn.get("status") == "thinking" for turn in TURNS):
        return {"ok": False, "error": "The foreman is still planning. Wait for it, then open the other conversation."}
    proc = STATE["job_proc"]
    if proc and proc.poll() is None:
        return {"ok": False, "error": "A job is running. Wait for it or stop it, then open the other conversation."}
    path = os.path.join(ARCHIVE, name)
    saved = read_json(path)
    if not isinstance(saved, list) or not saved:
        return {"ok": False, "error": "That conversation could not be read."}
    if TURNS:
        os.makedirs(ARCHIVE, exist_ok=True)
        servers.write_json(os.path.join(ARCHIVE, time.strftime("%Y%m%d-%H%M%S") + ".json"), TURNS)
    del TURNS[:]
    _TURN_CACHE.clear()
    TURNS.extend(turn for turn in saved[-40:] if isinstance(turn, dict) and "id" in turn)
    servers.write_json(TURNS_FILE, TURNS[-40:])      # written first; only then is the kept copy removed
    try:
        os.remove(path)
    except OSError:
        pass
    log(f"opened the earlier conversation {name}")
    return {"ok": True}


# ----------------------------------------------------------------------------- persistent mode
# A persistent job (persist.py) belongs to the conversation: its turns carry the job's id. One runner thread
# carries the job on, round after round; the job's state is on disk, so a panel that is started again finds
# it and carries on.
MISSIONS = {}                                       # id -> persist.Mission (the one object the runner also holds)
MISSION = {"runner": None, "thread": None}
_PROGRESS_CACHE = {}


def mission_by_id(mid):
    if not mid or not re.fullmatch(r"[\w.-]{1,60}", str(mid)):
        return None
    if mid not in MISSIONS:
        mission = persist.Mission(os.path.join(persist.ROOT, mid))
        if not mission.exists():
            return None
        MISSIONS[mid] = mission
    return MISSIONS[mid]


def current_mission():
    """This conversation's persistent job, if it has one."""
    return mission_by_id(next((turn["mission"] for turn in reversed(TURNS) if turn.get("mission")), None))


def mission_active():
    mission = current_mission()
    return bool(mission and mission.active)


class PanelOps(persist.Ops):
    """The persistent job's hands, wired to this panel: the window shows the swarm starting, the round's agents
    and the report as they happen."""

    def __init__(self, mission):
        super().__init__(JOBS)
        self.mission = mission

    def log(self, text):
        log("persistent job: " + text)

    def start_swarm(self, lineup, agents, vision):
        for _ in range(360):                       # the panel may be in the middle of starting or stopping a swarm
            with LOCK:
                if not STATE["busy"]:
                    STATE["busy"] = "starting the swarm"
                    break
            time.sleep(0.5)
        else:
            return False, "the panel was busy with something else"
        try:
            code = run_script(["servers.py", "up", str(lineup), str(agents)] + (["--vision"] if vision else []))
        finally:
            with LOCK:
                STATE["busy"] = None
        why = next((line.split("  ", 1)[-1] for line in reversed(STATE["log"][-14:])
                    if re.search(r"NOT STARTED|FAILED|missing|unknown", line)), "")
        return code == 0, " ".join(why.split())[:240]

    def stop_swarm(self):
        for _ in range(360):
            with LOCK:
                if not STATE["busy"]:
                    STATE["busy"] = "restarting the swarm with computer use"
                    break
            time.sleep(0.5)
        else:
            return
        try:
            run_script(["servers.py", "down"])
        finally:
            with LOCK:
                STATE["busy"] = None

    def history(self):
        return conversation_history(limit=3, without_mission=self.mission.id)

    def started(self, proc, name):
        STATE["job_proc"], STATE["job_name"] = proc, name

    def ended(self, mission, text):
        turn = next((t for t in reversed(TURNS) if t.get("status") == "persistent" and t.get("mission") == mission.id), None)
        if turn is not None:
            turn.update(response=text, ended=time.time(), last_round=len(mission.state.get("rounds", [])))
            save_turns()


def launch_runner(mission):
    runner = persist.Runner(mission, PanelOps(mission))
    thread = threading.Thread(target=runner.loop, daemon=True)
    MISSION.update(runner=runner, thread=thread)
    thread.start()


def stop_mission():
    """Stop this conversation's persistent job for good (the user pressed Stop). True when there was one running."""
    mission = current_mission()
    if not mission or not mission.active:
        return False
    runner = MISSION.get("runner")
    persist.stop_job(mission, runner, runner.ops if runner else PanelOps(mission))
    log("the persistent job was stopped; what its rounds finished is kept in " + mission.dir)
    return True


def resume_mission():
    """At start-up: a persistent job that was cut off (the panel closed, the PC restarted) carries on."""
    mission = current_mission()
    if mission and mission.active:
        log(f"carrying on the persistent job {mission.id} from where it was ({mission.state.get('phase')}, "
            f"round {len(mission.state.get('rounds', []))})")
        launch_runner(mission)
    else:
        persist.autostart(False)      # no job to carry on: nothing of ours stays in Windows' start-up list


def start_persistent(text, body):
    """Persistent is on and the user sent a message: a new persistent job, or more for the one this conversation
    already finished (everything it found is still to hand)."""
    state = servers.read_state()
    if state:
        # a swarm is up: the job uses it. Computer use is the exception: if he has that switch on and this swarm
        # was started without it, the job starts the swarm again with it before its first round.
        lineup, agents, computer = state["lineup"], state["agents"], bool(state.get("vision")) or bool(body.get("computer"))
    else:
        lineup, agents, computer = str(body.get("lineup")), body.get("agents"), bool(body.get("computer"))
        if lineup not in servers.load_config()["lineups"] or not isinstance(agents, int) or not 1 <= agents <= 6:
            return {"ok": False, "error": "start the swarm first"}
    if any(turn.get("status") == "thinking" for turn in TURNS):
        return {"ok": False, "error": "the foreman is still planning; wait for it, then send this again"}
    proc = STATE["job_proc"]
    if proc and proc.poll() is None:
        return {"ok": False, "error": "A job is running. Wait for it or stop it, then start the persistent job."}
    try:
        hours = max(0.0, min(float(body.get("hours") or 0), 24 * 60))
    except (TypeError, ValueError):
        hours = 0.0
    mission = current_mission() or persist.Mission.new(persist.ROOT)
    mission.hear(text)
    mission.begin(hours=hours, lineup=lineup, agents=agents, vision=computer, autostart_on=body.get("autostart") is not False, said=text)
    MISSIONS[mission.id] = mission
    TURNS.append({"id": int(time.time() * 1000), "said": text, "request": text, "status": "persistent", "mission": mission.id,
                  "first_round": mission.state["first_round"], "started": time.time()})
    save_turns()
    if mission.state.get("autostart"):
        persist.autostart(True)
    left = mission.time_left()
    log(f"persistent job {mission.id} started" + (f", for {persist.spell_time(left)}" if left else ", until it is done") + ": " + text[:120])
    launch_runner(mission)
    return {"ok": True, "persistent": True}


def added_reply(mission):
    """The line the user gets back when he says something while a persistent job runs. Put together by this code
    from the job's own record: it is exact, and it does not take a model away from the agents."""
    st = mission.state
    rounds = st.get("rounds", [])
    done = sum(r.get("done", 0) for r in rounds if r.get("ended"))
    now = mission.stage or (f"Round {len(rounds)} is under way" if rounds else "The first round is being planned")
    left = mission.time_left()
    return ("**Added to the job.** The agents already at work finish their step as it was given; the foreman and the supervisor "
            "read this from the next round on.\n\n"
            f"Where it stands: {now.rstrip('.')}. {sum(1 for r in rounds if r.get('ended'))} round(s) finished, {done} steps passed, "
            f"{st.get('findings', 0)} finished file(s) kept" + (f", {persist.spell_time(left)} left" if left else "") + ".")


def job_progress(job):
    """How one round's job stands right now, for the progress line: counts from its record, the clock from its live file."""
    run_dir = os.path.join(JOBS, job, "run")
    live = read_json(os.path.join(run_dir, "live.json"))
    running = bool(live and time.time() - live.get("time", 0) < 4)
    path = os.path.join(run_dir, "state.json")
    stamp = os.path.getmtime(path) if os.path.exists(path) else 0
    cached = _PROGRESS_CACHE.get(job)
    if not cached or cached[0] != stamp:
        counts, state = {}, read_json(path) or {"nodes": {}}
        for entry in state["nodes"].values():
            counts[entry["status"]] = counts.get(entry["status"], 0) + 1
        cached = (stamp, {"total": len(state["nodes"]), "done": counts.get("done", 0), "working": counts.get("running", 0),
                          "sent_back": counts.get("escalated", 0), "tokens": sum(e["tokens"] for e in state["nodes"].values())})
        _PROGRESS_CACHE[job] = cached
    return dict(cached[1], running=running, started=(live or {}).get("started"), now=(live or {}).get("time"),
                note=(live or {}).get("note", "") if running else "")


def turn_view(turn):
    """A turn as the page shows it: what was said, the plan, how the run stands, and the written response."""
    view = {key: turn.get(key) for key in ("id", "said", "status", "started", "thought", "text", "questions",
                                           "steps", "planner", "job", "error", "request", "stage", "more")}
    if turn.get("status") == "persistent":
        # A persistent job: its rounds (the ones this message set going), the supervisor's rulings, and the report.
        view["response"] = turn.get("response")
        mission = mission_by_id(turn.get("mission"))
        if mission:
            mv = mission.view()
            first, last = turn.get("first_round", 1), turn.get("last_round")
            mv["rounds"] = [r for r in mv["rounds"] if r["n"] >= first and (not last or r["n"] <= last)]
            live = bool(mission.active and not turn.get("response"))
            mv["live"] = live
            if live and mv["rounds"] and mission.state.get("phase") == "run":
                view["run"] = job_progress(mv["rounds"][-1]["job"])
            if not live:
                mv["stage"], mv["draft"] = "", ""
            # What he said while it worked sits inside this turn, in the order it happened (not under the live line).
            later = [t.get("started", 0) for t in TURNS if t.get("status") == "persistent" and t.get("mission") == mission.id
                     and t.get("started", 0) > turn.get("started", 0)]
            mv["added"] = [{"at": t.get("started", 0), "said": t.get("said", ""), "response": t.get("response", "")} for t in TURNS
                           if t.get("added") and t.get("mission") == mission.id and t.get("started", 0) >= turn.get("started", 0)
                           and (not later or t.get("started", 0) < min(later))]
            view["mission"] = mv
        return view
    if turn.get("status") == "answered":
        view["response"] = turn.get("response")
    job = turn.get("job")
    if not job or turn.get("status") != "ran":
        return view
    run_dir = os.path.join(JOBS, job, "run")
    live = read_json(os.path.join(run_dir, "live.json"))
    running = bool(live and time.time() - live.get("time", 0) < 4)
    paths = [os.path.join(run_dir, name) for name in ("state.json", "RESPONSE.md")]
    stamps = tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in paths)
    cached = _TURN_CACHE.get(turn["id"])
    if not cached or cached[0] != stamps:
        state = read_json(paths[0]) or {"nodes": {}}
        counts = {}
        for entry in state["nodes"].values():
            counts[entry["status"]] = counts.get(entry["status"], 0) + 1
        response = None
        # only a response written after this turn's run began belongs to this turn
        if stamps[1] and stamps[1] >= turn.get("ran", 0) - 1:
            try:
                with open(paths[1], encoding="utf-8") as handle:
                    response = handle.read(40_000)
            except OSError:
                response = None
        cached = (stamps, {"total": len(state["nodes"]), "done": counts.get("done", 0),
                           "working": counts.get("running", 0), "sent_back": counts.get("escalated", 0),
                           "tokens": sum(e["tokens"] for e in state["nodes"].values())}, response)
        _TURN_CACHE[turn["id"]] = cached
    # How the swarm did it: worked out once the job has ended, and again only if its record changes. (Kept apart
    # from the cache above: that one is filled while the job still counts as running, when there is no summary yet.)
    team = None
    if not running and stamps[0]:
        held = _TEAM_CACHE.get(job)
        if not held or held[0] != stamps[0]:
            held = (stamps[0], team_summary(job))
            _TEAM_CACHE[job] = held
        team = held[1]
    view.update(run=dict(cached[1], running=running, started=(live or {}).get("started"), now=(live or {}).get("time"),
                         note=(live or {}).get("note", "") if running else ""),
                response=cached[2], draft=(live or {}).get("draft", "") if running else "", team=team)
    return view


def full_state(selected_job):
    config = servers.load_config()
    plans = {name: {str(n): servers.plan(config, name, n) for n in range(1, 7)} for name in config["lineups"]}
    lineups = {name: {"label": spec["label"], "blurb": spec["blurb"], "tag": spec.get("tag", ""),
                      "pick_when": spec.get("pick_when", ""), "gives_up": spec.get("gives_up", ""),
                      "custom": spec.get("custom"),
                      "roles": {role: {"model": config["models"][r["model"]]["label"], "slots": r["slots"]}
                                for role, r in spec["roles"].items()}}
               for name, spec in config["lineups"].items()}
    models = {key: {"label": m["label"], "publisher": m["publisher"]} for key, m in config["models"].items()}
    with LOCK:
        data = {"sys": STATE["sys"], "status": STATE["status"], "busy": STATE["busy"], "log": STATE["log"][-60:],
                "active_job": STATE["job_name"]}
    data["voice"] = voice_available()
    data["big_planner"] = big_planner_info()
    # things said while a persistent job worked are shown inside that job's turn, so they are not turns of their own here
    data["turns"] = [turn_view(turn) for turn in [t for t in TURNS if not t.get("added")][-12:]]
    mission = current_mission()
    if mission:      # the line above the box: how this conversation's persistent job is doing
        st, rounds = mission.state, mission.state.get("rounds", [])
        data["mission"] = {"id": mission.id, "active": mission.active, "status": st.get("status"), "stage": mission.stage,
                           "until": st.get("until"), "worked_s": st.get("worked_s", 0), "rounds": len(rounds),
                           "steps": sum(r.get("done", 0) for r in rounds if r.get("ended")), "findings": st.get("findings", 0),
                           "last_check": st.get("last_check"), "waiting": st.get("waiting", 0), "end_reason": st.get("end_reason"),
                           "report": os.path.isfile(mission.path("report.md"))}
    else:
        data["mission"] = None
    thinking = next((turn for turn in TURNS if turn.get("status") == "thinking"), None)
    data["plan"] = {"status": "thinking", "request": thinking["request"], "started": thinking["started"],
                    "thought": thinking["thought"]} if thinking else None
    if not data["active_job"]:   # a job started outside the panel (by Claude, or from a terminal) still shows up
        for name in job_names():
            live = read_json(os.path.join(JOBS, name, "run", "live.json"))
            if live and time.time() - live.get("time", 0) < 4:
                data["active_job"] = name
                break
    data.update({"plans": plans, "lineups": lineups, "models": models, "jobs": job_names(),
                 "safety_gb": servers.SAFETY_GB,
                 "job": job_view(selected_job or STATE["job_name"])})
    return data


def background(label, func):
    def work():
        try:
            func()
        except Exception as exc:
            log(f"{label} failed: {exc!r}")
        finally:
            with LOCK:
                STATE["busy"] = None
    with LOCK:
        if STATE["busy"]:
            return False
        STATE["busy"] = label
    threading.Thread(target=work, daemon=True).start()
    return True


def run_script(args):
    """Run one of our own scripts and copy its output into the panel log."""
    proc = subprocess.Popen([sys.executable, "-I"] + args, cwd=HERE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                            creationflags=sysinfo.NO_WINDOW)
    for line in proc.stdout:
        log(line.rstrip())
    return proc.wait()


def stop_job():
    proc = STATE["job_proc"]
    if proc and proc.poll() is None:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                       creationflags=sysinfo.NO_WINDOW)
        log(f"job '{STATE['job_name']}' stopped; its state is saved and it resumes where it left off")


# ----------------------------------------------------------------------------- watching the sandbox computer
# Computer tasks run on NOCA's sandbox desktop, which has a viewer at this address. It asks for a password that
# lives inside the sandbox; the user asked (2026-12-22) for a button that opens it without typing that.
VIEWER = "http://127.0.0.1:6080"
EDGE_PLACES = [os.path.join(os.environ.get(var, ""), "Microsoft", "Edge", "Application", "msedge.exe")
               for var in ("ProgramFiles(x86)", "ProgramFiles")]


def viewer_up():
    try:
        socket.create_connection(("127.0.0.1", 6080), timeout=1.5).close()
        return True
    except OSError:
        return False


def viewer_password():
    """The sandbox desktop's viewer password, or "" when it cannot be read."""
    try:
        done = subprocess.run(["wsl.exe", "-d", "noca-target", "-u", "root", "--", "/usr/local/sbin/noca-vnc-password"],
                              capture_output=True, text=True, timeout=20, creationflags=sysinfo.NO_WINDOW, stdin=subprocess.DEVNULL)
        word = (done.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    return word if re.fullmatch(r"[A-Za-z0-9]{4,40}", word) else ""


def open_window(url):
    """A web address in its own window with no address bar (Edge, like the panel itself), else the usual browser."""
    edge = next((place for place in EDGE_PLACES if os.path.isfile(place)), None)
    if edge:
        subprocess.Popen([edge, f"--app={url}", "--window-size=1320,900"], creationflags=sysinfo.NO_WINDOW)
    else:
        os.startfile(url)


def watch_computer(where=None, up=None, password=None, opener=None):
    """Open the screen the agents' computer tasks run on, to watch only (the mouse and keys in that window do nothing,
    so watching cannot disturb a task). The four arguments are for the test; left out, the real things are used."""
    if where is None:
        where = (read_json(os.path.join(HERE, "run", "noca.json")) or {}).get("where")      # the computer bridge's record
    if where == "real-pc":
        return {"ok": False, "error": "Computer tasks are set to run on your real PC, so they happen on this screen. There is no separate "
                                      "desktop to watch."}
    if not (viewer_up() if up is None else up):
        return {"ok": False, "error": "The sandbox computer is not running, so there is nothing to watch yet. It starts when a swarm is "
                                      "started with Computer use switched on."}
    word = viewer_password() if password is None else password
    url = f"{VIEWER}/vnc.html?autoconnect=1&resize=scale&view_only=1" + (f"&password={word}" if word else "")
    try:
        (opener or open_window)(url)
    except OSError as exc:
        return {"ok": False, "error": f"The viewer window could not be opened: {exc}"}
    log("opened the sandbox computer's viewer (watch only)" + ("" if word else "; its password could not be read"))
    return {"ok": True, "note": "The sandbox computer is open in its own window. It is for watching: clicks and keys there do nothing." if word else
            "The sandbox computer's viewer is open, but its password could not be read, so it will ask you for it. The password is printed by: "
            "wsl -d noca-target -u root -- /usr/local/sbin/noca-vnc-password"}


# ----------------------------------------------------------------------------- files attached to a message
# The + button, a paste or a drop. The file is kept in attachments\<batch>\ and its full path is added to the message,
# which is how the foreman is allowed to give the agents a folder to read (a path the person gave). Agents read text.
ATTACH = os.path.join(HERE, "attachments")
ATTACH_MAX = 25_000_000


def save_attachment(name, batch, data):
    """Keep one attached file. Returns {"ok", "path", "folder", "name", "size", "readable"} or {"ok": False, "error"}."""
    if not data:
        return {"ok": False, "error": "that file is empty"}
    if len(data) > ATTACH_MAX:
        return {"ok": False, "error": f"that file is over {ATTACH_MAX // 1_000_000} MB"}
    if not re.fullmatch(r"\d{10,16}", str(batch or "")):
        return {"ok": False, "error": "bad batch"}
    safe = re.sub(r"[^A-Za-z0-9._ ()-]", "_", os.path.basename(str(name or "").replace("\\", "/")))[:120].strip(" .") or "file"
    if safe.split(".")[0].upper() in ("CON", "PRN", "AUX", "NUL") or re.fullmatch(r"(?i)(COM|LPT)\d(\..*)?", safe):
        safe = "_" + safe                              # names Windows keeps for devices
    folder = os.path.join(ATTACH, time.strftime("%Y%m%d-") + str(batch))
    os.makedirs(folder, exist_ok=True)
    stem, ext = os.path.splitext(safe)
    path, n = os.path.join(folder, safe), 1
    while os.path.exists(path):                        # a second file of the same name in one message
        n += 1
        path = os.path.join(folder, f"{stem} ({n}){ext}")
    with open(path, "wb") as handle:
        handle.write(data)
    head = data[:20000]
    try:
        head.decode("utf-8")
        readable = b"\0" not in head
    except UnicodeDecodeError as exc:
        readable = b"\0" not in head and exc.start > len(head) - 4      # only a character cut in half at the end
    log(f"attached: {path} ({len(data):,} bytes" + ("" if readable else ", not text") + ")")
    return {"ok": True, "path": path, "folder": folder, "name": os.path.basename(path), "size": len(data), "readable": readable}


def action(name, body):
    if name == "watch":
        return watch_computer()
    if name == "start":
        lineup, agents = str(body.get("lineup")), int(body.get("agents", 0))
        if lineup not in servers.load_config()["lineups"] or not 1 <= agents <= 6:
            return {"ok": False, "error": "bad lineup or agent count"}
        vision = ["--vision"] if body.get("computer") else []
        log(f"starting lineup '{lineup}' with {agents} agent(s)" + (", computer use on" if vision else ""))
        return {"ok": background("starting the swarm",
                                 lambda: run_script(["servers.py", "up", lineup, str(agents)] + vision))}
    if name == "custom":
        # Remember a custom pick. Only models listed in lineups.json can be chosen; servers.py checks it.
        try:
            lineup = servers.save_custom({key: body.get(key) for key in ("worker", "second", "judge")})
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        log(f"custom swarm set: {lineup['blurb']}")
        return {"ok": True}
    if name == "plan":
        # The foreman: The user's own words -> a job. Runs in the background; the page shows it thinking.
        text = str(body.get("text") or "").strip()[:8000]
        if not text:
            return {"ok": False, "error": "say what you want first"}
        mission = current_mission()
        if mission and mission.active:
            # A persistent job is running: whatever he types is an addition to it. It carries on; it does not start
            # again and it does not stop.
            mission.hear(text)
            TURNS.append({"id": int(time.time() * 1000), "said": text, "request": text, "status": "answered", "mission": mission.id,
                          "added": True, "started": time.time(), "response": added_reply(mission)})
            save_turns()
            log("added to the persistent job: " + text[:120])
            return {"ok": True, "added": True}
        thinking = next((turn for turn in TURNS if turn.get("status") == "thinking"), None)
        if thinking:
            # He said more while the foreman was still planning. It is part of the same request: the foreman plans
            # again with both. Nothing has been run yet, so all that is lost is the seconds it had thought.
            thinking.setdefault("more", []).append(text)
            save_turns()
            log("added while the foreman was planning: " + text[:120])
            return {"ok": True, "added": True}
        if body.get("persistent"):
            return start_persistent(text, body)
        big = body.get("planner") == "big"
        lineup, agents, computer = str(body.get("lineup")), body.get("agents"), bool(body.get("computer"))
        if big and not servers.read_state():
            # no swarm yet: the big model plans first, then the swarm picked in the page is started
            if lineup not in servers.load_config()["lineups"] or not isinstance(agents, int) or not 1 <= agents <= 6:
                return {"ok": False, "error": "bad lineup or agent count"}
            if STATE["busy"]:
                return {"ok": False, "error": "the swarm is being started or stopped; try again in a moment"}
        elif not servers.read_state():
            return {"ok": False, "error": "start the swarm first"}
        if big and not os.path.isfile(BIG["exe"]):
            return {"ok": False, "error": "the big model's server is not installed on this PC"}
        if any(turn.get("status") == "thinking" for turn in TURNS):
            return {"ok": False, "error": "the foreman is already planning"}
        proc = STATE["job_proc"]
        if big and proc and proc.poll() is None:
            return {"ok": False, "error": "A job is running, and planning with the big model would stop the swarm under it. "
                                          "Wait for the job, or choose the swarm's own model under Who makes the plan."}
        answers = str(body.get("answers") or "").strip()[:2000]
        # One turn of the conversation: what the user said, then the plan, the run and the response.
        plan = {"id": int(time.time() * 1000), "said": answers or text, "request": text, "status": "thinking",
                "started": time.time(), "thought": ""}
        TURNS.append(plan)
        save_turns()

        def think(kind, piece):
            if kind == "thinking":
                plan["thought"] = (plan["thought"] + piece)[-1500:]

        history = conversation_history(exclude=plan["id"])

        def work():
            try:
                for _ in range(6):
                    more = list(plan.get("more") or [])
                    request = text if not more else (text + "\n\nADDED BY THE USER WHILE YOU WERE PLANNING (part of the same request):\n"
                                                     + "\n".join(f"- {line}" for line in more))
                    plan["request"] = request
                    if big:
                        with LOCK:
                            STATE["busy"] = f"planning with {BIG['label']}"
                        try:
                            result = plan_with_big_model(request, answers, think, history, plan, lineup, agents, computer)
                        finally:
                            with LOCK:
                                STATE["busy"] = None
                    else:
                        result = foreman.plan(request, answers, think, history=history)
                    if len(plan.get("more") or []) == len(more):
                        break
                    # he said more while this plan was being made: it was made without it, so plan again
                    plan["thought"] = ""
                    log("planning again with what he added")
                if result["ok"] and result.get("answer"):
                    # a follow-up it could answer from the conversation: no agents needed
                    opened = [open_path(path) for path in (result.get("open") or [])[:5]]
                    plan.update(status="answered", response=result["answer"] +
                                ("\n\n" + "\n".join(f"- {line}" for line in opened) if opened else "") +
                                "\n\n---\n*Answered by " + result["planner"] + " from this conversation. No agents were needed.*")
                elif result["ok"]:
                    plan.update(status="ready", job=foreman.save(result), text=result["text"],
                                questions=result["plan"].get("questions") or [], steps=len(result["job"]["nodes"]),
                                planner=result["planner"])
                    log(f"foreman planned '{plan['job']}': {plan['steps']} step(s)")
                else:
                    plan.update(status="failed", error=result["error"])
            except Exception as exc:
                plan.update(status="failed", error=repr(exc))
            save_turns()
        threading.Thread(target=work, daemon=True).start()
        log("foreman is planning: " + text[:120])
        return {"ok": True}
    if name in ("plan-clear", "plan-run"):
        wanted = body.get("turn")
        plan = next((turn for turn in reversed(TURNS) if turn.get("status") == "ready"
                     and (wanted is None or turn["id"] == wanted)), None)
        if not plan:
            return {"ok": False, "error": "there is no finished plan to act on"}
        if name == "plan-clear":
            plan["status"] = "dropped"
            save_turns()
            return {"ok": True}
        if mission_active():
            return {"ok": False, "error": "A persistent job is running. Stop it, or let it finish, before running another plan."}
        result = action("run-job", {"job": plan["job"], "turn": plan["id"]})
        if result.get("ok"):
            plan.update(status="ran", ran=time.time())
            save_turns()
        return {**result, "job": plan["job"]}
    if name == "open":
        message = open_path(body.get("path"), reveal=bool(body.get("reveal")))
        log(message)
        return {"ok": True, "message": message}
    if name == "new-conversation":
        # Start fresh: the old conversation is kept in conversations\ and the foreman forgets it.
        if any(turn.get("status") == "thinking" for turn in TURNS):
            return {"ok": False, "error": "the foreman is still planning; wait for it or let it finish first"}
        if mission_active():
            return {"ok": False, "error": "A persistent job is running in this conversation. Stop it, or let it finish, then start a new one."}
        if TURNS:
            folder = os.path.join(HERE, "conversations")
            os.makedirs(folder, exist_ok=True)
            servers.write_json(os.path.join(folder, time.strftime("%Y%m%d-%H%M%S") + ".json"), TURNS)
        del TURNS[:]
        save_turns()
        log("new conversation started; the earlier one is saved in conversations\\")
        return {"ok": True}
    if name == "open-conversation":
        if mission_active():
            return {"ok": False, "error": "A persistent job is running. Stop it, or let it finish, then open the other conversation."}
        return open_conversation(body.get("name"))
    if name == "persist-stop":
        return {"ok": True, "stopped": stop_mission()}
    if name == "open-mission":
        mission = current_mission()
        if not mission:
            return {"ok": False, "error": "This conversation has no persistent job yet."}
        subprocess.Popen(["explorer", mission.dir])
        return {"ok": True}
    if name == "stop":
        def work():
            stop_mission()      # or the job would start the swarm again
            stop_job()
            run_script(["servers.py", "down"])
        return {"ok": background("stopping the swarm", work)}
    if name == "unload-chat":
        def work():
            with urllib.request.urlopen("http://127.0.0.1:9292/unload", timeout=30) as resp:
                log(f"chat server asked to unload its model: HTTP {resp.status}")
        return {"ok": background("unloading the chat model", work)}
    if name == "run-job":
        job = str(body.get("job"))
        if job not in job_names():
            return {"ok": False, "error": "no such job"}
        proc = STATE["job_proc"]
        if proc and proc.poll() is None:
            return {"ok": False, "error": "a job is already running"}
        if mission_active():
            return {"ok": False, "error": "A persistent job is running. Stop it, or let it finish, before running another job."}
        if not servers.read_state():
            return {"ok": False, "error": "start the swarm first"}
        run_dir = os.path.join(JOBS, job, "run")
        os.makedirs(run_dir, exist_ok=True)
        args = [sys.executable, "-I", "hive.py", "run", os.path.join(JOBS, job)]
        if body.get("retry_escalated"):
            args.append("--retry-escalated")
        console = open(os.path.join(run_dir, "console.log"), "a", encoding="utf-8")
        STATE["job_proc"] = subprocess.Popen(args, cwd=HERE, stdout=console, stderr=subprocess.STDOUT,
                                             stdin=subprocess.DEVNULL, creationflags=sysinfo.NO_WINDOW)
        STATE["job_name"] = job
        log(f"job '{job}' started (console: jobs\\{job}\\run\\console.log)")
        if not body.get("turn"):     # started from the Jobs row: it gets its own turn in the conversation
            TURNS.append({"id": int(time.time() * 1000), "said": f"Run the ready-made job \"{job}\".", "request": "",
                          "status": "ran", "job": job, "ran": time.time(), "started": time.time()})
            save_turns()
        return {"ok": True}
    if name == "stop-job":
        if not stop_mission():      # a persistent job's round is stopped by stopping the job (else it would plan the next round)
            stop_job()
        return {"ok": True}
    if name == "open-folder":
        job = str(body.get("job"))
        if job not in job_names():
            return {"ok": False, "error": "no such job"}
        target = os.path.join(JOBS, job, "run")
        subprocess.Popen(["explorer", target if os.path.isdir(target) else os.path.join(JOBS, job)])
        return {"ok": True}
    return {"ok": False, "error": "unknown action"}


class Handler(BaseHTTPRequestHandler):
    server_version = "hive-panel"

    def log_message(self, *_args):
        pass

    def allowed(self, need_token):
        if self.headers.get("Host") not in HOSTS:
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in {f"http://{host}" for host in HOSTS}:
            return False
        return not need_token or secrets.compare_digest(self.headers.get("X-Hive-Token", ""), TOKEN)

    def send(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        params = dict(part.split("=", 1) for part in query.split("&") if "=" in part)
        if path == "/":
            if not self.allowed(False):
                return self.send(403, {"error": "forbidden"})
            with open(os.path.join(HERE, "panel.html"), encoding="utf-8") as handle:
                page = handle.read().replace("__TOKEN__", TOKEN)
            return self.send(200, page.encode("utf-8"), "text/html")
        if not self.allowed(True):
            return self.send(403, {"error": "forbidden"})
        job = params.get("job", "")
        job = job if job in job_names() else ""
        if path == "/api/state":
            return self.send(200, full_state(job))
        if path == "/api/live":
            return self.send(200, live_view(job))
        if path == "/api/conversations":
            return self.send(200, {"list": conversation_list()})
        if path == "/api/results":
            return self.send(200, results_view(job))
        if path == "/api/voice":       # asked when Speak is pressed: get the voice service warm while he starts talking
            if voice_available() and not voice_ready():
                threading.Thread(target=ensure_voice, daemon=True).start()
            return self.send(200, {"available": voice_available(), "ready": voice_ready()})
        if path == "/api/trace":
            return self.send(200, trace_view(job, params.get("node", "")))
        if path == "/api/report" and job:
            parts = []
            for name in ("REPORT.md", "ESCALATED.md"):
                try:
                    with open(os.path.join(JOBS, job, "run", name), encoding="utf-8") as handle:
                        parts.append(handle.read())
                except OSError:
                    pass
            return self.send(200, {"text": "\n\n".join(parts) or "No report yet."})
        return self.send(404, {"error": "not found"})

    def do_POST(self):
        if not self.allowed(True) or not self.path.startswith("/api/"):
            return self.send(403, {"error": "forbidden"})
        if self.path.startswith("/api/transcribe"):
            # The Speak button: the recording goes to the voice service on this PC and nowhere else.
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 60_000_000:
                return self.send(200, {"ok": False, "error": "no recording, or more than 60 MB of it"})
            audio = self.rfile.read(length)
            if not ensure_voice():
                return self.send(200, {"ok": False, "error": "The offline voice service did not start. See logs\\voice.log."})
            try:
                request = urllib.request.Request(
                    f"http://127.0.0.1:{VOICE_PORT}/transcribe" + ("?fast=1" if "fast=1" in self.path else ""),
                    data=audio, headers={"X-Voice-Token": VOICE["token"], "Content-Type": "application/octet-stream"})
                with urllib.request.urlopen(request, timeout=300) as resp:
                    return self.send(200, json.load(resp))
            except Exception as exc:
                return self.send(200, {"ok": False, "error": f"The voice service did not answer: {exc!r}"[:300]})
        if self.path.startswith("/api/attach?"):
            # A file attached to a message: the bytes are the body, the name and the message's batch are in the address.
            params = urllib.parse.parse_qs(self.path.split("?", 1)[1])
            length = int(self.headers.get("Content-Length", "0") or 0)
            if not 0 < length <= ATTACH_MAX:
                return self.send(200, {"ok": False, "error": f"no file, or more than {ATTACH_MAX // 1_000_000} MB of it"})
            try:
                return self.send(200, save_attachment((params.get("name") or ["file"])[0], (params.get("batch") or [""])[0],
                                                      self.rfile.read(length)))
            except OSError as exc:
                return self.send(200, {"ok": False, "error": f"the file could not be saved: {exc}"})
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 10_000)
            body = json.loads(self.rfile.read(length) or b"{}")
            result = action(self.path[5:], body if isinstance(body, dict) else {})
        except Exception as exc:
            result = {"ok": False, "error": repr(exc)}
        if not result.get("ok") and result.get("error"):
            log(f"refused: {result['error']}")
        self.send(200, result)


def main():
    if sys.stdout is None or sys.stderr is None:
        # Started with no window (pythonw, the way the Desktop shortcut does it): keep what would have been
        # printed, and any crash, in logs\panel.log.
        os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
        sys.stdout = sys.stderr = open(os.path.join(HERE, "logs", "panel.log"), "a", encoding="utf-8", buffering=1)
        print(f"--- panel started {time.strftime('%Y-%m-%d %H:%M:%S')} (no window) ---")
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"The panel is already running at http://127.0.0.1:{PORT}/")
        return 0
    sysinfo.cpu_percent()
    load_turns()
    resume_mission()
    threading.Thread(target=sampler, daemon=True).start()
    print(f"Agent Swarm panel: http://127.0.0.1:{PORT}/   (the swarm itself is stopped with the Stop button; "
          f"the panel keeps running in the background until you sign out)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
