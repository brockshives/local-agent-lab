"""Proves the acceptance checks themselves: each must FAIL on a wrong answer and PASS on a right one.

  python -I checks\\reference.py        (run from the job folder)

Uses a scratch folder under run\\_reference; the workers never see this file.
"""
import json
import os
import re
import shutil
import subprocess
import sys

JOB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIVE = os.path.dirname(os.path.dirname(JOB))
sys.path.insert(0, HIVE)
import hive  # noqa: E402
import paths  # noqa: E402

SCRATCH = os.path.join(JOB, "run", "_reference")
config = paths.resolve(json.load(open(os.path.join(HIVE, "lineups.json"), encoding="utf-8")))
if not os.path.isfile(config["blender"]):
    print("Blender was not found (its path goes in local.json, \"blender\", in the lab folder). Two of the "
          "acceptance checks run inside Blender, so this proof needs it.")
    sys.exit(3)
job = hive.load_job(JOB)
nodes = {node["id"]: node for node in job["nodes"]}

SOLUTIONS = {
    "parse_duration": '''import re
UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}
def parse_duration(text):
    text = text.strip().lower()
    if re.fullmatch(r"\\d+", text):
        return int(text)
    if not text or not re.fullmatch(r"(\\d+[dhms]\\s*)+", text):
        raise ValueError(text)
    seen, total = set(), 0
    for number, unit in re.findall(r"(\\d+)([dhms])", text):
        if unit in seen:
            raise ValueError(text)
        seen.add(unit)
        total += int(number) * UNITS[unit]
    return total
''',
    "merge_intervals": '''def merge_intervals(intervals):
    out = []
    for start, end in sorted(tuple(p) for p in intervals):
        if start > end:
            raise ValueError((start, end))
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out
''',
    "normalize_name": '''def _word(word):
    low = word.lower()
    if len(low) == 2 and low[1] == ".":
        return low.upper()
    if low.startswith("mc") and len(low) > 2:
        return "Mc" + low[2:].capitalize()
    if low.startswith("o'") and len(low) > 2:
        return "O'" + low[2:].capitalize()
    return low.capitalize()
def normalize_name(text):
    if not text or not text.strip():
        raise ValueError("empty")
    if "," in text:
        surname, given = text.split(",", 1)
        text = given + " " + surname
    return " ".join(_word(w) for w in text.split())
''',
}
BLENDER = {
    "blender-table": '''import bpy
bpy.data.objects.remove(bpy.data.objects["Cube"], do_unlink=True)
def box(name, size, center):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.active_object
    obj.scale = size
    obj.name = name
box("Top", (1.2, 0.8, 0.05), (0, 0, 0.725))
n = 1
for x in (-0.575, 0.575):
    for y in (-0.375, 0.375):
        box(f"Leg{n}", (0.05, 0.05, 0.70), (x, y, 0.35))
        n += 1
bpy.ops.wm.save_as_mainfile(filepath="scene.blend")
''',
    "blender-stairs": '''import bpy
bpy.data.objects.remove(bpy.data.objects["Cube"], do_unlink=True)
for i in range(1, 6):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.3 * (i - 1) + 0.15, 0.18 * i - 0.09))
    obj = bpy.context.active_object
    obj.scale = (1.0, 0.3, 0.18)
    obj.name = f"Step{i}"
bpy.ops.wm.save_as_mainfile(filepath="scene.blend")
''',
}


def run_check(node, work):
    item_path = os.path.join(SCRATCH, node["id"] + ".item.json")
    json.dump(node.get("item", {}), open(item_path, "w", encoding="utf-8"))
    subs = {"work": work, "job": JOB, "node": node["id"], "item": item_path, "python": sys.executable,
            "blender": config["blender"]}
    cmd = [re.sub(r"\{(\w+)\}", lambda m: subs.get(m.group(1), m.group(0)), part) for part in node["check"]["cmd"]]
    done = subprocess.run(cmd, cwd=JOB, capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = (done.stdout + done.stderr).strip().splitlines()
    return done.returncode == 0, (lines[-1] if lines else "")[:150]


def workspace(node_id):
    work = os.path.join(SCRATCH, node_id)
    os.makedirs(work, exist_ok=True)
    return work, hive.Workspace(work, JOB, job["net"]["allow"], config["blender"], os.path.join(JOB, "run", "cache"))


def main():
    shutil.rmtree(SCRATCH, ignore_errors=True)
    os.makedirs(SCRATCH)
    results = []

    def record(node_id, wrong_ok, right_ok, note):
        good = (not wrong_ok) and right_ok
        results.append(good)
        print(f"{'ok  ' if good else 'BAD '} {node_id:26} wrong answer {'PASSED (bad)' if wrong_ok else 'failed'}, "
              f"right answer {'passed' if right_ok else 'FAILED (bad)'}  | {note}")

    expected = {}
    for node_id, node in nodes.items():
        if not node_id.startswith("extract-"):
            continue
        work, ws = workspace(node_id)
        answer = json.load(open(os.path.join(JOB, "checks", "expected", node["item"]["id"] + ".json"), encoding="utf-8"))
        expected[node_id] = answer
        ws.write_file("record.json", json.dumps({**answer, "age": answer["age"] + 1}))
        wrong, _ = run_check(node, work)
        ws.write_file("record.json", json.dumps(answer))
        right, note = run_check(node, work)
        record(node_id, wrong, right, note)

    work, ws = workspace("rollup")
    rows = sorted(expected.values(), key=lambda r: r["death_date"])
    line = lambda r: f"{r['name']},{r['death_date']},{r['age']},{r['place']}"
    ws.write_file("family.csv", "name,death_date,age,place\n" + "\n".join(line(r) for r in reversed(rows)) + "\n")
    wrong, _ = run_check(nodes["rollup"], work)
    ws.write_file("family.csv", "name,death_date,age,place\n" + "\n".join(line(r) for r in rows) + "\n")
    right, note = run_check(nodes["rollup"], work)
    record("rollup", wrong, right, note)

    for name, source in SOLUTIONS.items():
        work, ws = workspace("code-" + name)
        ws.write_file("solution.py", f"def {name}(x):\n    return 0\n")
        wrong, _ = run_check(nodes["code-" + name], work)
        ws.write_file("solution.py", source)
        right, note = run_check(nodes["code-" + name], work)
        record("code-" + name, wrong, right, note)

    for node_id, source in BLENDER.items():
        work, ws = workspace(node_id)
        ws.write_file("build.py", source.replace("0.725", "0.9").replace("0.18 * i - 0.09", "0.18 * i"))
        ws.blender_run("build.py")
        wrong, _ = run_check(nodes[node_id], work)
        ws.write_file("build.py", source)
        out = ws.blender_run("build.py")
        right, note = run_check(nodes[node_id], work)
        record(node_id, wrong, right, note if right else note + " // " + out[-200:])

    work, ws = workspace("fetch-quote")
    url = "https://en.wikipedia.org/wiki/Ayr"
    page = ws.fetch_url(url)
    full = open(os.path.join(JOB, "run", "cache", __import__("hashlib").sha1(url.encode()).hexdigest() + ".txt"),
                encoding="utf-8").read()
    match = re.search(r"[^.]{20,200}River Ayr[^.]{0,200}\.", full)
    fact = {"source_url": url, "quote": "The River Ayr is famous for its purple salmon and flows uphill.",
            "claim": "A made-up sentence that is not on the page at all."}
    ws.write_file("fact.json", json.dumps(fact))
    wrong, _ = run_check(nodes["fetch-quote"], work)
    fact["quote"] = match.group(0).strip() if match else ""
    fact["claim"] = "The page describes where the River Ayr is in relation to the town."
    ws.write_file("fact.json", json.dumps(fact))
    right, note = run_check(nodes["fetch-quote"], work)
    record("fetch-quote", wrong, right, f"{note} (page {len(full):,} chars, first page {len(page):,})")

    try:
        ws.write_file("../escape.txt", "x")
        results.append(False)
        print("BAD  wall: a write outside the workspace was allowed")
    except hive.ToolError as exc:
        print(f"ok   wall: write outside the workspace refused ({exc})")
    try:
        ws.fetch_url("http://127.0.0.1:9292/running")
        results.append(False)
        print("BAD  wall: fetch of a local address was allowed")
    except hive.ToolError as exc:
        print(f"ok   wall: fetch of a site not on the list refused ({str(exc)[:60]})")
    ws.write_file("evil.py", "import os\nos.system('calc')\n")
    try:
        ws.blender_run("evil.py")
        results.append(False)
        print("BAD  wall: a Blender script importing os was run")
    except hive.ToolError as exc:
        print(f"ok   wall: Blender script importing os refused ({str(exc)[:50]})")
    print(f"\n{sum(results)} of {len(results)} checks behave correctly")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
