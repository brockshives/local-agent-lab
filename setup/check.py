"""Checks an install without loading any model, so it can run while the GPU is busy.

  python -I setup\\check.py [--profiles swarm,chat] [--opencode-config <path>] [--no-voice]

Prints one line per check: PASS, FAIL (with what was expected and what was seen) or SKIP (with why).
Exit code 0 when nothing failed. What it cannot check is whether a model actually answers; that needs
the GPU and is the "Prove it runs" step in SETUP.md.
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.dirname(HERE)
HIVE = os.path.join(LAB, "hive")
sys.path.insert(0, HIVE)
import paths  # noqa: E402

failed = []


def report(ok, label, expected="", saw=""):
    if ok:
        print(f"PASS {label}", flush=True)
    else:
        failed.append(label)
        print(f"FAIL {label}\n     EXPECTED {expected}\n     SAW      {saw}", flush=True)


def run(cmd, timeout=600, cwd=None):
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd,
                              encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        return done.returncode, (done.stdout or "") + (done.stderr or "")
    except Exception as exc:
        return -1, f"{type(exc).__name__}: {exc}"


def tail(text, lines=6):
    return " | ".join(line.strip() for line in text.strip().splitlines()[-lines:])


def main():
    args = sys.argv[1:]
    profiles = args[args.index("--profiles") + 1].split(",") if "--profiles" in args else ["swarm", "chat"]
    opencode_config = args[args.index("--opencode-config") + 1] if "--opencode-config" in args else \
        os.path.join(os.path.expanduser("~"), ".config", "opencode", "opencode.json")
    swarm = "swarm" in profiles
    chat = any(p in profiles for p in ("chat", "uncensored", "coding"))
    py = sys.executable
    models_dir = paths.models_dir()
    print(f"lab: {LAB}\nmodels: {models_dir}\nprofiles: {', '.join(profiles)}\n", flush=True)

    # ---- shared ----
    server = os.path.join(LAB, "llama.cpp", "llama-server.exe")
    report(os.path.isfile(server), "llama.cpp is unpacked", server, "no such file")
    if os.path.isfile(server):
        code, out = run([server, "--version"], 60)
        report(code == 0 and "version" in out.lower(), "llama-server starts (its libraries load)", "a version line and exit code 0",
               f"exit code {code}: {tail(out, 3)}")
    with open(os.path.join(HERE, "models.lock.json"), encoding="utf-8") as handle:
        lock = json.load(handle)
    wanted = [row for row in lock["files"] if row["profile"] in profiles]
    absent = [row["dest"] for row in wanted
              if not (os.path.isfile(os.path.join(models_dir, row["dest"])) and
                      os.path.getsize(os.path.join(models_dir, row["dest"])) == row["size"])]
    report(not absent, f"all {len(wanted)} model files for these profiles are in the models folder at their pinned size",
           "every file present", f"{len(absent)} missing or the wrong size: {', '.join(absent[:4])}{' ...' if len(absent) > 4 else ''}")

    # ---- Agent Swarm ----
    if swarm:
        import servers
        config = servers.load_config()
        gone = [m["file"] for m in config["models"].values() if not os.path.isfile(m["file"])]
        report(not gone, "every model in the swarm's lineups.json resolves to a file", "all present", ", ".join(gone))
        for job in ("selftest", "acceptance"):
            code, out = run([py, "-I", os.path.join(HIVE, "hive.py"), "validate", os.path.join(HIVE, "jobs", job)])
            report(code == 0, f"job '{job}' passes the runner's contract check", "exit code 0", f"exit code {code}: {tail(out)}")
        if os.path.isfile(config["blender"]):
            code, out = run([py, "-I", os.path.join(HIVE, "jobs", "acceptance", "checks", "reference.py")], 900)
            report(code == 0, "the acceptance job's own checks fail a wrong answer and pass a right one (reference.py)",
                   "exit code 0", f"exit code {code}: {tail(out)}")
        else:
            print("SKIP the acceptance job's proof of its own checks (reference.py): Blender is not installed, and two of "
                  "its 13 steps are Blender scenes. Without Blender those two steps of the acceptance job will come back "
                  "unfinished; the other 11 do not need it.", flush=True)
        for test in ("test_power_loss.py", "test_open_rules.py", "test_real_files.py"):
            code, out = run([py, "-I", os.path.join(HIVE, "tests", test)], 900, cwd=HIVE)
            report(code == 0, f"tests\\{test}", "exit code 0", f"exit code {code}: {tail(out)}")
        code, out = run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], 30)
        total = max((float(x) for x in out.split() if x.replace(".", "").isdigit()), default=0) / 1024
        fits = []
        for name, spec in config["lineups"].items():
            if name == "custom":
                continue
            best = 0
            for agents in range(1, 7):
                plan = servers.plan(config, name, agents)
                if not plan.get("spills") and plan["vram_gb"] + servers.SAFETY_GB + 2.0 <= total:
                    best = agents
            fits.append(f"{spec['label']}: " + (f"up to {best} agents" if best else "does not fit"))
        print(f"INFO on this card ({total:.0f} GB, allowing 2 GB for the desktop): " + "; ".join(fits), flush=True)
        if "--no-voice" in args:
            print("SKIP offline voice (not installed: -SkipVoice)", flush=True)
        else:
            venv_py = os.path.join(HIVE, "voice", "venv", "Scripts", "python.exe")
            code, out = run([venv_py, "-c", "import faster_whisper, av, numpy; print('ok')"], 120) if os.path.isfile(venv_py) else (-1, "no voice\\venv")
            report(code == 0, "the voice environment imports faster-whisper", "ok", tail(out, 2))
            model = os.path.join(models_dir, "Systran__faster-whisper-small.en", "model.bin")
            report(os.path.isfile(model), "the voice model is in the models folder", model, "no such file")

    # ---- AI Models (chat) ----
    if chat:
        swap = os.path.join(LAB, "llama-swap", "llama-swap.exe")
        report(os.path.isfile(swap), "llama-swap is unpacked", swap, "no such file")
        config_path = os.path.join(LAB, "config.yaml")
        served = []
        if os.path.isfile(config_path):
            with open(config_path, encoding="utf-8") as handle:
                text = handle.read()
            body = text[text.index("\nmodels:"):]
            served = re.findall(r'(?m)^  "([^"]+)":', body)
            files = re.findall(r"(?:^|\s)(?:-m|--mmproj|--lora)\s+(\S+)", body) + re.findall(r"(?m)^\s+(\S+llama-server\.exe)", text)
            gone = sorted({f for f in files if not os.path.isfile(f)})
            report(bool(served) and not gone, f"config.yaml serves {len(served)} entries and every file it names exists",
                   "at least one model, no missing files", f"{len(served)} entries; missing: {', '.join(gone) or 'none'}")
            report("{{" not in text, "config.yaml has no unfilled placeholders", "none", "a {{...}} placeholder is left")
        else:
            report(False, "config.yaml exists", config_path, "no such file")
        report(bool(shutil.which("opencode")), "OpenCode is on PATH", "opencode", "not found")
        try:
            with open(opencode_config, encoding="utf-8-sig") as handle:
                oc = json.load(handle)
            local = oc.get("provider", {}).get("local", {})
            listed = set(local.get("models", {}))
            need = {name for name in served if not name.endswith("-fast")}
            report(local.get("options", {}).get("baseURL") == "http://127.0.0.1:9292/v1" and need <= listed,
                   "OpenCode's config has the local provider with every served model", ", ".join(sorted(need)),
                   ", ".join(sorted(listed)) or "no local provider")
            report("chat-think" in oc.get("agent", {}), "OpenCode's config has the launchers' chat agents", "chat-think", "missing")
        except (OSError, ValueError) as exc:
            report(False, "OpenCode's config is readable", opencode_config, str(exc))
        bat = os.path.join(LAB, "launchers", "bat")
        have = sorted(os.listdir(bat)) if os.path.isdir(bat) else []
        report("AI Models - Main.cmd" in have and any(n.startswith("Chat - ") for n in have),
               f"the chat launchers are written ({len(have)} files in launchers\\bat)", "AI Models - Main.cmd and a Chat launcher", ", ".join(have) or "none")
        ps = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(LAB, "noca", "menu", "main-menu.ps1"), "-ShowOnce"]
        code, out = run(ps, 120)
        report(code == 0 and "LOCAL MODELS - MAIN" in out and "MODEL  (press 1-" in out, "the AI Models menu draws with the installed models",
               "the menu screen", f"exit code {code}: {tail(out, 4)}")

    print("\nRESULT:", "PASS" if not failed else f"FAIL ({len(failed)} checks)", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
