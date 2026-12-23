"""Writes the acceptance job: inputs, hidden expected answers and job.json.

  python -I build_job.py

13 nodes: 6 newspaper-notice extractions, 1 roll-up that depends on them, 3 functions with hidden
tests, 2 Blender scenes built headless, 1 fetch-and-quote. Names and notices are invented.
The workers can read inputs\\ only; checks\\ (expected answers, tests) is never shown to them.
"""
import datetime
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def put(rel, text):
    path = os.path.join(HERE, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


assert datetime.date(1887, 3, 18).strftime("%A") == "Friday"
assert datetime.date(1902, 6, 3).strftime("%A") == "Tuesday"
assert datetime.date(1910, 12, 31).strftime("%A") == "Saturday"
assert datetime.date(1932, 8, 12).strftime("%A") == "Friday"

NOTICES = [
    ("c01", "THE AYRSHIRE COURIER.  Friday, March 18, 1887.\n\nDEATHS.\n\n"
            "At Kilmarnock, on the 14th inst., Mr. ANDREW McCRINDLE, weaver, aged 67 years. He leaves a widow, "
            "Jean, and three sons, William, Hugh and Robert, to mourn his loss. Friends will please accept this "
            "intimation.\n",
     {"name": "Andrew McCrindle", "death_date": "1887-03-14", "age": 67, "place": "Kilmarnock",
      "spouse": "Jean", "children": ["William", "Hugh", "Robert"]}),
    ("c02", "THE CARRICK HERALD.  Tuesday, June 3, 1902.\n\nDEATHS.\n\n"
            "At Dalry, on the 28th ult., Mrs. MARGARET DUNLOP, relict of the late Thomas Dunlop, farmer, in her "
            "81st year. She is survived by a daughter, Agnes, with whom she had lately resided.\n",
     {"name": "Margaret Dunlop", "death_date": "1902-05-28", "age": 80, "place": "Dalry",
      "spouse": "Thomas", "children": ["Agnes"]}),
    ("c03", "THE COAST ADVERTISER\n\nDEATHS\n\n"
            "At Gir van, on Sunday the 9th Octobcr 1921, JAMES KENNEDY BLAIR, fisherman, aged 54. Deeply "
            "regretted by his wife Mary and family. Funeral on Wcdnesday at 2 o'clock to the Doune Cemetery.\n",
     {"name": "James Kennedy Blair", "death_date": "1921-10-09", "age": 54, "place": "Girvan",
      "spouse": "Mary", "children": []}),
    ("c04", "THE AYRSHIRE COURIER.  January 6, 1899.\n\nDEATHS.\n\n"
            "Suddenly, at Maybole, on 2nd January 1899, ELIZABETH HANNAH, spinster, aged 39, eldest daughter "
            "of the late John Hannah, shoemaker. Much respected in the town.\n",
     {"name": "Elizabeth Hannah", "death_date": "1899-01-02", "age": 39, "place": "Maybole",
      "spouse": None, "children": []}),
    ("c05", "THE AYR OBSERVER.  Saturday, December 31, 1910.\n\nDEATHS.\n\n"
            "At 12 Fort Street, Ayr, on the 30th inst., DAVID WALLACE MUIR, retired schoolmaster, in his 75th "
            "year; beloved husband of Isabella Tait. Sons James and Alexander, and daughters Helen and Grace, "
            "survive him.\n",
     {"name": "David Wallace Muir", "death_date": "1910-12-30", "age": 74, "place": "Ayr",
      "spouse": "Isabella", "children": ["James", "Alexander", "Helen", "Grace"]}),
    ("c06", "THE CUMNOCK CHRONICLE.  Friday, August 12, 1932.\n\nLOCAL NEWS.\n\n"
            "The funeral of Mr. Peter Gemmell, coal merchant, Cumnock, who died at his home in the town on "
            "the 9th of this month at the age of 62, took place yesterday to the New Cemetery. The service was "
            "conducted by the Rev. Mr. Laird. Mr. Gemmell is survived by his wife, Sarah, and one son, "
            "Matthew. Provost Hyslop was among the large company present.\n",
     {"name": "Peter Gemmell", "death_date": "1932-08-09", "age": 62, "place": "Cumnock",
      "spouse": "Sarah", "children": ["Matthew"]}),
]

EXTRACT_PROMPT = """Read inputs/notices/{{item.id}}.txt, an old newspaper death notice (scanned, so a few letters may be wrong).
Write record.json with exactly these keys for the person who died:
- "name": full name in normal capitalisation, without Mr./Mrs. and without the occupation
- "death_date": the date of death as YYYY-MM-DD. "inst." means the month of the newspaper's own date; "ult." means the month before it
- "age": whole completed years as a number. "in her 81st year" means 80
- "place": the town where the person died, spelled correctly
- "spouse": the husband's or wife's given name as printed, or null if none is mentioned
- "children": list of the children's given names as printed, [] if none are named
Use only what the notice says."""

for cid, text, expected in NOTICES:
    put(f"inputs/notices/{cid}.txt", text)
    put(f"checks/expected/{cid}.json", json.dumps(expected, indent=1))
put("inputs/notices.jsonl", "".join(json.dumps({"id": cid}) + "\n" for cid, _t, _e in NOTICES))

CODE = {
    "parse_duration": (
        "Write solution.py with a function parse_duration(text) that returns a whole number of seconds.\n"
        "Rules: the text is one or more parts, each a whole number followed by a unit d, h, m or s "
        "(days, hours, minutes, seconds), optionally separated by spaces: '1h30m' -> 5400, '2d 3h' -> 183600, "
        "'45s' -> 45. A bare whole number with no unit is seconds: '90' -> 90. Upper-case units are fine. "
        "Leading and trailing spaces are ignored. Anything else (empty text, unknown unit, a unit without a "
        "number, a decimal, a negative number, a repeated unit such as '1h2h') raises ValueError. "
        "Standard library only.",
        """import solution
f = solution.parse_duration
def bad(text):
    try:
        f(text)
    except ValueError:
        return True
    return False
CASES = [("1h30m", 5400), ("2d 3h", 183600), ("45s", 45), ("90", 90), (" 10M ", 600), ("1d1h1m1s", 90061),
         ("0s", 0), ("3H 20m", 12000)]
BAD = ["", "   ", "5x", "h", "1.5h", "-5s", "1h2h", "10 minutes", "m5"]
"""),
    "merge_intervals": (
        "Write solution.py with a function merge_intervals(intervals) that takes a list of (start, end) pairs "
        "of whole numbers and returns a new list of (start, end) tuples, sorted by start, where overlapping "
        "or touching intervals are merged: [(1,3),(2,6),(8,10)] -> [(1,6),(8,10)] and [(1,2),(2,3)] -> "
        "[(1,3)]. Input order is arbitrary and the input list must not be changed. An empty list returns []. "
        "If any pair has start greater than end, raise ValueError. Standard library only.",
        """import solution
f = solution.merge_intervals
def bad(value):
    try:
        f(value)
    except ValueError:
        return True
    return False
try:
    _src = [(5, 7), (1, 3)]
    _out = f(_src)
except Exception as exc:
    _src, _out = None, repr(exc)
CASES = [([(1, 3), (2, 6), (8, 10)], [(1, 6), (8, 10)]), ([(1, 2), (2, 3)], [(1, 3)]), ([], []),
         ([(8, 10), (1, 3), (2, 6)], [(1, 6), (8, 10)]), ([(1, 10), (2, 3), (4, 5)], [(1, 10)]),
         ([(4, 4)], [(4, 4)]), ([(-3, -1), (-2, 0)], [(-3, 0)]), ([(1, 2), (5, 6)], [(1, 2), (5, 6)])]
BAD = [[(3, 1)]]
EXTRA = [("the input list to be left unchanged", _src == [(5, 7), (1, 3)]),
         ("merge_intervals([(5, 7), (1, 3)]) to return [(1, 3), (5, 7)]", _out == [(1, 3), (5, 7)])]
"""),
    "normalize_name": (
        "Write solution.py with a function normalize_name(text) for a family-tree index.\n"
        "Input is either 'SURNAME, Given Names' or 'Given Names Surname' with messy spacing and capitals. "
        "Return 'Given Names Surname' with single spaces and each word capitalised (first letter upper, rest "
        "lower). Two exceptions inside any word: a word starting with 'mc' becomes 'Mc' plus a capital "
        "(mcdonald -> McDonald), and a word starting with \"o'\" becomes \"O'\" plus a capital (o'neil -> "
        "O'Neil). A single letter followed by a full stop is an initial and stays upper-case with its full "
        "stop ('a.' -> 'A.'). Examples: '  mcDONALD,  john  a. ' -> 'John A. McDonald'; 'mary ANN o'neil' -> "
        "\"Mary Ann O'Neil\"; 'BLAIR, james kennedy' -> 'James Kennedy Blair'. Empty or blank text raises "
        "ValueError. Standard library only.",
        """import solution
f = solution.normalize_name
def bad(text):
    try:
        f(text)
    except ValueError:
        return True
    return False
CASES = [("  mcDONALD,  john  a. ", "John A. McDonald"), ("mary ANN o'neil", "Mary Ann O'Neil"),
         ("BLAIR, james kennedy", "James Kennedy Blair"), ("andrew mccrindle", "Andrew McCrindle"),
         ("O'HARA,   bridget", "Bridget O'Hara"), ("  hugh   WALLACE ", "Hugh Wallace"),
         ("MUIR, d. w.", "D. W. Muir")]
BAD = ["", "    "]
"""),
}
for name, (_prompt, test) in CODE.items():
    put(f"checks/code_tests/{name}.py", test)

put("checks/check_record.py", '''"""Compare a worker's record.json with the hidden expected answer. Exit 0 only if every field matches."""
import json
import os
import re
import sys

work, item_path = sys.argv[1], sys.argv[2]
item = json.load(open(item_path, encoding="utf-8"))
expected = json.load(open(os.path.join(os.path.dirname(__file__), "expected", item["id"] + ".json"), encoding="utf-8"))
try:
    got = json.load(open(os.path.join(work, "record.json"), encoding="utf-8"))
except ValueError as exc:
    print(f"EXPECTED record.json to be valid JSON\\nSAW: {exc}")
    sys.exit(1)
if not isinstance(got, dict):
    print("EXPECTED record.json to hold one JSON object\\nSAW: " + type(got).__name__)
    sys.exit(1)
squash = lambda value: re.sub(r"[^a-z0-9]", "", str(value).lower())
problems = []
want_keys = ["name", "death_date", "age", "place", "spouse", "children"]
if sorted(got) != sorted(want_keys):
    problems.append(f"keys: EXPECTED exactly {want_keys}, SAW {sorted(got)}")
if squash(got.get("name")) != squash(expected["name"]):
    problems.append(f"name: SAW {got.get('name')!r}, which is not the full name of the person who died as the task defines it")
if got.get("death_date") != expected["death_date"]:
    problems.append(f"death_date: SAW {got.get('death_date')!r}, which is not the date of death (format YYYY-MM-DD; re-read the notice and the newspaper's own date)")
if got.get("age") != expected["age"] or isinstance(got.get("age"), bool):
    problems.append(f"age: SAW {got.get('age')!r}, which is not the completed age in years as a number")
if squash(got.get("place")) != squash(expected["place"]):
    problems.append(f"place: SAW {got.get('place')!r}, which is not the town of death spelled correctly")
if expected["spouse"] is None:
    if got.get("spouse") is not None:
        problems.append(f"spouse: SAW {got.get('spouse')!r}, but the notice mentions no husband or wife (use null)")
elif squash(expected["spouse"]) not in squash(got.get("spouse")):
    problems.append(f"spouse: SAW {got.get('spouse')!r}, which is not the spouse's given name as printed")
children = got.get("children")
if not isinstance(children, list) or sorted(squash(c) for c in children) != sorted(squash(c) for c in expected["children"]):
    problems.append(f"children: SAW {children!r}, which is not the list of children named in the notice (given names only)")
if problems:
    print("\\n".join(problems))
    sys.exit(1)
print(f"record.json matches the expected answer for {item['id']} on all 6 fields")
''')

put("checks/check_rollup.py", '''"""The roll-up CSV must list all six people sorted by date of death."""
import csv
import json
import os
import re
import sys

work = sys.argv[1]
folder = os.path.join(os.path.dirname(__file__), "expected")
expected = sorted((json.load(open(os.path.join(folder, name), encoding="utf-8")) for name in os.listdir(folder)),
                  key=lambda row: row["death_date"])
squash = lambda value: re.sub(r"[^a-z0-9]", "", str(value).lower())
with open(os.path.join(work, "family.csv"), encoding="utf-8-sig", newline="") as handle:
    rows = list(csv.reader(handle))
if not rows or [cell.strip() for cell in rows[0]] != ["name", "death_date", "age", "place"]:
    print(f"EXPECTED header row name,death_date,age,place\\nSAW {rows[0] if rows else 'an empty file'}")
    sys.exit(1)
body = [row for row in rows[1:] if any(cell.strip() for cell in row)]
if len(body) != len(expected):
    print(f"EXPECTED {len(expected)} data rows (one per notice)\\nSAW {len(body)}")
    sys.exit(1)
problems = []
for index, (row, want) in enumerate(zip(body, expected), 1):
    have = [squash(cell) for cell in row]
    need = [squash(want["name"]), squash(want["death_date"]), squash(want["age"]), squash(want["place"])]
    if have != need:
        problems.append(f"row {index}: SAW {row}; rows must be sorted by death_date, oldest first, and copy "
                        f"name, death_date, age, place from the records in deps/")
if problems:
    print("\\n".join(problems))
    sys.exit(1)
print(f"family.csv has all {len(expected)} people in date order")
''')

put("checks/run_code_test.py", '''"""Run the hidden test for one function against the worker's solution.py, in a separate process."""
import os
import subprocess
import sys

work, name = sys.argv[1], sys.argv[2]
test = os.path.join(os.path.dirname(__file__), "code_tests", name + ".py")
driver = (
    "import sys; sys.path.insert(0, sys.argv[1]); ns = {}; exec(open(sys.argv[2]).read(), ns)\\n"
    "fails = []\\n"
    "for arg, want in ns['CASES']:\\n"
    "    try:\\n"
    "        got = ns['f'](arg)\\n"
    "    except Exception as exc:\\n"
    "        got = 'raised ' + type(exc).__name__ + ': ' + str(exc)\\n"
    "    if got != want: fails.append(f'input {arg!r}: EXPECTED {want!r}, SAW {got!r}')\\n"
    "for arg in ns['BAD']:\\n"
    "    if not ns['bad'](arg): fails.append(f'input {arg!r}: EXPECTED ValueError, SAW no ValueError')\\n"
    "for label, ok in ns.get('EXTRA', []):\\n"
    "    if not ok: fails.append('EXPECTED ' + label + ', SAW it does not hold')\\n"
    "total = len(ns['CASES']) + len(ns['BAD']) + len(ns.get('EXTRA', []))\\n"
    "print('\\\\n'.join(fails[:8]) if fails else f'all {total} hidden test cases pass')\\n"
    "sys.exit(1 if fails else 0)\\n"
)
try:
    done = subprocess.run([sys.executable, "-I", "-c", driver, work, test], capture_output=True, text=True,
                          timeout=30, cwd=work)
except subprocess.TimeoutExpired:
    print("EXPECTED the tests to finish in 30 seconds\\nSAW a timeout (infinite loop?)")
    sys.exit(1)
print((done.stdout + done.stderr).strip()[-2000:])
sys.exit(done.returncode)
''')

BLENDER_CHECK_HEAD = '''"""Runs inside Blender with the worker's scene.blend open. Exit 1 with EXPECTED/SAW lines on failure."""
import sys
import bpy
from mathutils import Vector

def bounds(obj):
    points = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    return ([min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)])

problems = []
meshes = {obj.name: obj for obj in bpy.data.objects if obj.type == "MESH"}
def need(name):
    if name not in meshes:
        problems.append(f"EXPECTED a mesh object named '{name}', SAW mesh objects {sorted(meshes)}")
        return None
    return bounds(meshes[name])
if "Cube" in meshes:
    problems.append("EXPECTED the default Cube to be deleted, SAW it is still in the scene")
'''
BLENDER_CHECK_TAIL = '''
if problems:
    print("CHECK FAILED")
    print("\\n".join(problems[:8]))
    sys.exit(1)
print("CHECK PASSED: " + SUMMARY)
'''
put("checks/check_table.py", BLENDER_CHECK_HEAD + '''
SUMMARY = "table top and four legs have the required names, sizes and positions"
top = need("Top")
if top:
    size = [top[1][i] - top[0][i] for i in range(3)]
    if abs(size[0] - 1.2) > 0.02 or abs(size[1] - 0.8) > 0.02 or abs(size[2] - 0.05) > 0.01:
        problems.append(f"EXPECTED Top to measure 1.2 x 0.8 x 0.05 m, SAW {[round(v, 3) for v in size]}")
    if abs(top[1][2] - 0.75) > 0.01:
        problems.append(f"EXPECTED the upper face of Top at height 0.75 m, SAW {round(top[1][2], 3)}")
for index in range(1, 5):
    leg = need(f"Leg{index}")
    if leg and top:
        if abs(leg[0][2]) > 0.01:
            problems.append(f"EXPECTED Leg{index} to stand on the floor (lowest point z = 0), SAW z = {round(leg[0][2], 3)}")
        if abs(leg[1][2] - top[0][2]) > 0.01:
            problems.append(f"EXPECTED Leg{index} to reach the underside of Top (z = {round(top[0][2], 3)}), SAW its highest point at z = {round(leg[1][2], 3)}")
        if leg[0][0] < top[0][0] - 0.001 or leg[1][0] > top[1][0] + 0.001 or leg[0][1] < top[0][1] - 0.001 or leg[1][1] > top[1][1] + 0.001:
            problems.append(f"EXPECTED Leg{index} to sit inside the outline of Top, SAW it sticking out")
''' + BLENDER_CHECK_TAIL)
put("checks/check_stairs.py", BLENDER_CHECK_HEAD + '''
SUMMARY = "five steps with the required names, sizes and rise"
for index in range(1, 6):
    step = need(f"Step{index}")
    if step:
        size = [step[1][i] - step[0][i] for i in range(3)]
        if abs(size[0] - 1.0) > 0.02 or abs(size[1] - 0.3) > 0.02 or abs(size[2] - 0.18) > 0.01:
            problems.append(f"EXPECTED Step{index} to measure 1.0 x 0.3 x 0.18 m, SAW {[round(v, 3) for v in size]}")
        if abs(step[1][2] - 0.18 * index) > 0.01:
            problems.append(f"EXPECTED the upper face of Step{index} at height {round(0.18 * index, 2)} m, SAW {round(step[1][2], 3)}")
        if abs(step[0][1] - 0.3 * (index - 1)) > 0.01:
            problems.append(f"EXPECTED Step{index} to start at y = {round(0.3 * (index - 1), 2)} m, SAW y = {round(step[0][1], 3)}")
''' + BLENDER_CHECK_TAIL)

put("checks/check_quote.py", '''"""The quote must appear word for word in the page the worker fetched (read from the fetch cache)."""
import hashlib
import json
import os
import re
import sys

work, job = sys.argv[1], sys.argv[2]
try:
    fact = json.load(open(os.path.join(work, "fact.json"), encoding="utf-8"))
except ValueError as exc:
    print(f"EXPECTED fact.json to be valid JSON\\nSAW: {exc}")
    sys.exit(1)
flat = lambda text: re.sub(r"\\s+", " ", str(text)).strip()
problems = []
if not isinstance(fact, dict) or sorted(fact) != ["claim", "quote", "source_url"]:
    print(f"EXPECTED one object with exactly the keys claim, quote, source_url\\nSAW {sorted(fact) if isinstance(fact, dict) else type(fact).__name__}")
    sys.exit(1)
url = str(fact["source_url"])
cache = os.path.join(job, "run", "cache", hashlib.sha1(url.encode("utf-8")).hexdigest() + ".txt")
if not os.path.exists(cache):
    problems.append(f"source_url: SAW {url!r}, which is not a page you fetched with fetch_url (use the exact URL you fetched)")
else:
    page = flat(open(cache, encoding="utf-8").read())
    quote = flat(fact["quote"])
    if len(quote) < 40:
        problems.append(f"quote: EXPECTED at least 40 characters copied from the page, SAW {len(quote)}")
    elif quote not in page:
        problems.append("quote: EXPECTED text copied word for word from the fetched page, SAW text that is not on the page. Copy it exactly from the fetch_url result")
    elif "river ayr" not in quote.lower():
        problems.append("quote: EXPECTED a passage that mentions the River Ayr, SAW one that does not")
if len(flat(fact["claim"])) < 20:
    problems.append("claim: EXPECTED one sentence in your own words, SAW almost nothing")
if problems:
    print("\\n".join(problems))
    sys.exit(1)
print("quote found word for word in the fetched page and mentions the River Ayr")
''')

BLENDER_RULES = ("Blender starts with a default Cube, Camera and Light: delete the Cube. Units are metres, Z is up. "
                 "Name each object exactly as given (set obj.name). The script must end by saving the scene with "
                 "bpy.ops.wm.save_as_mainfile(filepath='scene.blend'). Use only bpy, bmesh, mathutils and math; "
                 "do not import os or sys. Write the script to build.py, run it with blender_run, read the "
                 "output, fix any error, then call finish.")
nodes = [
    {"foreach": "inputs/notices.jsonl", "id": "extract-{{item.id}}", "prompt": EXTRACT_PROMPT,
     "outputs": ["record.json"],
     "check": {"cmd": ["{python}", "-I", "checks/check_record.py", "{work}", "{item}"]}},
    {"id": "rollup", "needs": [f"extract-{cid}" for cid, _t, _e in NOTICES],
     "prompt": "The finished records are in deps/<step>/record.json (six of them; use list_files with folder "
               "'deps'). Write family.csv with the header line name,death_date,age,place and one line per "
               "person, sorted by death_date with the oldest first. Copy the values exactly from the records.",
     "outputs": ["family.csv"],
     "check": {"cmd": ["{python}", "-I", "checks/check_rollup.py", "{work}"]}},
]
for name, (prompt, _test) in CODE.items():
    nodes.append({"id": f"code-{name}", "prompt": prompt, "outputs": ["solution.py"],
                  "check": {"cmd": ["{python}", "-I", "checks/run_code_test.py", "{work}", name]}})
nodes += [
    {"id": "blender-table", "tools": ["list_files", "read_file", "write_file", "blender_run", "finish"],
     "prompt": "Build a simple table in Blender. A box named Top measuring 1.2 (X) by 0.8 (Y) by 0.05 (Z) "
               "whose upper face is at height 0.75. Four square legs named Leg1, Leg2, Leg3, Leg4, each "
               "0.05 by 0.05 in cross-section, standing on the floor (Z = 0) and reaching exactly up to the "
               "underside of Top, one in each corner and fully inside the outline of Top. " + BLENDER_RULES,
     "outputs": ["build.py", "scene.blend"],
     "check": {"cmd": ["{blender}", "--background", "{work}/scene.blend", "--python-exit-code", "1",
                       "--python", "{job}/checks/check_table.py"]}},
    {"id": "blender-stairs", "tools": ["list_files", "read_file", "write_file", "blender_run", "finish"],
     "prompt": "Build a straight flight of five steps in Blender. Each step is a box 1.0 wide (X), 0.3 deep "
               "(Y) and 0.18 high (Z), named Step1 to Step5. Step1 starts at Y = 0 and sits on the floor, so "
               "its upper face is at height 0.18. Each next step starts 0.3 further along Y and its upper "
               "face is 0.18 higher than the one before (Step5's upper face is at 0.90). " + BLENDER_RULES,
     "outputs": ["build.py", "scene.blend"],
     "check": {"cmd": ["{blender}", "--background", "{work}/scene.blend", "--python-exit-code", "1",
                       "--python", "{job}/checks/check_stairs.py"]}},
    {"id": "fetch-quote", "tools": ["list_files", "read_file", "write_file", "fetch_url", "finish"],
     "prompt": "Fetch https://en.wikipedia.org/wiki/Ayr with fetch_url (the page is long; read further pages "
               "with offset if you need to). Find a sentence that mentions the River Ayr. Write fact.json with "
               "exactly three keys: \"source_url\" (the exact URL you fetched), \"quote\" (that sentence, "
               "copied character for character from the fetched text, at least 40 characters), and \"claim\" "
               "(one sentence in your own words saying what the quote tells us).",
     "outputs": ["fact.json"],
     "check": {"cmd": ["{python}", "-I", "checks/check_quote.py", "{work}", "{job}"]}},
]
job = {
    "name": "acceptance",
    "goal": "Prove the swarm can finish mixed small jobs unattended: newspaper notices to records, functions "
            "to a spec, Blender scenes to measurements, and a quoted web fact.",
    "constraints": ["Use only the material given and the tools provided.",
                    "Do not guess: if the material does not say it, leave it out as the task instructs."],
    "done_when": ["every node's scripted check exits 0",
                  "nodes that fail on every rung of the ladder are listed in run/ESCALATED.md"],
    "join": "settled",
    "net": {"allow": ["en.wikipedia.org"]},
    "budget": {"max_attempts": 3, "max_minutes": 90, "max_turns": 16, "max_tokens_per_turn": 6000},
    "nodes": nodes,
}
put("job.json", json.dumps(job, indent=1))
print(f"wrote job.json with {len(nodes)} node specs, {len(NOTICES)} notices, {len(CODE)} code tests")
