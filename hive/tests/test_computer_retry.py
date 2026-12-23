"""The computer bridge puts two of NOCA's hiccups right itself, so an agent does not burn its turns on them.

    python -I tests\\test_computer_retry.py      (from the hive folder; NOCA is not started: its answers are scripted)

Both were seen on 2026-12-22 in a real job:
1. NOCA's planner (a small model) rejects its own plan before doing anything: "invalid_plan", 0 actions, about 20 s.
   The same task, sent again unchanged, passed (1 of 1 at the time of writing). The bridge sends it again, twice at most.
2. A job stopped in the middle of a computer task leaves that task "active" in NOCA's sandbox, and every later task
   is refused with "already has active task hive-...". The bridge stops that leftover task of its own and goes on.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import noca_bridge   # noqa: E402

FAILED = []


def never(*args, **kwargs):
    raise RuntimeError("this test must not reach the real NOCA")


# Found the hard way on 2026-12-22: run against a bridge without task_once, this test started real computer tasks.
noca_bridge.run = never
if not hasattr(noca_bridge, "task_once"):
    print("FAIL the bridge has no task_once to script: nothing was run")
    sys.exit(1)


def expect(label, ok, saw=None):
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f"\n       EXPECTED: true\n       SAW: {str(saw)[:500]}"))
    if not ok:
        FAILED.append(label)


INVALID = (True, "Computer task failed after 21 s, 3 model calls, 0 actions run, 0 refused.\nResult:\ninvalid_plan", "runs\\a")
GOOD = (True, "Computer task completed after 90 s, 10 model calls, 3 actions run, 0 refused.\nResult:\nThe heading is Example Domain.", "runs\\b")
BUSY = (False, "Computer task did not finish after 13 s, 0 model calls, 0 actions run, 0 refused.\nNo answer was recorded. Last output:\n"
               "Error: sandbox local-cua already has active task hive-1222-014752 in state awaiting_feedback; stop, destroy, or resume "
               "that task before starting hive-1222-015100", "runs\\c")
OTHER = (True, "Computer task failed after 200 s, 30 model calls, 12 actions run, 0 refused.\nResult:\nThe page asked for a sign-in.", "runs\\d")


def play(script, where="sandbox"):
    """Run noca_bridge.task with NOCA's answers scripted. Returns (result, tasks sent, noca commands run)."""
    sent, commands = [], []
    script = list(script)
    noca_bridge.task_once = lambda text, where=None, tools=("browser",), minutes=10: (sent.append(text), script.pop(0))[1]
    noca_bridge.noca = lambda *args, timeout=120: (commands.append(args), (0, "Stopped"))[1]
    noca_bridge.read_state = lambda: {"where": where, "label": "scripted"}
    noca_bridge.RETRY_PAUSE = 0
    return noca_bridge.task("Open https://example.com and report its heading."), sent, commands


print("1. NOCA's planner rejects its own plan before doing anything")
result, sent, commands = play([INVALID, GOOD])
expect("1. the same task is sent again, unchanged, and the agent gets the good answer", result[0] and "Example Domain" in result[1] and len(sent) == 2 and sent[0] == sent[1], (result, sent))
expect("1. the agent is not shown the failed try as a failure", "invalid_plan" not in result[1], result[1])
result, sent, commands = play([INVALID, INVALID, GOOD])
expect("1. a second rejection is sent a third time", "Example Domain" in result[1] and len(sent) == 3, (result, len(sent)))
result, sent, commands = play([INVALID, INVALID, INVALID, GOOD])
expect("1. three rejections are the limit: the agent is told, and told what to change", len(sent) == 3 and "invalid_plan" in result[1] and "3 times" in result[1] and "shorter and plainer" in result[1], (result, len(sent)))
expect("1. and that counts as a failed task", result[0] is False, result[0])
result, sent, commands = play([OTHER, GOOD])
expect("1. a task that failed after really doing things is not sent again", len(sent) == 1 and "sign-in" in result[1], (result, len(sent)))
result, sent, commands = play([GOOD])
expect("1. a task that works is sent once", len(sent) == 1 and not commands, (len(sent), commands))

print("2. a task left behind by a stopped job")
result, sent, commands = play([BUSY, GOOD])
expect("2. the leftover task is stopped, in the same sandbox, by its own id", commands == [("task", "stop", "local-cua", "--task-id", "hive-1222-014752")], commands)
expect("2. and the agent's task is then run", result[0] and "Example Domain" in result[1] and len(sent) == 2, (result, len(sent)))
result, sent, commands = play([(False, BUSY[1].replace("hive-1222-014752", "qwen4-web-2"), "runs\\c"), GOOD])
expect("2. a task that is not the swarm's own (no hive- name) is never stopped", not commands and len(sent) == 1 and result[0] is False, (commands, result))
result, sent, commands = play([(False, BUSY[1].replace("local-cua", "real-pc"), "runs\\c"), GOOD], where="real-pc")
expect("2. on the real PC the stop goes to the real-PC sandbox", commands == [("task", "stop", "real-pc", "--task-id", "hive-1222-014752")], commands)

print(f"\n{'ALL PASS' if not FAILED else str(len(FAILED)) + ' FAILED'}")
sys.exit(1 if FAILED else 0)
