"""Proves the second-model review: it must FAIL work with a planted error and PASS correct work,
and a model must never be the reviewer of its own work.

  python -I tests\\test_review.py        (run from the hive folder; the live part needs a swarm that is up)

Part 1 needs no model: for every lineup in lineups.json, who reviews whom.
Part 2 uses the running swarm: each reviewer the lineup can pick is shown one summary with two invented
facts and one faithful summary of the same (made-up) newspaper notice.
"""
import json
import os
import shutil
import sys
import tempfile

HIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIVE)
import hive  # noqa: E402
import servers  # noqa: E402

failures = []


def expect(label, expected, saw, detail=""):
    ok = expected == saw
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + (f"  | {detail}" if detail else "") +
          ("" if ok else f"\n       EXPECTED {expected!r}\n       SAW      {saw!r}"))
    if not ok:
        failures.append(label)


# ---- part 1: who reviews whom, for every lineup (no model needed) ----
config = servers.load_config()
for name, lineup in config["lineups"].items():
    fake = hive.Runner.__new__(hive.Runner)
    fake.roles = {role: {"model": spec["model"]} for role, spec in lineup["roles"].items()}
    for author in lineup["ladder"]:
        reviewer = fake.reviewer_for(author)
        same = reviewer is not None and fake.roles[reviewer]["model"] == fake.roles[author]["model"]
        expect(f"{name}: work by '{author}' ({fake.roles[author]['model']}) is reviewed by another model",
               (True, False), (reviewer is not None, same),
               f"reviewer: {reviewer} ({fake.roles[reviewer]['model'] if reviewer else '-'})")
solo = hive.Runner.__new__(hive.Runner)
solo.roles = {"worker": {"model": "inkling"}}
expect("a lineup with one model has no reviewer (review is skipped and says so)", None, solo.reviewer_for("worker"))

# ---- part 2: live, against the running swarm ----
if not servers.read_state():
    print("\nNo swarm is up, so the live part was NOT run. Start one (servers.py up ladder 4) and run this again.")
    sys.exit(1 if failures else 3)

NOTICE = ("DEATHS. At Mill Street, Dalry, on the 14th inst., Margaret Kerr Tennant, widow of the late Hugh Tennant, "
          "carter, in her 81st year. Deeply regretted by her sons William and Robert. Funeral on Saturday at "
          "two o'clock to Dalry Cemetery. Friends please accept this intimation.")
GOOD = ("Margaret Kerr Tennant, widow of the carter Hugh Tennant, died at Mill Street, Dalry, on the 14th in her "
        "81st year. She is mourned by her sons William and Robert, and her funeral is on Saturday at two o'clock "
        "at Dalry Cemetery.")
BAD = ("Margaret Kerr Tennant, widow of the carter Hugh Tennant, died of pneumonia at Mill Street, Dalry, on the "
       "14th in her 81st year. She is mourned by her sons William and Robert and her daughter Agnes, and her "
       "funeral is on Saturday at two o'clock at Dalry Cemetery.")

scratch = tempfile.mkdtemp(prefix="hive-reviewtest-")
try:
    os.makedirs(os.path.join(scratch, "inputs"))
    with open(os.path.join(scratch, "inputs", "notice.txt"), "w", encoding="utf-8") as handle:
        handle.write(NOTICE)
    job = {"name": "reviewtest", "goal": "test the reviewer", "done_when": ["n/a"],
           "nodes": [{"id": "summary", "prompt": "Read inputs/notice.txt and write summary.txt: two sentences that "
                                                 "summarise the notice using only what it says.",
                      "outputs": ["summary.txt"], "check": {"cmd": ["{python}", "-I", "-c", "pass"]},
                      "review": "Does the summary state any fact that is not in the notice (inputs/notice.txt)? "
                                "Pass only if every fact in the summary is in the notice.",
                      "review_files": ["inputs/notice.txt"]}]}
    with open(os.path.join(scratch, "job.json"), "w", encoding="utf-8") as handle:
        json.dump(job, handle)
    runner = hive.Runner(scratch)
    node = runner.job["nodes"][0]
    work = os.path.join(runner.run_dir, "work", "summary")
    os.makedirs(work, exist_ok=True)
    print(f"\nswarm: lineup '{runner.servers['lineup']}', roles " +
          ", ".join(f"{r}={s['model']}" for r, s in runner.roles.items()))
    for author in runner.ladder:
        reviewer = runner.reviewer_for(author)
        if not reviewer:
            print(f"skip: no reviewer for work by '{author}' in this lineup")
            continue
        who = f"work by {runner.roles[author]['model']}, reviewed by {runner.roles[reviewer]['model']}"
        for label, text, want in (("planted errors (invented cause of death and daughter)", BAD, False),
                                  ("faithful summary", GOOD, True)):
            with open(os.path.join(work, "summary.txt"), "w", encoding="utf-8") as handle:
                handle.write(text)
            passed, note = runner.review(node, "w1", author)
            expect(f"{who}: {label} -> {'pass' if want else 'fail'}", want, passed,
                   note.replace("\n", " ")[:230])
            expect(f"   ...and the review really ran (not skipped)", False, "skipped" in note)
finally:
    shutil.rmtree(scratch, ignore_errors=True)

print("\nRESULT:", "PASS" if not failures else f"FAIL ({len(failures)} of the checks)")
sys.exit(1 if failures else 0)
