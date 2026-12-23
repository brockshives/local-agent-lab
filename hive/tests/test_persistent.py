"""Persistent mode, start to finish, with no model and no graphics card.

    python -I tests\\test_persistent.py        (from the hive folder; touches nothing of the real panel, swarm or jobs)

The loop, the job folder and the panel's wiring are the real code. The "models" and the job runner are scripted
(tests\\persist_fake.py): each test says what the foreman plans, which steps pass and what the supervisor rules.
Everything is written in a temporary folder. The Windows start-up entry is tested under its own test name.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HIVE = os.path.dirname(HERE)
sys.path.insert(0, HIVE)
sys.path.insert(0, HERE)
import foreman   # noqa: E402
import hive      # noqa: E402
import persist   # noqa: E402
from persist_fake import Cut, FakeOps, draft   # noqa: E402

FAILED = []
TEMP = tempfile.mkdtemp(prefix="hive-persist-")


def expect(label, ok, saw=None, want=None):
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f"\n       EXPECTED: {want if want is not None else 'true'}\n       SAW: {str(saw)[:500]}"))
    if not ok:
        FAILED.append(label)


def fresh(name, script=None, hours=0, said="Find every newspaper article about the Hartwell family in Ayrshire."):
    """A new job in its own folders, with its scripted world."""
    base = os.path.join(TEMP, name)
    os.makedirs(os.path.join(base, "jobs"), exist_ok=True)
    mission = persist.Mission.new(os.path.join(base, "persistent"))
    ops = FakeOps(os.path.join(base, "jobs"), script)
    mission.hear(said)
    mission.begin(hours=hours, lineup="inkling", agents=2, vision=False, autostart_on=False, said=said)
    return mission, ops, persist.Runner(mission, ops)


def text_of(mission, name):
    try:
        with open(mission.path(name), encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return ""


ON_TRACK = '{"verdict": "on_track", "why": "Two papers searched, three still to do.", "instruction": "Search the Kilmarnock Standard and the Ardrossan Herald next."}'
FINISHED = 'Here is my ruling.\n```json\n{"verdict": "Finished", "why": "All five papers are covered and one list holds it all.", "instruction": ""}\n```'

# ---------------------------------------------------------------- A. his words -> time, and the supervisor's answer
print("A. reading a time out of his words, and the supervisor's answer")
for said, want in (("keep searching the archive for 12 hours", 43200), ("work on this for two days", 172800),
                   ("run for about 90 minutes then report", 5400), ("find every article about the family", 0),
                   ("Find every newspaper article about the Hartwell family for 3 hours.", 10800),
                   ("I worked there for 3 years", 0)):
    expect(f"A. \"{said}\" -> {want} seconds", persist.asked_seconds(said) == want, persist.asked_seconds(said), want)
verdict = persist.read_verdict(FINISHED)
expect("A. a verdict inside other words and code fences is read, and \"Finished\" counts as finished",
       bool(verdict) and verdict["verdict"] == "finished", verdict)
expect("A. \"on track\" with a space is read", (persist.read_verdict('{"verdict": "On Track", "why": "x", "instruction": "y"}') or {}).get("verdict") == "on_track")
expect("A. an answer with no usable verdict counts as not read", persist.read_verdict("I think it is going fine {maybe}") is None)
expect("A. an unknown verdict counts as not read", persist.read_verdict('{"verdict": "great"}') is None)

# ---------------------------------------------------------------- B. a whole job: three rounds, then finished
print("B. a whole job: three rounds, the supervisor sends it on twice, then rules it finished")
mission, ops, runner = fresh("whole", {"plans": [draft(1, questions=["Which years matter most?"])], "checks": [ON_TRACK, ON_TRACK, FINISHED]})
runner.loop()
st = mission.state
expect("B. three rounds were planned and run, with nobody pressing Run", len(ops.briefs) == 3 and len(ops.ran) == 3, (len(ops.briefs), ops.ran))
expect("B. each round is its own job folder", len(set(ops.ran)) == 3 and all(os.path.isfile(os.path.join(ops.jobs, n, "job.json")) for n in ops.ran), ops.ran)
expect("B. the job ended by itself: not running, status done", not mission.active and st["status"] == "done" and st["phase"] == "ended", (st.get("active"), st.get("status")))
expect("B. it says why it ended", st["end_reason"] == "The supervisor ruled it finished.", st.get("end_reason"))
expect("B. round 1's brief holds the job in his words and no earlier rounds",
       "Hartwell family in Ayrshire" in ops.briefs[0] and "THIS IS ROUND 1" in ops.briefs[0] and "WHAT THE EARLIER ROUNDS DID" not in ops.briefs[0], ops.briefs[0][:300])
expect("B. the foreman is told how many agents there are, and to give every one of them something to do",
       "THE TEAM: 2 agents work at the same time" in ops.briefs[0] and "at least that many steps that do not depend on each other" in persist.RULES, ops.briefs[0][:900])
expect("B. round 2's brief holds the supervisor's order", "Kilmarnock Standard and the Ardrossan Herald" in ops.briefs[1] and "THE SUPERVISOR'S ORDER" in ops.briefs[1], ops.briefs[1][-900:])
expect("B. round 2's brief holds round 1's write-up", "The round found two articles" in ops.briefs[1] and "3 of 3 steps passed" in ops.briefs[1], ops.briefs[1][:900])
expect("B. round 2's brief names round 1's finished file as workers will see it", "pc/earlier/round-01/combine/all.md" in ops.briefs[1], ops.briefs[1][-700:])
job2 = json.load(open(os.path.join(ops.jobs, ops.ran[1], "job.json"), encoding="utf-8"))
earlier = [f for f in job2["folders"] if f["name"] == "earlier"]
expect("B. round 2's job can read the earlier rounds' files, and only read them",
       len(earlier) == 1 and earlier[0]["access"] == "read" and os.path.samefile(earlier[0]["path"], mission.path("rounds")), job2["folders"])
job1 = json.load(open(os.path.join(ops.jobs, ops.ran[0], "job.json"), encoding="utf-8"))
expect("B. round 1's job has no \"earlier\" folder (there was nothing earlier)", not any(f["name"] == "earlier" for f in job1["folders"]), job1["folders"])
kept = mission.path("rounds", "round-01", "combine", "all.md")
expect("B. round 1's end product is kept in the job folder, whole", os.path.isfile(kept) and "Ayr Advertiser" in open(kept, encoding="utf-8").read(), kept)
expect("B. only end products are kept, not the steps they were built from", not os.path.exists(mission.path("rounds", "round-01", "find-a")))
findings = text_of(mission, "findings.md")
expect("B. findings.md has all three rounds", all(f"## Round {n} " in findings for n in (1, 2, 3)) and "Ayr Advertiser" in findings, findings[:300])
checks = text_of(mission, "checks.log").strip().splitlines()
expect("B. checks.log has the three rulings in order", len(checks) == 3 and "on track" in checks[0] and "NEXT: Search the Kilmarnock" in checks[0] and "finished" in checks[2], checks)
plan = text_of(mission, "plan.md")
expect("B. plan.md has every round's plan and the supervisor's words", all(f"## Round {n} " in plan for n in (1, 2, 3)) and "The supervisor (Scripted reviewer) after round 1: on track" in plan, plan[:400])
expect("B. the supervisor is asked with a fresh context: only the standing instructions and the job's record",
       len([a for a in ops.asked if a["system"] == persist.SUPERVISOR]) == 3 and "THE JOB, in the user's own words" in ops.asked[0]["user"], [a["system"][:40] for a in ops.asked])
expect("B. the supervisor is the swarm's reviewer where it has one (not the model that planned)", ops.asked[0]["roles"][0] == "judge", ops.asked[0]["roles"])
expect("B. the supervisor is shown the start of the newest round's files", "round-01/combine/all.md" in ops.asked[0]["user"] and "Ayr Advertiser" in ops.asked[0]["user"], ops.asked[0]["user"][-500:])
report = text_of(mission, "report.md")
expect("B. report.md holds the report and the job as he worded it", "Seven articles were found" in report and "> Find every newspaper article" in report, report[:300])
expect("B. the reply for the conversation ends with facts counted by code",
       bool(ops.ended_with) and "3 rounds · 9 of 9 steps passed their check" in ops.ended_with and "3 supervisor checks" in ops.ended_with and mission.dir in ops.ended_with, ops.ended_with)
expect("B. the foreman's question was not waited for: it is listed in waiting.md", "Which years matter most?" in text_of(mission, "waiting.md") and st.get("waiting") == 1, text_of(mission, "waiting.md"))
expect("B. working time was counted", st.get("worked_s", 0) > 0, st.get("worked_s"))
view = mission.view()
expect("B. the window's view has every round with its ruling",
       [r["n"] for r in view["rounds"]] == [1, 2, 3] and view["rounds"][0]["check"]["verdict"] == "on_track" and view["rounds"][2]["check"]["verdict"] == "finished" and view["report"], view["rounds"])

# ---------------------------------------------------------------- C. a time limit
print("C. a time limit: his words win over the menu, the round is given what is left, and time up ends it")
mission, ops, runner = fresh("timed", {"runs": [{"then": lambda o: None}], "checks": [ON_TRACK]}, hours=4,
                             said="Keep searching the Ayrshire papers for 2 hours and list what you find.")
expect("C. \"for 2 hours\" in his message wins over the menu's 4 hours", abs(mission.state["duration"] - 7200) < 1 and abs(mission.time_left() - 7200) < 5, mission.state.get("duration"))


def run_out(o):
    mission.state["until"] = time.time() - 1      # the time runs out while round 2 is being worked on


ops.script["runs"] = [{}, {"then": run_out}]
runner.loop()
expect("C. each round's job was given the time that was left, in minutes", len(ops.minutes) == 2 and 118 <= ops.minutes[0][1] <= 121, ops.minutes)
budget = json.load(open(os.path.join(ops.jobs, ops.ran[0], "job.json"), encoding="utf-8"))["budget"]["max_minutes"]
expect("C. that limit is in the round's job.json, where the job runner reads it", 118 <= budget <= 121, budget)
expect("C. when the time is up the job ends after the round in hand: two rounds, no third", len(ops.ran) == 2 and len(ops.briefs) == 2, (ops.ran, len(ops.briefs)))
expect("C. the supervisor is not asked once the time is up", len([a for a in ops.asked if a["system"] == persist.SUPERVISOR]) == 1, len(ops.asked))
expect("C. it ends as done, saying the time is up", mission.state["status"] == "done" and mission.state["end_reason"] == "The time you gave it is up.", (mission.state["status"], mission.state["end_reason"]))
expect("C. the report was still written, from both rounds", "2 rounds · 6 of 6 steps" in (ops.ended_with or ""), ops.ended_with)
expect("C. the supervisor was told how much time was left", "The user gave it 2 hours" in ops.asked[0]["user"], ops.asked[0]["user"][:700])

# ---------------------------------------------------------------- D. it cannot spin for ever
print("D. it cannot spin for ever")
mission, ops, runner = fresh("idle", {"runs": [{"none": True}] * 5, "checks": ['{"verdict": "stuck", "why": "Nothing passed.", "instruction": "Try smaller steps."}'] * 5})
runner.loop()
expect("D. three rounds in a row that finish nothing end the job", len(ops.ran) == 3 and mission.state["status"] == "gave_up" and "3 rounds in a row finished nothing" in mission.state["end_reason"],
       (len(ops.ran), mission.state["status"], mission.state["end_reason"]))
expect("D. with nothing finished the report says so plainly", "0 of 9 steps passed" in (ops.ended_with or ""), ops.ended_with)

mission, ops, runner = fresh("badplans", {"plans": [{"error": "The planning model could not be reached"}] * 5})
runner.loop()
expect("D. three plans in a row that cannot be used end the job", len(ops.briefs) == 3 and not ops.ran and mission.state["status"] == "gave_up" and "could not make a usable plan" in mission.state["end_reason"],
       (len(ops.briefs), mission.state["end_reason"]))
expect("D. it waited between those tries, a little longer each time", ops.waits == [5, 20], ops.waits)
expect("D. a job with no finished round still gets a report, by script", "No round was finished." in (ops.ended_with or "") and "put together by script" in ops.ended_with, ops.ended_with)

mission, ops, runner = fresh("unread", {"checks": [None, "it is all going very well"]})
runner.loop()
expect("D. no time limit: the supervisor unreadable twice in a row ends the job", len(ops.ran) == 2 and "could not be read 2 times in a row" in mission.state["end_reason"], (len(ops.ran), mission.state["end_reason"]))
expect("D. an unread check is in checks.log as not checked", text_of(mission, "checks.log").count("not checked") == 2, text_of(mission, "checks.log"))

mission, ops, runner = fresh("unread-timed", {"checks": [None, None, None, FINISHED]}, hours=5)
runner.loop()
expect("D. with a time limit an unreadable supervisor does not end it: the job goes on to the next round", len(ops.ran) == 4 and mission.state["end_reason"] == "The supervisor ruled it finished.",
       (len(ops.ran), mission.state["end_reason"]))

persist.MAX_ROUNDS_UNTIMED, kept_max = 4, persist.MAX_ROUNDS_UNTIMED
mission, ops, runner = fresh("endless", {"checks": [ON_TRACK] * 10})
runner.loop()
persist.MAX_ROUNDS_UNTIMED = kept_max
expect("D. a supervisor that never says finished: a job with no time limit stops at the most rounds it gets", len(ops.ran) == 4 and "the most a job with no time limit gets" in mission.state["end_reason"],
       (len(ops.ran), mission.state["end_reason"]))

# ---------------------------------------------------------------- E. what a plan may touch when nobody reads it first
print("E. what an unread plan may touch")
real = os.path.join(TEMP, "his-notes")
other = os.path.join(TEMP, "not-named")
os.makedirs(real)
os.makedirs(other)
mission, ops, runner = fresh("vet", said=f"Tidy up the notes in {real.replace(os.sep, '/')}/ and write a summary of each one into that folder.")
expect("E. write access to a folder he typed (with forward slashes and a trailing slash) is accepted",
       mission.vet(draft(1, folders=[{"name": "notes", "path": real, "access": "write"}])) == [])
faults = mission.vet(draft(1, folders=[{"name": "x", "path": other, "access": "write"}]))
expect("E. write access to a folder he did not type goes back to the foreman as a problem", len(faults) == 1 and "write access is not given" in faults[0], faults)
expect("E. read access to that folder is accepted", mission.vet(draft(1, folders=[{"name": "x", "path": other, "access": "read"}])) == [])
faults = mission.vet({"answer": "It is done already."})
expect("E. an answer instead of a plan goes back as a problem", len(faults) == 1 and "answer with a plan" in faults[0], faults)
ops.script["plans"] = [[draft(1, folders=[{"name": "x", "path": other, "access": "write"}]), draft(1, folders=[{"name": "x", "path": other, "access": "read"}])]]
ops.script["checks"] = [FINISHED]
runner.loop()
job = json.load(open(os.path.join(ops.jobs, ops.ran[0], "job.json"), encoding="utf-8"))
expect("E. in a real round the foreman's second try (read only) is what runs", len(ops.sent_back) == 1 and [f["access"] for f in job["folders"]] == ["read"], (ops.sent_back, job["folders"]))
mission.hear(f"you can write in {other} too")
expect("E. a folder he names later, while it runs, may then be written to", mission.vet(draft(2, folders=[{"name": "x", "path": other, "access": "write"}])) == [])
sneaky = draft(2, folders=[{"name": "earlier", "path": other, "access": "write"}])
mission.vet(sneaky)
expect("E. a folder the model names \"earlier\" itself is dropped; the real one is put in, read only",
       [(f["name"], f["access"], os.path.samefile(f["path"], mission.path("rounds"))) for f in sneaky["folders"]] == [("earlier", "read", True)], sneaky["folders"])

# ---------------------------------------------------------------- F. saying something while it works
print("F. saying something while it works, and asking for more afterwards")
mission, ops, runner = fresh("added")
ops.script["runs"] = [{"then": lambda o: mission.hear("also check the Irvine Times, and skip anything after 1900")}]
ops.script["checks"] = [ON_TRACK, FINISHED]
runner.loop()
goal = text_of(mission, "goal.md")
expect("F. what he typed mid-job is added to the goal, marked as added", "ADDED BY THE USER WHILE THE JOB WAS RUNNING" in goal and "Irvine Times" in goal and goal.startswith("Find every newspaper article"), goal)
expect("F. the job carried on: it was not started again", len(ops.ran) == 2 and mission.state["rounds"][0]["n"] == 1, ops.ran)
expect("F. the next round's foreman was given the addition", "Irvine Times" in ops.briefs[1] and "Irvine Times" not in ops.briefs[0], ops.briefs[1][:600])
expect("F. so was the supervisor", "Irvine Times" in ops.asked[0]["user"], ops.asked[0]["user"][:600])
kind = mission.hear("now do the same for the 1880s")
mission.begin(hours=0, lineup="inkling", agents=2, said="now do the same for the 1880s")
ops2 = FakeOps(ops.jobs, {"checks": [FINISHED]})
persist.Runner(mission, ops2).loop()
goal = text_of(mission, "goal.md")
expect("F. a message after the job ended is recorded as asked afterwards", kind == "afterwards" and "EVERYTHING ABOVE WAS FINISHED AND REPORTED" in goal and "ASKED AFTERWARDS" in goal, goal[-300:])
expect("F. the rounds carry on numbering, and the new round can read the old ones' files",
       [r["n"] for r in mission.state["rounds"]] == [1, 2, 3] and mission.state["first_round"] == 3 and "pc/earlier/round-02/combine/all.md" in ops2.briefs[0], ops2.briefs[0][-600:])
expect("F. it ended again with a new report", mission.state["status"] == "done" and "3 rounds" in (ops2.ended_with or ""), ops2.ended_with)

# ---------------------------------------------------------------- G. Stop, and a late answer
print("G. Stop")
hold = threading.Event()
mission, ops, runner = fresh("stop", {"runs": [{}, {"hold": hold}], "checks": [ON_TRACK]})
thread = threading.Thread(target=runner.loop)
thread.start()
for _ in range(400):
    if len(ops.ran) == 2:
        break
    time.sleep(0.02)
time.sleep(0.4)                               # round 2 is being worked on for this long when he presses Stop
text = persist.stop_job(mission, runner, ops)
thread.join(5)
expect("G. the time spent on the round that was cut short counts as time worked", mission.state.get("worked_s", 0) >= 0.35, mission.state.get("worked_s"))
expect("G. Stop ends the job for good, at once", not thread.is_alive() and not mission.active and mission.state["status"] == "stopped", (thread.is_alive(), mission.state.get("status")))
expect("G. a report of what there is was written by script, and round 1's work is in it", "Stopped by you" in text and "**Round 1**: 3 of 3 steps passed" in text and os.path.isfile(mission.path("report.md")), text)
expect("G. the stopped runner can no longer write to the job", runner.put(phase="plan") is False and mission.state["phase"] == "ended", mission.state["phase"])
on_disk = persist.Mission(mission.dir).state
expect("G. what is on disk says stopped too", on_disk["status"] == "stopped" and on_disk["active"] is False, on_disk.get("status"))

# ---------------------------------------------------------------- H. cut off, then carried on
print("H. cut off in the middle (the panel closed, the PC restarted), then carried on")
mission, ops, runner = fresh("restart", {"runs": [{}, {"cut": True}], "checks": [ON_TRACK]})
try:
    runner.loop()
    cut = False
except Cut:
    cut = True
disk = persist.Mission(mission.dir)
expect("H. after the cut the job on disk is still running, in the middle of round 2", cut and disk.active and disk.state["phase"] == "run" and len(disk.state["rounds"]) == 2,
       (cut, disk.state.get("phase"), len(disk.state.get("rounds", []))))
ops2 = FakeOps(ops.jobs, {"checks": [FINISHED]})
persist.Runner(disk, ops2).loop()
expect("H. carried on from disk: round 2's own job is run again, not planned again", ops2.ran == [ops.ran[1]] and not ops2.briefs, (ops2.ran, len(ops2.briefs)))
expect("H. and the job then ends properly", disk.state["status"] == "done" and "2 rounds · 6 of 6 steps" in (ops2.ended_with or ""), ops2.ended_with)

mission, ops, runner = fresh("pending", {"runs": [{"pending": ["find-b", "combine"], "then": lambda o: setattr(o, "up", False)}, {}],
                                         "swarm": ["NOT STARTED. EXPECTED at least 27.1 GB of free VRAM, SAW 20.0 GB free.", True], "checks": [FINISHED]})
runner.loop()
expect("H. a round cut off with steps to go (the model servers went away) is carried on, not planned again", ops.ran[0] == ops.ran[1] and len(ops.ran) == 2 and len(ops.briefs) == 1, (ops.ran, len(ops.briefs)))
expect("H. the swarm was started again by the job itself, and tried again when it did not fit", ops.starts == 2 and ops.up, ops.starts)
expect("H. it waited before each try instead of hammering", ops.waits[:2] == [5, 5], ops.waits)
state = json.load(open(os.path.join(ops.jobs, ops.ran[0], "run", "state.json"), encoding="utf-8"))
expect("H. the step that had passed before the cut was kept, and the round finished whole", all(e["status"] == "done" for e in state["nodes"].values()) and mission.state["rounds"][0]["done"] == 3,
       {k: v["status"] for k, v in state["nodes"].items()})

mission, ops, runner = fresh("rejected", {"runs": [{"code": 2}], "checks": [FINISHED]})
runner.loop()
expect("H. a plan the job runner turns down is planned again, and the turned-down round is on record", len(ops.briefs) == 2 and mission.state["rounds"][0].get("status") == "rejected" and mission.state["status"] == "done",
       (len(ops.briefs), mission.state["rounds"][0].get("status")))

# ---------------------------------------------------------------- H2. Computer use switched on while a swarm without it is up
print("H2. Computer use is on, but the swarm that is running was started without it")
mission, ops, runner = fresh("eyes", {"checks": [FINISHED]})
mission.state["vision"] = True
runner.loop()
expect("H2. the job restarts the swarm with computer use before its first round, once",
       getattr(ops, "stops", 0) == 1 and ops.starts == 1 and ops.eyes is True and len(ops.ran) == 1, (getattr(ops, "stops", 0), ops.starts, getattr(ops, "eyes", None)))
expect("H2. and the foreman planned after that, with a swarm that has it", mission.state["status"] == "done" and len(ops.briefs) == 1, mission.state.get("end_reason"))
mission, ops, runner = fresh("no-eyes", {"checks": [FINISHED]})
runner.loop()
expect("H2. a job that does not ask for computer use leaves the running swarm alone", getattr(ops, "stops", 0) == 0 and ops.starts == 0, (getattr(ops, "stops", 0), ops.starts))
mission, ops, runner = fresh("has-eyes", {"checks": [FINISHED]})
mission.state["vision"], ops.eyes = True, True
runner.loop()
expect("H2. a swarm that already has computer use is not restarted", getattr(ops, "stops", 0) == 0 and ops.starts == 0, (getattr(ops, "stops", 0), ops.starts))

# ---------------------------------------------------------------- I. the Windows start-up entry
print("I. the Windows start-up entry (under a test name; the real one is not touched)")
real_before = persist.autostart_entry()
name = "AgentSwarmPersistentJobTest"
persist.autostart(True, name)
entry = persist.autostart_entry(name) or ""
expect("I. switched on: Windows will start the panel with no window at sign-in", "pythonw" in entry.lower() and entry.rstrip('"').endswith("panel.py") and " -I " in entry, entry)
persist.autostart(False, name)
expect("I. switched off: the entry is gone", persist.autostart_entry(name) is None, persist.autostart_entry(name))
expect("I. the real entry is as it was", persist.autostart_entry() == real_before, (real_before, persist.autostart_entry()))

# ---------------------------------------------------------------- J. the foreman is really told
print("J. the real foreman code, with a scripted model: the brief, the rules and the plan check all reach it")
calls = []
answers = [json.dumps({"answer": "It is already done."}),
           json.dumps(draft(2, folders=[{"name": "x", "path": other, "access": "write"}])),
           json.dumps(draft(2))]


def fake_chat(url, messages, tools, max_tokens, on_delta=None, timeout=900, model="hive"):
    calls.append(list(messages))      # a copy: the foreman adds to its list as it goes
    return {"role": "assistant", "content": answers[len(calls) - 1]}, {"usage": {}, "finish": "stop", "reasoning": ""}, 0.1


mission, ops, runner = fresh("foreman")
keep_chat, keep_state = hive.chat, foreman.servers.read_state
hive.chat, foreman.servers.read_state = fake_chat, ops.swarm
try:
    result = foreman.plan(mission.goal(), history="", brief=mission.brief(1), rules=persist.RULES, vet=mission.vet)
finally:
    hive.chat, foreman.servers.read_state = keep_chat, keep_state
system, user = calls[0][0]["content"], calls[0][1]["content"]
expect("J. the standing instructions carry the persistent rules", "THIS IS A PERSISTENT JOB, and these rules replace" in system and "Never ask a question" in system, system[-500:])
expect("J. the model is given the brief in place of \"The user now says\"", "THIS IS ROUND 1" in user and "The user now says" not in user and "Hartwell family" in user, user[:400])
expect("J. the model is told how far the web search reaches on this PC", "Planning web steps" in user, user[-600:])
expect("J. an answer, then a plan with write access he did not give, each went back to be fixed", len(calls) == 3 and "answer with a plan" in calls[1][-1]["content"] and "write access is not given" in calls[2][-1]["content"],
       [m[-1]["content"][:200] for m in calls[1:]])
expect("J. the third try is accepted, with his words kept as the job's request", result.get("ok") and result["job"]["request"].startswith("Find every newspaper article") and result["rounds"] == 3, result.get("error"))

# ---------------------------------------------------------------- K. how-to guides for the web and the computer
print("K. agents are told how to use the web and the computer well, only on steps that have those tools")
web = hive.tool_guides(["list_files", "read_file", "write_file", "web_search", "fetch_url", "finish"])
expect("K. a web step gets the web guide and not the computer one", len(web) == 1 and web[0].startswith("USING THE WEB WELL") and "lead, not a fact" in web[0], web)
both = hive.tool_guides(["fetch_url", "use_computer"])
expect("K. a step with both gets both, and is told to read plainly where that will do", len(both) == 2 and "plain text with fetch_url would do" in both[1] and "{PLAIN}" not in both[1], both[1:])
only = hive.tool_guides(["read_file", "use_computer"])
expect("K. a computer-only step is not pointed at a tool it does not have", len(only) == 1 and "fetch_url" not in only[0] and "{PLAIN}" not in only[0], only)
expect("K. a step with neither gets no guide", hive.tool_guides(["list_files", "read_file", "write_file", "finish"]) == [])
source = open(os.path.join(HIVE, "hive.py"), encoding="utf-8").read()
expect("K. the guide is put into what every agent is handed for its step", "contract += tool_guides(node[\"tools\"])" in source)

# ---------------------------------------------------------------- L. the panel's wiring
print("L. the panel: Send with Persistent on, the conversation's turns, saying something mid-job, Stop")
import panel   # noqa: E402

base = os.path.join(TEMP, "panel")
os.makedirs(os.path.join(base, "jobs"))
panel.JOBS = os.path.join(base, "jobs")
panel.TURNS_FILE = os.path.join(base, "conversation.json")
panel.ARCHIVE = os.path.join(base, "conversations")
persist.ROOT = os.path.join(base, "persistent")
persist.RUN_NAME = name                              # anything the panel does to start-up goes to the test name
SCRIPT = {"runs": [{}, {"hold": hold}], "checks": [ON_TRACK, FINISHED]}
hold.clear()
made = []


class PanelFake(FakeOps):
    def __init__(self, mission):
        FakeOps.__init__(self, panel.JOBS, SCRIPT)
        self.mission = mission
        made.append(self)
    ended = panel.PanelOps.ended
    history = panel.PanelOps.history


panel.PanelOps = PanelFake
panel.servers.read_state = lambda: FakeOps(panel.JOBS).swarm()
r = panel.action("plan", {"text": "Find every newspaper article about the Hartwell family for 3 hours.", "persistent": True, "hours": 12, "autostart": True})
expect("L. Send with Persistent on starts a persistent job", r.get("ok") and r.get("persistent"), r)
turn = panel.TURNS[-1]
expect("L. the conversation has one turn for it, marked persistent", len(panel.TURNS) == 1 and turn["status"] == "persistent" and turn["mission"] and turn["first_round"] == 1, turn)
mission = panel.current_mission()
expect("L. his own \"for 3 hours\" beat the menu's 12", abs(mission.state["duration"] - 10800) < 1, mission.state.get("duration"))
expect("L. the start-up entry was written (the switch is on)", "panel.py" in (persist.autostart_entry(name) or ""), persist.autostart_entry(name))
for _ in range(400):
    if len(made[0].ran) == 2:
        break
    time.sleep(0.02)
view = panel.turn_view(turn)
expect("L. mid-job the turn shows its rounds, the ruling after round 1, and counts as live",
       view["mission"]["live"] and [r["n"] for r in view["mission"]["rounds"]] == [1, 2] and view["mission"]["rounds"][0]["check"]["verdict"] == "on_track" and not view.get("response"), view.get("mission"))
state = panel.full_state("")
expect("L. the line above the box has the job's numbers", state["mission"]["active"] and state["mission"]["rounds"] == 2 and state["mission"]["steps"] == 3 and state["mission"]["until"], state["mission"])
r = panel.action("plan", {"text": "also check the Irvine Times"})
added = panel.TURNS[-1]
expect("L. a message sent mid-job is an addition: answered at once, by code, with where the job stands",
       r.get("added") and added["status"] == "answered" and "Added to the job" in added["response"] and "1 round(s) finished, 3 steps passed" in added["response"], added.get("response"))
expect("L. and the job has it", "Irvine Times" in text_of(mission, "goal.md"))
expect("L. a new conversation is refused while the job runs", "persistent job is running" in (panel.action("new-conversation", {}).get("error") or ""))
expect("L. so is running another job", "persistent job is running" in (panel.action("run-job", {"job": made[0].ran[0]}).get("error") or "A"), panel.action("run-job", {"job": made[0].ran[0]}))
hold.set()
for _ in range(400):
    if not mission.active:
        break
    time.sleep(0.02)
view = panel.turn_view(turn)
expect("L. when the job ends the turn gets the report as its response", turn.get("response") and "Seven articles were found" in view["response"] and not view["mission"]["live"] and turn.get("last_round") == 2, view.get("response"))
expect("L. the start-up entry is removed when the job ends", persist.autostart_entry(name) is None, persist.autostart_entry(name))
history = panel.conversation_history()
expect("L. an ordinary follow-up afterwards is told about the job, its report and where its files are",
       "persistent job" in history and "Seven articles were found" in history and mission.path("rounds") in history, history)
expect("L. the job folder may be opened from the conversation (\"open it\")", os.path.realpath(mission.dir) in panel.allowed_roots(), panel.allowed_roots())
saved = json.load(open(panel.TURNS_FILE, encoding="utf-8"))
expect("L. the conversation on disk has the turn with its report", any(t.get("status") == "persistent" and t.get("response") for t in saved), [t.get("status") for t in saved])

hold.clear()
SCRIPT.update(runs=[{"hold": hold}], checks=[FINISHED], plans=[])
r = panel.action("plan", {"text": "now the 1880s as well", "persistent": True, "hours": 0, "autostart": False})
second = panel.TURNS[-1]
for _ in range(400):
    if len(made[-1].ran) == 1:
        break
    time.sleep(0.02)
expect("L. a message after it ended, with Persistent on, carries the same job on in a new turn", r.get("ok") and second["mission"] == turn["mission"] and second["first_round"] == 3 and len(made) == 2, second)
expect("L. with the switch off no start-up entry is written", persist.autostart_entry(name) is None)
panel.action("stop-job", {})
panel.MISSION["thread"].join(5)
view = panel.turn_view(second)
expect("L. Stop this job stops the persistent job, and the turn gets the stopped report", not mission.active and mission.state["status"] == "stopped" and "Stopped by you" in (view.get("response") or ""), view.get("response"))
first_view = panel.turn_view(turn)
expect("L. the first turn still shows only its own rounds", [r["n"] for r in first_view["mission"]["rounds"]] == [1, 2], [r["n"] for r in first_view["mission"]["rounds"]])

# carried on at start-up
hold.clear()
SCRIPT.update(runs=[{"hold": hold}], checks=[FINISHED], plans=[])
panel.action("plan", {"text": "and the 1870s", "persistent": True, "autostart": False})
for _ in range(400):
    if len(made[-1].ran) == 1:
        break
    time.sleep(0.02)
panel.MISSION["runner"].halt()                       # the panel "dies": the runner is gone, the job on disk still says running
panel.MISSION["thread"].join(5)
panel.MISSIONS.clear()
del panel.TURNS[:]
panel.load_turns()
SCRIPT.update(runs=[{}], checks=[FINISHED])
panel.resume_mission()
again = panel.current_mission()
for _ in range(400):
    if not again.active:
        break
    time.sleep(0.02)
expect("L. a panel that starts and finds a job cut off carries it on and finishes it", again.state["status"] == "done" and bool(panel.TURNS[-1].get("response")) and made[-1].ran == [again.state["rounds"][-1]["job"]],
       (again.state.get("status"), made[-1].ran))

persist.autostart(False, name)
shutil.rmtree(TEMP, ignore_errors=True)
print(f"\n{'ALL PASS' if not FAILED else str(len(FAILED)) + ' FAILED'}")
sys.exit(1 if FAILED else 0)
