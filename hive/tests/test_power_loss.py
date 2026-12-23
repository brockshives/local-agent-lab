"""What must still work after the PC loses power in the middle of things.

  python -I tests\\test_power_loss.py        (run from the hive folder)

Uses a scratch folder; it never touches the real run\\servers.json or measured.json, and starts no model.
1. A servers.json left over from before a reboot (its processes are gone) must count as "no swarm is up"
   and be cleared away, so Start works again without pressing Stop first.
2. A servers.json whose process id now belongs to some other program must be treated the same way.
3. A servers.json for a server that really is running must be kept.
4. A blanked or half-written measured.json must not break the plan (it falls back to an estimate).
5. State files are written to a temporary name and swapped in, so a power cut cannot leave a blank file.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIVE)
import servers  # noqa: E402

scratch = tempfile.mkdtemp(prefix="hive-powerloss-")
servers.RUN = scratch
servers.STATE = os.path.join(scratch, "servers.json")
servers.MEASURED = os.path.join(scratch, "measured.json")
failures = []


def expect(label, expected, saw):
    ok = expected == saw
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f"\n       EXPECTED {expected!r}\n       SAW      {saw!r}"))
    if not ok:
        failures.append(label)


def fake_state(pid):
    return {"lineup": "inkling", "agents": 4, "started": time.time() - 3600, "vision": False, "ladder": ["worker"],
            "servers": {"inkling": {"pid": pid, "port": 9404, "slots": 4, "ctx_per_slot": 40960,
                                    "label": "Inkling 2 Mini (3.5-bit)", "log": "x"}},
            "roles": {"worker": {"model": "inkling", "label": "x", "url": "http://127.0.0.1:9404", "slots": 4,
                                 "ctx_per_slot": 40960}}}


def write_state(pid):
    with open(servers.STATE, "w", encoding="utf-8") as handle:
        json.dump(fake_state(pid), handle)


try:
    # 1. the process is gone (a process id that is not in use: we start a process, let it end, reuse its id)
    gone = subprocess.Popen([sys.executable, "-I", "-c", "pass"])
    gone.wait()
    write_state(gone.pid)
    expect("1. leftover servers.json with dead processes reads as 'no swarm up'", None, servers.read_state())
    expect("1. ...and the leftover file is cleared", False, os.path.exists(servers.STATE))

    # 2. the process id is alive but is not a model server (here: this test itself)
    write_state(os.getpid())
    expect("2. servers.json whose process id belongs to another program reads as 'no swarm up'", None,
           servers.read_state())

    # 3. a real llama-server process is kept (started with --version... which exits; so use a sleeping copy)
    exe = servers.load_config()["llama_server"]
    live = subprocess.Popen([exe, "--host", "127.0.0.1", "--port", "9409", "-m", os.path.join(scratch, "none.gguf"),
                             "--help"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.PIPE)
    # --help prints and exits quickly, so check while its pipe is still unread (the process blocks on a full pipe)
    time.sleep(0.3)
    if live.poll() is None:
        write_state(live.pid)
        state = servers.read_state()
        expect("3. servers.json for a running llama-server is kept", True, bool(state and state["agents"] == 4))
    else:
        print("skip 3. could not hold a llama-server process open on this build")
    live.kill()
    live.wait()

    # 4. blank measured.json (what the power cut left behind on 2026-12-20: a file of NUL bytes)
    with open(servers.MEASURED, "wb") as handle:
        handle.write(b"\x00" * 1013)
    plan = servers.plan(servers.load_config(), "inkling", 4)
    expect("4. blanked measured.json falls back to an estimate", False, plan["measured"])

    # 5. atomic writes
    expect("5. servers.py has an atomic JSON writer", True, hasattr(servers, "write_json"))
    if hasattr(servers, "write_json"):
        servers.write_json(servers.MEASURED, {"a": 1})
        with open(servers.MEASURED, encoding="utf-8") as handle:
            expect("5. ...which writes readable JSON", {"a": 1}, json.load(handle))
        expect("5. ...and leaves no temporary file behind", [], [n for n in os.listdir(scratch) if n.endswith(".tmp")])
    source = open(os.path.join(HIVE, "measure.py"), encoding="utf-8").read()
    expect("5. measure.py saves through the atomic writer", True, "write_json(" in source)
finally:
    shutil.rmtree(scratch, ignore_errors=True)

print("\nRESULT:", "PASS" if not failures else f"FAIL ({len(failures)} of the checks)")
sys.exit(1 if failures else 0)
