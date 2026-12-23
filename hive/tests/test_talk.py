"""Talking to the swarm while it is busy (ordinary mode, Persistent off). No model, no graphics card.

    python -I tests\\test_talk.py        (from the hive folder; the real panel, conversation and jobs are not touched)

1. Something he says while the foreman is still planning is part of the same request: the foreman plans again with
   both. It is not refused and it is not lost.
2. While a job runs, the foreman is told how far the job is, so "how is it going?" can be answered from the record.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import panel   # noqa: E402

FAILED = []
TEMP = tempfile.mkdtemp(prefix="hive-talk-")


def expect(label, ok, saw=None):
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f"\n       EXPECTED: true\n       SAW: {str(saw)[:500]}"))
    if not ok:
        FAILED.append(label)


def wait_for(test, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.02)
    return False


panel.JOBS = os.path.join(TEMP, "jobs")
panel.TURNS_FILE = os.path.join(TEMP, "conversation.json")
os.makedirs(panel.JOBS)
panel.servers.read_state = lambda: {"lineup": "inkling", "agents": 2, "vision": False, "roles": {}}
asked, gate = [], threading.Event()


def fake_plan(request, answers="", on_delta=None, **kwargs):
    asked.append(request)
    gate.wait(10)
    gate.clear()
    return {"ok": True, "answer": f"Answer number {len(asked)}.", "planner": "the scripted foreman"}


panel.foreman.plan = fake_plan

print("1. saying more while the foreman is still planning")
r = panel.action("plan", {"text": "List the Ayrshire papers that were printed in 1890."})
expect("1. the first message starts the foreman planning", r.get("ok") and panel.TURNS[-1]["status"] == "thinking" and wait_for(lambda: len(asked) == 1), r)
r = panel.action("plan", {"text": "only the weekly ones"})
expect("1. a second message while it plans is taken, not refused", r.get("ok") and r.get("added"), r)
expect("1. it joins the same turn: still one turn in the conversation", len(panel.TURNS) == 1 and panel.TURNS[0].get("more") == ["only the weekly ones"], panel.TURNS)
expect("1. the window is given it, to show under his first message", panel.turn_view(panel.TURNS[0]).get("more") == ["only the weekly ones"], panel.turn_view(panel.TURNS[0]))
gate.set()                                    # the first plan comes back: it was made without the addition
expect("1. the foreman is asked again, this time with both", wait_for(lambda: len(asked) == 2) and "printed in 1890" in asked[1] and "only the weekly ones" in asked[1]
       and "ADDED BY THE USER" in asked[1], asked)
expect("1. the plan made without the addition is not shown as the answer", panel.TURNS[0]["status"] == "thinking", panel.TURNS[0])
gate.set()
expect("1. the second answer is the one he gets", wait_for(lambda: panel.TURNS[0]["status"] == "answered") and "Answer number 2." in panel.TURNS[0]["response"], panel.TURNS[0])
expect("1. the foreman was asked twice, no more", len(asked) == 2, asked)
history = panel.conversation_history()
expect("1. later messages are told what he added", "only the weekly ones" in history, history)
saved = json.load(open(panel.TURNS_FILE, encoding="utf-8"))
expect("1. the addition is in the saved conversation", saved[0].get("more") == ["only the weekly ones"], saved)
r = panel.action("plan", {"text": "and now the dailies"})
expect("1. once the answer is there, a new message is a new turn as before", r.get("ok") and not r.get("added") and len(panel.TURNS) == 2 and wait_for(lambda: len(asked) == 3), r)
gate.set()
wait_for(lambda: panel.TURNS[1]["status"] == "answered")

print("2. asking about a job while it runs")
run = os.path.join(panel.JOBS, "papers-1222-0200", "run")
os.makedirs(run)
json.dump({"nodes": {"a": {"status": "done", "tokens": 100}, "b": {"status": "running", "tokens": 50}, "c": {"status": "pending", "tokens": 0}}},
          open(os.path.join(run, "state.json"), "w", encoding="utf-8"))
json.dump({"time": time.time(), "started": time.time() - 90, "note": ""}, open(os.path.join(run, "live.json"), "w", encoding="utf-8"))
panel.TURNS.append({"id": 3, "said": "find the papers", "request": "find the papers", "status": "ran", "job": "papers-1222-0200", "ran": time.time() - 90, "started": time.time() - 120})
history = panel.conversation_history()
expect("2. the foreman is told the job is running and how far it is", "It is running now: 1 of 3 steps have passed their check, 1 being worked on" in history, history[-500:])
json.dump({"time": time.time() - 60, "started": time.time() - 150, "note": ""}, open(os.path.join(run, "live.json"), "w", encoding="utf-8"))
history = panel.conversation_history()
expect("2. a job that is not running any more is not called running", "It is running now" not in history and "It has not finished" in history, history[-500:])

shutil.rmtree(TEMP, ignore_errors=True)
print(f"\n{'ALL PASS' if not FAILED else str(len(FAILED)) + ' FAILED'}")
sys.exit(1 if FAILED else 0)
