"""order.json must hold the order number, the delivery date and the correct total."""
import json
import os
import sys

try:
    got = json.load(open(os.path.join(sys.argv[1], "order.json"), encoding="utf-8"))
except ValueError as exc:
    print(f"EXPECTED order.json to be valid JSON\nSAW: {exc}")
    sys.exit(1)
want = {"order": 7741, "deliver": "2026-12-28", "total": 55.0}
problems = [f"{key}: SAW {got.get(key)!r}, which is not what inputs/order.txt gives (for total: add up quantity x price for every line)" for key, value in want.items()
            if not (isinstance(got, dict) and got.get(key) == value)]
if problems:
    print("\n".join(problems))
    sys.exit(1)
print("order.json has the right order number, delivery date and total (55.0)")
