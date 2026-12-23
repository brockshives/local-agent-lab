"""Measure what each lineup really costs on this PC, for every agent count from 1 to 6.

  python -I measure.py                  all lineups, 1..6 agents (about 10 minutes, needs the GPU free)
  python -I measure.py inkling 4        one row

For each row: start the servers, wait until ready, read GPU memory and the servers' RAM, then have
every worker slot write about 300 tokens at once and record total tokens per second and CPU use.
Results go to measured.json, which the panel and 'servers.py plan' read. Nothing is estimated.
"""
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I mode drops the script folder
import hive
import servers
import sysinfo

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPT = ("Write a plain description, about 250 words, of how a lighthouse keeper's working day went in 1890. "
          "No headings, no lists.")


def load_test(url, slots):
    """All slots generate at once. Returns (total tokens per second, cpu percent during the test)."""
    done = []

    def one():
        try:
            _msg, meta, seconds = hive.chat(url, [{"role": "user", "content": PROMPT}], None, 320)
            done.append((meta["usage"].get("completion_tokens", 0), seconds))
        except Exception as exc:
            done.append((0, 0))
            print(f"    request failed: {exc}")

    hive.chat(url, [{"role": "user", "content": "Say ok."}], None, 8)  # warm up
    sysinfo.cpu_percent()
    started = time.time()
    threads = [threading.Thread(target=one) for _ in range(slots)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wall = time.time() - started
    cpu = sysinfo.cpu_percent()
    tokens = sum(t for t, _s in done)
    return round(tokens / wall, 1) if wall else 0, cpu


def measure(lineup, agents):
    if servers.read_state():
        servers.down()
        time.sleep(2)
    before = sysinfo.gpu()
    code = servers.up(lineup, agents, force=True)
    if code != 0:
        return {"error": f"did not start (code {code})"}
    state = servers.read_state()
    time.sleep(2)
    after = sysinfo.gpu()
    ram = sysinfo.process_ram_gb([s["pid"] for s in state["servers"].values()])
    worker = state["roles"]["worker"]
    tok_s, cpu = load_test(worker["url"], worker["slots"])
    peak = sysinfo.gpu()
    used = max(after["used_gb"], peak["used_gb"])
    row = {"vram_gb": round(used - before["used_gb"], 1), "ram_gb": round(sum(ram.values()), 1),
           "load_s": state.get("load_s"), "tok_s": tok_s, "cpu_pct": cpu,
           "gpu_used_after_gb": used, "baseline_gb": before["used_gb"],
           "spills": used > after["total_gb"] - 0.7}
    servers.down()
    time.sleep(2)
    return row


def measure_models(config, path, results):
    """Each model on its own at 1 to 6 slots. A custom swarm's cost is the sum of these."""
    try:
        with open(servers.CUSTOM, encoding="utf-8") as handle:
            saved = handle.read()
    except OSError:
        saved = None
    try:
        for name in config["models"]:
            for slots in range(1, 7):
                servers.write_json(servers.CUSTOM, {"worker": name, "second": "", "judge": ""})
                row = measure("custom", slots)
                results.setdefault("_models", {}).setdefault(name, {})[str(slots)] = row
                results["_when"] = time.strftime("%Y-%m-%d %H:%M")
                servers.write_json(path, results, indent=1)
                print(f"model {name:8} {slots} slots: {row}", flush=True)
    finally:
        if saved is None:
            try:
                os.remove(servers.CUSTOM)
            except OSError:
                pass
        else:
            with open(servers.CUSTOM, "w", encoding="utf-8") as handle:
                handle.write(saved)
    return 0


def verify_sum(config, results):
    """How close is 'the sum of each model alone' to the lineups that were measured whole?"""
    alone = results.get("_models", {})
    worst = 0.0
    for lineup in config["lineups"]:
        for agents in range(1, 7):
            whole = results.get(lineup, {}).get(str(agents))
            slots = servers.model_slots(config, lineup, agents)
            if not whole or whole.get("spills") or any(str(c) not in alone.get(m, {}) for m, c in slots.items()):
                continue
            total = round(sum(alone[m][str(c)]["vram_gb"] for m, c in slots.items()), 1)
            diff = round(total - whole["vram_gb"], 1)
            worst = max(worst, abs(diff))
            print(f"{lineup:8} {agents} agents: measured whole {whole['vram_gb']:5.1f} GB, sum of models {total:5.1f} GB, "
                  f"difference {diff:+.1f} GB")
    print(f"largest difference: {worst:.1f} GB (the panel keeps {servers.SAFETY_GB} GB spare on top)")
    return 0 if worst <= servers.SAFETY_GB else 1


def main(argv):
    config = servers.load_config()
    path = os.path.join(HERE, "measured.json")
    try:
        with open(path, encoding="utf-8") as handle:
            results = json.load(handle)
    except (OSError, ValueError):
        results = {}
    results = {name: rows for name, rows in results.items() if name in config["lineups"] or name.startswith("_")}
    todo = [(argv[0], int(argv[1]))] if len(argv) == 2 else [
        (name, n) for name in config["lineups"] if name != "custom" for n in range(1, 7)]
    if servers.swap_loaded():
        print(f"The chat server has '{servers.swap_loaded()}' loaded. Unload it first; measuring now would be wrong.")
        return 3
    if argv[:1] == ["models"]:
        return measure_models(config, path, results)
    if argv[:1] == ["verify"]:
        return verify_sum(config, results)
    for lineup, agents in todo:
        row = measure(lineup, agents)
        results.setdefault(lineup, {})[str(agents)] = row
        results["_when"] = time.strftime("%Y-%m-%d %H:%M")
        servers.write_json(path, results, indent=1)
        print(f"{lineup:8} {agents} agents: {row}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
