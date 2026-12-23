"""What the panel will open when asked ("open it"), and what it will not.

  python -I tests\\test_open_rules.py        (run from the hive folder; opens nothing: the openers are replaced)

Documents, pictures and data files inside the folders a conversation has worked in open in their usual
program. Scripts and programs are shown in their folder instead, because opening one on Windows runs it.
Anything outside those folders is refused.
"""
import json
import os
import shutil
import subprocess
import sys

HIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIVE)
import panel  # noqa: E402

failures, did = [], []
os.startfile = lambda path: did.append(("opened", path))                          # nothing really opens
panel.subprocess.Popen = lambda args, **kw: did.append(("explorer", args))


def expect(label, ok, saw=""):
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + (f"  | {str(saw)[:170]}" if saw != "" else ""))
    if not ok:
        failures.append(label)


job = os.path.join(panel.JOBS, "_open_rules_test")
outside = os.path.join(os.environ.get("TEMP", HIVE), "hive-open-rules-outside.txt")
try:
    done = os.path.join(job, "run", "done", "step")
    os.makedirs(done, exist_ok=True)
    for name in ("report.md", "data.csv", "picture.png", "script.py", "run.bat", "tool.exe", "notes"):
        open(os.path.join(done, name), "w").write("x")
    json.dump({"name": "t", "goal": "g", "nodes": []}, open(os.path.join(job, "job.json"), "w"))
    open(outside, "w").write("x")
    panel.TURNS[:] = [{"id": 1, "status": "ran", "job": "_open_rules_test"}]

    for name in ("report.md", "data.csv", "picture.png"):
        did.clear()
        said = panel.open_path(os.path.join(done, name))
        expect(f"{name} opens in its usual program", did and did[0][0] == "opened", said)
    for name in ("script.py", "run.bat", "tool.exe", "notes"):
        did.clear()
        said = panel.open_path(os.path.join(done, name))
        expect(f"{name} is shown in its folder, not run", did and did[0][0] == "explorer" and "/select," in did[0][1], said)
    did.clear()
    said = panel.open_path(done)
    expect("a folder opens in Explorer", did and did[0] == ("explorer", ["explorer", os.path.realpath(done)]), said)
    did.clear()
    said = panel.open_path(os.path.join(done, "report.md"), reveal=True)
    expect("'Show in folder' selects the file instead of opening it", did and "/select," in did[0][1], said)
    for label, path in (("a file outside the conversation's folders", outside),
                        ("a Windows program", os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")),
                        ("a path that climbs out with ..", os.path.join(done, "..", "..", "..", "..", "..", "hive.py"))):
        did.clear()
        said = panel.open_path(path)
        expect(f"{label} is refused", not did and ("outside the folders" in said or "could not find" in said), said)
    did.clear()
    said = panel.open_path(os.path.join(done, "missing.md"))
    expect("a file that does not exist is reported, nothing opens", not did and "could not find" in said, said)
finally:
    shutil.rmtree(job, ignore_errors=True)
    try:
        os.remove(outside)
    except OSError:
        pass

print("\nRESULT:", "PASS" if not failures else f"FAIL ({len(failures)} of the checks)")
sys.exit(1 if failures else 0)
