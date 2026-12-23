"""Proves that a plan cannot fail good work by asking the checker for words the output was never going to hold.

  python -I tests\\test_plan_mentions.py        (run from the hive folder; no model, a second or two)

Seen 2026-12-22 with real models: asked for three quotes and who said each, the planner put "author of each quote"
in the step's "must_mention". The checker looks for those words letter for letter, so an output with all three quotes
and their authors failed twice and the job gave up. In six plans made straight afterwards, every one had at least
one such entry ("speaker of each quote", "discoverer", "definition", "example").
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIVE)
import foreman  # noqa: E402

failures = []
count = 0


def expect(label, expected, saw, detail=""):
    global count
    count += 1
    ok = expected == saw
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + (f"  | {detail}" if detail else "") +
          ("" if ok else f"\n       EXPECTED {expected!r}\n       SAW      {saw!r}"), flush=True)
    if not ok:
        failures.append(label)


REQUEST = "go to https://quotes.example/js/ and give me the first three quotes on that page with who said each one, and say Larkspur somewhere"
PLAN = {"understanding": "u", "goal": "g", "name": "n", "steps": [
    {"id": "read", "web": False, "output": "quotes.md", "format": "markdown",
     "instructions": "Open the page at https://quotes.example/js/ and read it. Write down the first three quotes shown on the page, each "
                     "with the name of the person who said it, exactly as the page shows them, and the address 10.20.30.40 beside them.",
     "must_mention": ["first three quotes", "author of each quote", "Larkspur", "10.20.30.40", "definition", "  "]},
    {"id": "each", "for_each": ["Ganymede", "Titan"], "output": "moon.md", "format": "markdown",
     "instructions": "Write three plain sentences about the moon {item}: which planet it goes round, how wide it is, and who first saw it. Use only what you are given.",
     "must_mention": ["{item}", "discoverer"]}]}

job, specs = foreman.build_job(json.loads(json.dumps(PLAN)), REQUEST)
expect("1. words that are in his request or in the step's own instructions are kept", True,
       all(word in specs["read"]["must_mention"] for word in ("first three quotes", "Larkspur", "10.20.30.40")),
       str(specs["read"]["must_mention"]))
expect("2. a description of what to include is not handed to the checker as words to find", [],
       [word for word in specs["read"]["must_mention"] if word in ("author of each quote", "definition")])
expect("3. in a step that repeats, the item itself is kept for each copy and a description is not",
       (["Ganymede"], ["Titan"]), (specs["each-001"]["must_mention"], specs["each-002"]["must_mention"]))
expect("4. the planner is told what the field is: exact words, never a description", (True, True),
       ("letter for letter" in foreman.SYSTEM, "never a description" in foreman.SYSTEM.lower()))

# the checker's own words when something is missing: the worker must be able to tell it is being asked for exact words
scratch = tempfile.mkdtemp(prefix="hive-mentiontest-")
try:
    with open(os.path.join(scratch, "quotes.md"), "w", encoding="utf-8") as handle:
        handle.write("1. \"A quote.\" by Albert Einstein\n2. \"Another.\" by Jane Austen\n3. \"A third.\" by Marilyn Monroe\nSource: https://quotes.example/js/\n")
    spec = os.path.join(scratch, "spec.json")
    with open(spec, "w", encoding="utf-8") as handle:
        json.dump({"output": "quotes.md", "format": "markdown", "min_words": 0, "max_words": 0, "json_keys": [],
                   "must_mention": ["Einstein", "Port Seton"], "needs_sources": False}, handle)
    done = subprocess.run([sys.executable, "-I", os.path.join(HIVE, "foreman_check.py"), scratch, spec],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    said = (done.stdout + done.stderr).strip()
    expect("5. the checker still fails an output that lacks words it was given", True, done.returncode != 0)
    expect("6. ...and says they are exact words to put in, naming only the ones missing", (True, True, False),
           ("these exact words" in said, "\"Port Seton\"" in said, "Einstein" in said), said[:200])
finally:
    shutil.rmtree(scratch, ignore_errors=True)

print(f"\nRESULT: {'ALL PASS' if not failures else 'FAIL'} ({count - len(failures)} of {count})")
sys.exit(1 if failures else 0)
