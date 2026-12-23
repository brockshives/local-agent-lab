"""Real folders on this PC: what a worker may reach, what it may not, and that everything can be put back.

  python -I tests\\test_real_files.py       (run from the hive folder)

Part 1 needs no model: the walls and the undo, tested directly on a scratch folder.
Part 2 (only when a swarm is up) runs a real two-step job where local workers read and edit real files,
then undoes it and checks every byte is back.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIVE)
import hive  # noqa: E402
import servers  # noqa: E402

failures = []


def expect(label, ok, saw=""):
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + (f"  | {str(saw)[:200]}" if saw != "" else ""))
    if not ok:
        failures.append(label)


def refused(func, *args, **kwargs):
    try:
        func(*args, **kwargs)
    except hive.ToolError as exc:
        return str(exc)
    return None


def tree_hash(folder):
    digest = hashlib.sha256()
    for root, _dirs, files in sorted(os.walk(folder)):
        for name in sorted(files):
            path = os.path.join(root, name)
            digest.update(os.path.relpath(path, folder).encode())
            digest.update(open(path, "rb").read())
    return digest.hexdigest()


scratch = tempfile.mkdtemp(prefix="hive-realfiles-")
try:
    docs = os.path.join(scratch, "docs")       # read-only folder
    site = os.path.join(scratch, "site")       # read-write folder
    secret = os.path.join(scratch, "secret")   # not given to the job at all
    for folder in (docs, site, secret, os.path.join(scratch, "job", "inputs"), os.path.join(scratch, "work")):
        os.makedirs(folder)
    open(os.path.join(docs, "facts.txt"), "w").write("The shop opens at 9 and closes at 5.\n")
    open(os.path.join(site, "index.html"), "w").write("<h1>Old title</h1>\n<p>Hours: TBD</p>\n")
    open(os.path.join(secret, "key.txt"), "w").write("do-not-read\n")
    before = tree_hash(scratch + os.sep + "site"), tree_hash(docs)

    folders = [{"name": "docs", "path": docs, "access": "read"}, {"name": "site", "path": site, "access": "write"}]
    backup = os.path.join(scratch, "run", "backup")
    ws = hive.Workspace(os.path.join(scratch, "work"), os.path.join(scratch, "job"), [], None, None, folders, backup)

    # ---- the walls ----
    expect("reads a file in a read-only folder", "opens at 9" in ws.read_file("pc/docs/facts.txt"))
    expect("lists the folders it was given", "pc/docs/" in ws.list_files() and "pc/site/" in ws.list_files("pc"))
    expect("refuses to write into the read-only folder", bool(refused(ws.write_file, "pc/docs/facts.txt", "x")),
           refused(ws.write_file, "pc/docs/facts.txt", "x"))
    expect("refuses a folder the job did not name", bool(refused(ws.read_file, "pc/secret/key.txt")),
           refused(ws.read_file, "pc/secret/key.txt"))
    expect("refuses to climb out with ..", bool(refused(ws.read_file, "pc/docs/../secret/key.txt")))
    expect("refuses a drive-letter path", bool(refused(ws.read_file, secret + "\\key.txt")))
    link = os.path.join(site, "sneaky")
    made_link = subprocess.run(["cmd", "/c", "mklink", "/J", link, secret], capture_output=True).returncode == 0
    if made_link:
        expect("refuses a link inside the folder that points outside it", bool(refused(ws.read_file, "pc/site/sneaky/key.txt")),
               refused(ws.read_file, "pc/site/sneaky/key.txt"))
        os.rmdir(link)
    # ---- changes are recorded and undoable ----
    ws.write_file("pc/site/index.html", "<h1>New title</h1>\n")
    ws.write_file("pc/site/index.html", "<h1>Newer title</h1>\n")      # second change to the same file
    ws.write_file("pc/site/new/page.html", "<p>created</p>\n")
    index = hive.backup_index(os.path.join(scratch, "run"))
    expect("the original is kept once per file, new files are noted", [(e["existed"]) for e in index] == [True, False], index)
    expect("the real file really changed", "Newer" in open(os.path.join(site, "index.html")).read())
    code = hive.undo(scratch, "run")
    expect("undo restores the original and removes the created file",
           code == 0 and (tree_hash(site), tree_hash(docs)) == before and not os.path.exists(os.path.join(site, "new", "page.html")))
    expect("undo twice is harmless", hive.undo(scratch, "run") == 0)

    # ---- a job may not be given write access to system or credential folders, or a whole drive ----
    def problems(folder_spec):
        job = {"name": "t", "goal": "g", "done_when": ["x"], "folders": [folder_spec],
               "nodes": [{"id": "a", "prompt": "p", "outputs": ["o"], "check": {"cmd": ["x"]}, "needs": [], "tools": ["finish"]}]}
        return hive.validate(job, scratch)
    for path in (os.environ.get("SystemRoot", r"C:\Windows"), os.path.join(os.path.expanduser("~"), ".ssh"), "C:\\",
                 os.path.join(os.path.expanduser("~"), ".claude")):
        if os.path.isdir(path):
            found = problems({"name": "x", "path": path, "access": "write"})
            expect(f"write access to {path} is rejected before the job starts", bool(found), found)
    expect("read access to a normal folder is accepted", not problems({"name": "x", "path": docs, "access": "read"}))
    expect("a folder that does not exist is rejected", bool(problems({"name": "x", "path": scratch + "\\nope", "access": "read"})))

    # ---- part 2: a real job on real files, with local workers ----
    if not servers.read_state():
        print("\nNo swarm is up, so the live part was NOT run. Start one (servers.py up inkling 4) and run this again.")
    else:
        job = os.path.join(scratch, "livejob")
        os.makedirs(os.path.join(job, "checks"))
        os.makedirs(os.path.join(job, "inputs"))
        open(os.path.join(job, "checks", "check.py"), "w").write(
            "import sys\n"
            f"text = open({os.path.join(site, 'index.html')!r}, encoding='utf-8').read()\n"
            "bad = []\n"
            "if 'TBD' in text: bad.append('EXPECTED the opening hours in the page, SAW the placeholder TBD still there')\n"
            "if '9' not in text or '5' not in text: bad.append('EXPECTED the hours 9 and 5 from pc/docs/facts.txt in the page, SAW ' + repr(text[:200]))\n"
            "if '<h1>Old title</h1>' not in text: bad.append('EXPECTED the <h1> line unchanged, SAW ' + repr(text[:80]))\n"
            "print('\\n'.join(bad) or 'page has the hours and the title is untouched')\n"
            "sys.exit(1 if bad else 0)\n")
        json.dump({"name": "livejob", "goal": "Fill in the opening hours on the shop page from the facts file.",
                   "constraints": ["Change nothing else in the page."], "done_when": ["the page shows the hours"],
                   "folders": folders, "budget": {"max_attempts": 3, "max_minutes": 10, "max_turns": 12},
                   "nodes": [{"id": "hours", "outputs": ["done.txt"],
                              "prompt": "Read pc/docs/facts.txt and pc/site/index.html. Replace the text TBD in "
                                        "pc/site/index.html with the opening hours from the facts file (write the whole "
                                        "file back with write_file, keeping every other line exactly as it is). Then "
                                        "write done.txt with one line saying what you changed.",
                              "check": {"cmd": ["{python}", "-I", "checks/check.py"]}}]},
                  open(os.path.join(job, "job.json"), "w"))
        done = subprocess.run([sys.executable, "-I", os.path.join(HIVE, "hive.py"), "run", job], capture_output=True, text=True)
        page = open(os.path.join(site, "index.html")).read()
        expect("live: a local worker read one real file and correctly edited another", done.returncode == 0,
               (done.stdout.strip().splitlines() or ["no output"])[-2] + " | page now: " + page.replace("\n", " "))
        report = open(os.path.join(job, "run", "REPORT.md"), encoding="utf-8").read()
        expect("live: the report lists the changed file and the undo command", "Files changed on this PC (1)" in report and "undo" in report)
        undone = subprocess.run([sys.executable, "-I", os.path.join(HIVE, "hive.py"), "undo", job], capture_output=True, text=True)
        expect("live: undo puts the real file back byte for byte", undone.returncode == 0 and tree_hash(site) == before[0],
               undone.stdout.strip().splitlines()[-1])
finally:
    shutil.rmtree(scratch, ignore_errors=True)

print("\nRESULT:", "PASS" if not failures else f"FAIL ({len(failures)} of the checks)")
sys.exit(1 if failures else 0)
