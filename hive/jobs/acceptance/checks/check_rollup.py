"""The roll-up CSV must list all six people sorted by date of death."""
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
    print(f"EXPECTED header row name,death_date,age,place\nSAW {rows[0] if rows else 'an empty file'}")
    sys.exit(1)
body = [row for row in rows[1:] if any(cell.strip() for cell in row)]
if len(body) != len(expected):
    print(f"EXPECTED {len(expected)} data rows (one per notice)\nSAW {len(body)}")
    sys.exit(1)
problems = []
for index, (row, want) in enumerate(zip(body, expected), 1):
    have = [squash(cell) for cell in row]
    need = [squash(want["name"]), squash(want["death_date"]), squash(want["age"]), squash(want["place"])]
    if have != need:
        problems.append(f"row {index}: SAW {row}; rows must be sorted by death_date, oldest first, and copy "
                        f"name, death_date, age, place from the records in deps/")
if problems:
    print("\n".join(problems))
    sys.exit(1)
print(f"family.csv has all {len(expected)} people in date order")
