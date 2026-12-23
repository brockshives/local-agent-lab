"""Compare a worker's record.json with the hidden expected answer. Exit 0 only if every field matches."""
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
    print(f"EXPECTED record.json to be valid JSON\nSAW: {exc}")
    sys.exit(1)
if not isinstance(got, dict):
    print("EXPECTED record.json to hold one JSON object\nSAW: " + type(got).__name__)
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
    print("\n".join(problems))
    sys.exit(1)
print(f"record.json matches the expected answer for {item['id']} on all 6 fields")
