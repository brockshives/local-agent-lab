"""Start, stop and inspect the hive's own llama-server processes.

  python -I servers.py up <lineup> <agents> [--force]   start one server per model in the lineup
  python -I servers.py down                              stop only the servers this script started
  python -I servers.py status                            what is up, slot use, memory
  python -I servers.py plan <lineup> <agents>            what it would cost, without starting anything

Ports 9401-9404, 127.0.0.1 only. It never touches llama-swap (port 9292) or its config.yaml.
State lives in run\\servers.json so the job runner and the panel know where each role is served.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I mode drops the script folder
import paths
import sysinfo

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(HERE, "run")
LOGS = os.path.join(HERE, "logs")
STATE = os.path.join(RUN, "servers.json")
MEASURED = os.path.join(HERE, "measured.json")
BUDGET_MSG = "I have used my thinking budget. I will stop thinking and act now."
SAFETY_GB = 1.5  # VRAM kept free on top of the projection


CUSTOM = os.path.join(HERE, "custom.json")
CUSTOM_DEFAULT = {"worker": "inkling", "second": "", "judge": "gemma12"}


def build_custom(config, choice):
    """Turn a custom pick {"worker": model, "second": model or "", "judge": model or ""} into a lineup.
    Raises ValueError, in plain words, for a pick that makes no sense."""
    models = config["models"]
    worker, second, judge = (str(choice.get(key) or "") for key in ("worker", "second", "judge"))
    if worker not in models:
        raise ValueError("pick a worker model")
    for role, name in (("second-try", second), ("reviewer", judge)):
        if name and name not in models:
            raise ValueError(f"unknown {role} model '{name}'")
        if name == worker:
            raise ValueError(f"the {role} model must be a different model from the worker: "
                             + ("a second try by the same model is just another retry"
                                if role == "second-try" else "a model never reviews its own work"))
    roles = {"worker": {"model": worker, "slots": "N"}}
    parts = [f"{models[worker]['label']} for every worker"]
    if second:
        roles["second"] = {"model": second, "slots": 2}
        parts.append(f"{models[second]['label']} takes over a step the worker fails twice")
    if judge:
        roles["judge"] = {"model": judge, "slots": 2}
        parts.append(f"{models[judge]['label']} reviews")
    else:
        parts.append("no reviewer" if not second else "worker and second-try model review each other")
    return {"label": "Custom swarm", "tag": "your pick", "blurb": "; ".join(parts) + ".", "roles": roles,
            "ladder": ["worker"] + (["second"] if second else []),
            "custom": {"worker": worker, "second": second, "judge": judge}}


def save_custom(choice):
    """Check and remember a custom pick. Returns the lineup it makes."""
    with open(os.path.join(HERE, "lineups.json"), encoding="utf-8") as handle:
        lineup = build_custom(json.load(handle), choice)
    write_json(CUSTOM, lineup["custom"])
    return lineup


def load_config():
    """lineups.json, plus the 'custom' lineup built from custom.json (or a default pick)."""
    with open(os.path.join(HERE, "lineups.json"), encoding="utf-8") as handle:
        config = paths.resolve(json.load(handle))
    try:
        with open(CUSTOM, encoding="utf-8") as handle:
            config["lineups"]["custom"] = build_custom(config, json.load(handle))
    except (OSError, ValueError, AttributeError):
        config["lineups"]["custom"] = build_custom(config, CUSTOM_DEFAULT)
    return config


def write_json(path, data, indent=2):
    """Write to a temporary name and swap it in, so a power cut cannot leave a blank or half-written file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=indent)
        handle.flush()
        os.fsync(handle.fileno())
    for _ in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05)


def read_state():
    """The running swarm's state, or None. A state file that outlived its servers (the PC lost power or
    restarted, or the servers were killed some other way) counts as 'nothing is up' and is cleared away,
    so Start works again without anyone pressing Stop first."""
    try:
        with open(STATE, encoding="utf-8") as handle:
            state = json.load(handle)
        pids = [server["pid"] for server in state["servers"].values()]
    except OSError:
        return None
    except (ValueError, KeyError, TypeError, AttributeError):
        state, pids = None, []      # blank or damaged file
    if not any(sysinfo.process_image(pid) == "llama-server.exe" for pid in pids):
        try:
            os.remove(STATE)
        except OSError:
            pass
        return None
    return state


def http_json(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.load(resp)
    except Exception:
        return None


def model_slots(config, lineup, agents):
    """{model: slots} for a lineup with `agents` parallel workers (roles sharing a model add up)."""
    slots = {}
    for role in config["lineups"][lineup]["roles"].values():
        count = agents if role["slots"] == "N" else int(role["slots"])
        slots[role["model"]] = slots.get(role["model"], 0) + count
    return slots


def plan(config, lineup, agents):
    """Projected cost of a lineup. Uses measured numbers when measure.py has run, else an estimate."""
    measured = {}
    try:
        with open(MEASURED, encoding="utf-8") as handle:
            measured = json.load(handle)
    except (OSError, ValueError):
        pass
    slots = model_slots(config, lineup, agents)
    disk_gb = sum(os.path.getsize(config["models"][m]["file"]) / 2**30
                  for m in slots if os.path.exists(config["models"][m]["file"]))
    row = measured.get(lineup, {}).get(str(agents))
    if row:
        return {"measured": True, "vram_gb": row["vram_gb"], "ram_gb": row["ram_gb"],
                "cpu_pct": row.get("cpu_pct"), "tok_s": row.get("tok_s"), "load_s": row.get("load_s"),
                "disk_gb": round(disk_gb, 1), "slots": slots, "when": measured.get("_when"),
                "spills": bool(row.get("spills"))}
    # No measurement of this exact combination (a custom swarm): add up each model's own measurement at
    # the number of slots it would run. measure.py checks this sum against the measured lineups.
    alone = measured.get("_models", {})
    if all(name in alone and alone[name].get("1") for name in slots):
        def model_row(name, count):
            rows = alone[name]
            if str(count) in rows:
                return rows[str(count)]
            top = max(int(k) for k in rows)
            step = rows[str(top)]["vram_gb"] - rows[str(top - 1)]["vram_gb"] if top > 1 else 1.0
            return {**rows[str(top)], "vram_gb": rows[str(top)]["vram_gb"] + step * (count - top)}
        rows = {name: model_row(name, count) for name, count in slots.items()}
        worker = rows[config["lineups"][lineup]["roles"]["worker"]["model"]]
        return {"measured": False, "calculated": True,
                "vram_gb": round(sum(r["vram_gb"] for r in rows.values()), 1),
                "ram_gb": round(sum(r["ram_gb"] for r in rows.values()), 1),
                "cpu_pct": worker.get("cpu_pct"), "tok_s": worker.get("tok_s"),
                "load_s": max(r.get("load_s") or 0 for r in rows.values()),
                "disk_gb": round(disk_gb, 1), "slots": slots, "when": measured.get("_when"), "spills": False}
    vram = 0.0
    for name, count in slots.items():
        model = config["models"][name]
        size = os.path.getsize(model["file"]) / 2**30 if os.path.exists(model["file"]) else 6.0
        vram += size * 1.02 + 0.4 + count * model["ctx_per_slot"] / 32768 * 0.6
    return {"measured": False, "vram_gb": round(vram, 1), "ram_gb": round(1.2 * len(slots), 1),
            "cpu_pct": None, "tok_s": None, "load_s": None, "disk_gb": round(disk_gb, 1), "slots": slots,
            "spills": False}


def swap_loaded():
    """Name of the model the separate chat server (llama-swap) has loaded, or None."""
    data = http_json("http://127.0.0.1:9292/running", timeout=3)
    if data and data.get("running"):
        return data["running"][0].get("model")
    return None


def command(config, name, slots, vision):
    model = config["models"][name]
    cmd = [config["llama_server"], "--host", "127.0.0.1", "--port", str(model["port"]), "-ngl", "99",
           "-np", str(slots), "-c", str(model["ctx_per_slot"] * slots), "--jinja", "--no-webui", "--metrics",
           "-m", model["file"], "--reasoning-budget", str(model["reasoning_budget"]),
           "--reasoning-budget-message", BUDGET_MSG] + list(model["args"])
    if vision and model.get("mmproj"):
        cmd += ["--mmproj", model["mmproj"]]
    return cmd


def up(lineup, agents, force=False, vision=False):
    config = load_config()
    if lineup not in config["lineups"]:
        print(f"unknown lineup '{lineup}'. Choices: {', '.join(config['lineups'])}")
        return 2
    if read_state():
        print("A swarm is already up. Run 'servers.py down' first.")
        return 2
    slots = model_slots(config, lineup, agents)
    for name in slots:
        if not os.path.exists(config["models"][name]["file"]):
            print(f"model file missing: {config['models'][name]['file']} (run setup\\install.ps1 in the lab folder)")
            return 2
    cost = plan(config, lineup, agents)
    gpu = sysinfo.gpu()
    if cost["spills"] and not force:
        print(f"NOT STARTED. When measured, {agents} agents of '{lineup}' did not fit on the card: it spilled "
              f"into shared memory, which makes every worker crawl. Pick fewer agents or a lighter lineup.")
        return 3
    if gpu and not force:
        free = gpu["total_gb"] - gpu["used_gb"]
        if cost["vram_gb"] + SAFETY_GB > free:
            loaded = swap_loaded()
            print(f"NOT STARTED. EXPECTED at least {cost['vram_gb'] + SAFETY_GB:.1f} GB of free VRAM, "
                  f"SAW {free:.1f} GB free.")
            if loaded:
                print(f"The chat server has '{loaded}' loaded. Unload it (panel button, or open "
                      f"http://127.0.0.1:9292/unload) and try again.")
            return 3
    os.makedirs(RUN, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    state = {"lineup": lineup, "agents": agents, "started": time.time(), "vision": vision,
             "ladder": config["lineups"][lineup]["ladder"], "servers": {}, "roles": {}}
    for name, count in slots.items():
        model = config["models"][name]
        log_path = os.path.join(LOGS, f"{name}.log")
        log = open(log_path, "w", encoding="utf-8")
        proc = subprocess.Popen(command(config, name, count, vision), stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | sysinfo.NO_WINDOW)
        state["servers"][name] = {"pid": proc.pid, "port": model["port"], "slots": count,
                                  "ctx_per_slot": model["ctx_per_slot"], "label": model["label"],
                                  "log": log_path}
    for role, spec in config["lineups"][lineup]["roles"].items():
        model = config["models"][spec["model"]]
        state["roles"][role] = {"model": spec["model"], "label": model["label"],
                                "url": f"http://127.0.0.1:{model['port']}",
                                "slots": agents if spec["slots"] == "N" else int(spec["slots"]),
                                "ctx_per_slot": model["ctx_per_slot"]}
    write_json(STATE, state)
    deadline = time.time() + 240
    waiting = set(state["servers"])
    while waiting and time.time() < deadline:
        for name in sorted(waiting):
            port = state["servers"][name]["port"]
            health = http_json(f"http://127.0.0.1:{port}/health", timeout=3)
            if health and health.get("status") == "ok":
                waiting.discard(name)
                print(f"up   {name:8} port {port}  {state['servers'][name]['slots']} slot(s)", flush=True)
        if waiting:
            time.sleep(1.5)
    if waiting:
        print(f"FAILED to start: {', '.join(sorted(waiting))}. See logs in {LOGS}. Stopping the rest.")
        down()
        return 4
    state["load_s"] = round(time.time() - state["started"], 1)
    write_json(STATE, state)
    gpu = sysinfo.gpu()
    if gpu:
        print(f"ready in {state['load_s']} s. GPU memory now {gpu['used_gb']} of {gpu['total_gb']} GB.")
    return 0


def _is_our_server(pid, port):
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"(Get-CimInstance Win32_Process -Filter \"ProcessId={int(pid)}\").CommandLine"],
        capture_output=True, text=True, timeout=30, creationflags=sysinfo.NO_WINDOW).stdout
    return "llama-server" in out and f"--port {port}" in out


def down():
    state = read_state()
    if not state:
        print("no swarm is up")
        return 0
    for name, server in state["servers"].items():
        if _is_our_server(server["pid"], server["port"]):
            subprocess.run(["taskkill", "/PID", str(server["pid"]), "/T", "/F"], capture_output=True,
                           creationflags=sysinfo.NO_WINDOW)
            print(f"stopped {name} (pid {server['pid']})")
        else:
            print(f"{name}: pid {server['pid']} is not our server any more, left alone")
    try:
        os.remove(STATE)
    except OSError:
        pass
    return 0


def status():
    state = read_state()
    if not state:
        return {"up": False, "chat_server_model": swap_loaded()}
    servers = {}
    ram = sysinfo.process_ram_gb([s["pid"] for s in state["servers"].values()])
    for name, server in state["servers"].items():
        slots = http_json(f"http://127.0.0.1:{server['port']}/slots", timeout=3)
        busy = sum(1 for slot in slots if slot.get("is_processing")) if isinstance(slots, list) else None
        servers[name] = {"label": server["label"], "port": server["port"], "slots": server["slots"],
                         "busy": busy, "alive": slots is not None, "ram_gb": ram.get(server["pid"], 0)}
    return {"up": True, "lineup": state["lineup"], "agents": state["agents"], "started": state["started"],
            "servers": servers, "roles": state["roles"], "chat_server_model": swap_loaded()}


def main(argv):
    if len(argv) >= 3 and argv[0] == "up":
        return up(argv[1], int(argv[2]), force="--force" in argv, vision="--vision" in argv)
    if argv[:1] == ["down"]:
        return down()
    if argv[:1] == ["status"]:
        print(json.dumps(status(), indent=2))
        return 0
    if len(argv) >= 3 and argv[0] == "plan":
        print(json.dumps(plan(load_config(), argv[1], int(argv[2])), indent=2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
