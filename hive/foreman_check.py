"""The general-purpose check used by jobs the foreman plans (copied into each such job as checks\\generic_check.py).

  generic_check.py <work folder> <spec.json>

The spec says what the step's output file must look like. It cannot judge whether the content is right:
that is what the step's review question (answered by a second model) is for. It catches the mechanical
failures: missing or empty file, wrong format, too short or too long, required things not mentioned,
placeholders left in, code that does not compile.
"""
import json
import os
import re
import subprocess
import sys

work, spec = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8"))
path = os.path.join(work, spec["output"])
problems = []
try:
    text = open(path, encoding="utf-8", errors="replace").read()
except OSError:
    print(f"EXPECTED the file {spec['output']}, SAW: it was not written")
    sys.exit(1)
if not text.strip():
    print(f"EXPECTED {spec['output']} to have content, SAW an empty file")
    sys.exit(1)

kind = spec.get("format", "text")
words = len(text.split())
if spec.get("min_words") and words < spec["min_words"]:
    problems.append(f"EXPECTED at least {spec['min_words']} words, SAW {words}")
if spec.get("max_words") and words > spec["max_words"]:
    problems.append(f"EXPECTED at most {spec['max_words']} words, SAW {words}")
if kind == "json":
    try:
        data = json.loads(text)
        rows = data if isinstance(data, list) else [data]
        for key in spec.get("json_keys", []):
            if any(not isinstance(row, dict) or key not in row for row in rows):
                problems.append(f"EXPECTED every entry to have the key \"{key}\", SAW it missing")
    except ValueError as exc:
        problems.append(f"EXPECTED valid JSON, SAW: {exc}")
if kind == "python":
    done = subprocess.run([sys.executable, "-I", "-m", "py_compile", path], capture_output=True, text=True)
    if done.returncode != 0:
        problems.append("EXPECTED Python that compiles, SAW: " + (done.stderr.strip().splitlines() or ["an error"])[-1])
low = text.lower()
missing = [m for m in spec.get("must_mention", []) if m.lower() not in low]
if missing:
    problems.append("EXPECTED these exact words somewhere in the output, spelt just like this: " + ", ".join(f'"{m}"' for m in missing))
if spec.get("needs_sources") and not re.search(r"https?://\S+", text):
    problems.append("EXPECTED the web addresses of the sources used, SAW none")
left = [p for p in ("TODO", "TBD", "[insert", "lorem ipsum", "<placeholder") if p.lower() in low]
if left:
    problems.append("EXPECTED finished work, SAW placeholders left in: " + ", ".join(left))
if problems:
    print("\n".join(problems))
    sys.exit(1)
print(f"{spec['output']}: {words} words, format {kind} ok" + (", sources given" if spec.get("needs_sources") else ""))
