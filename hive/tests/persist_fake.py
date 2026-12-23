"""A scripted stand-in for everything a persistent job touches outside itself (the swarm, the foreman's model, the
job runner, the supervisor), so the loop in persist.py can be run start to finish with no model and no graphics card.

What is real: persist.py itself, the foreman's own plan checking and job writing (foreman.build_job, foreman.save),
the job folders, and the reading of a round's records. What is scripted: what the "models" answer, and which steps
of a round "pass". Used by tests\\test_persistent.py and by the window test's panel (tests\\persist_panel.py).
"""
import copy
import json
import os
import sys
import time

HIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HIVE not in sys.path:
    sys.path.insert(0, HIVE)
import foreman  # noqa: E402
import hive     # noqa: E402
import persist  # noqa: E402


class Cut(BaseException):
    """The process "dies" in the middle of a round (a power cut): nothing gets to tidy up."""


def draft(n=1, folders=None, questions=None, name="newspaper-search"):
    """A plan as the foreman's model would give it: two finding steps and one that puts them together."""
    return {
        "understanding": f"Round {n}: look in two more places and put what is found together.",
        "questions": questions or [], "name": name, "goal": "Find every article about the Hartwell family",
        "constraints": ["Give the source of every finding"], "done_when": ["one list of findings with sources"],
        "folders": folders or [],
        "steps": [
            {"id": "find-a", "needs": [], "web": False, "output": "found.md", "format": "markdown",
             "instructions": "Read the material you are given and write down every article that names the family, each with its date and its source."},
            {"id": "find-b", "needs": [], "web": False, "output": "found.md", "format": "markdown",
             "instructions": "Read the second set of material you are given and write down every article that names the family, with date and source."},
            {"id": "combine", "needs": ["find-a", "find-b"], "output": "all.md", "format": "markdown",
             "instructions": "Read the finished work of the two earlier steps and put every finding into one list, oldest first, each with its source.",
             "review": "Does the list hold anything the two earlier steps did not find?"},
        ]}


class FakeOps(persist.Ops):
    """script = {"plans": [...], "runs": [...], "checks": [...], "report": text, "swarm": [...]}; each list is used up
    from the front, and when one is empty the default is used (a good plan, a round where every step passes, a
    supervisor that says finished).

      plans   a draft (dict), a list of drafts (the model's tries, in order), {"error": "..."} or a function(n)
      runs    {"fail": [step ids], "pending": [step ids], "none": True, "code": 2, "cut": True, "text": "...",
               "response": "...", "then": function(ops), "hold": threading.Event to wait for}
      checks  the supervisor's raw answer, or None for "could not be asked"
      swarm   what each try to start the swarm gives: True or "why not"
    """

    def __init__(self, jobs, script=None):
        super().__init__(jobs)
        foreman.JOBS = jobs                      # the real foreman.save writes the round's job folder here
        self.script = {"plans": [], "runs": [], "checks": [], "swarm": [], **(script or {})}
        self.up = True
        self.briefs, self.sent_back, self.ran, self.asked, self.waits, self.minutes, self.logs, self.starts = [], [], [], [], [], [], [], 0
        self.ended_with = None
        self.pace = 0.0                          # seconds each scripted step takes (the window test slows it down)

    def log(self, text):
        self.logs.append(text)

    def swarm(self):
        if not self.up:
            return None
        return {"lineup": "inkling", "agents": 2, "vision": getattr(self, "eyes", False),
                "roles": {"worker": {"model": "inkling", "label": "Scripted worker", "url": "http://127.0.0.1:9", "slots": 2, "ctx_per_slot": 40960},
                          "judge": {"model": "gemma12", "label": "Scripted reviewer", "url": "http://127.0.0.1:9", "slots": 2, "ctx_per_slot": 32768}}}

    def stop_swarm(self):
        self.stops = getattr(self, "stops", 0) + 1
        self.up = False

    def start_swarm(self, lineup, agents, vision):
        self.starts += 1
        self.eyes = bool(vision)
        outcome = self.script["swarm"].pop(0) if self.script["swarm"] else True
        self.up = outcome is True
        return self.up, "" if self.up else str(outcome)

    def plan(self, goal, brief, vet, on_delta=None):
        time.sleep(self.pace)
        self.briefs.append(brief)
        n = len(self.briefs)
        item = self.script["plans"].pop(0) if self.script["plans"] else draft(n)
        if callable(item):
            item = item(n)
        if isinstance(item, dict) and "error" in item:
            return {"ok": False, "error": item["error"]}
        error = ""
        for tries, one in enumerate(item if isinstance(item, list) else [item], 1):
            one = copy.deepcopy(one)
            faults = vet(one)
            if faults:
                self.sent_back.append(faults)
                error = "\n".join(faults)
                continue
            try:
                job, specs = foreman.build_job(one, goal)
            except ValueError as exc:
                error = str(exc)
                self.sent_back.append([error])
                continue
            return {"ok": True, "plan": one, "job": job, "specs": specs, "text": foreman.describe(one, job), "rounds": tries,
                    "planner": "Scripted foreman"}
        return {"ok": False, "error": f"The foreman could not produce a usable plan. Last problems:\n{error}"}

    def set_minutes(self, name, minutes):
        self.minutes.append((name, minutes))
        super().set_minutes(name, minutes)

    def run_job(self, name, stop, kill_at=None):
        self.ran.append(name)
        spec = self.script["runs"].pop(0) if self.script["runs"] else {}
        if spec.get("hold") is not None:
            while not spec["hold"].is_set() and not stop.is_set():
                time.sleep(0.02)
        if stop.is_set():
            return None
        if spec.get("cut"):
            raise Cut()
        jobdir = os.path.join(self.jobs, name)
        job = hive.load_job(jobdir)
        run_dir = os.path.join(jobdir, "run")
        os.makedirs(run_dir, exist_ok=True)
        path = os.path.join(run_dir, "state.json")
        try:
            with open(path, encoding="utf-8") as handle:
                state = json.load(handle)
        except (OSError, ValueError):
            state = {"job": name, "created": hive.now(), "nodes": {}, "runs": []}
        state["runs"].append({"started": hive.now(), "lineup": "inkling", "agents": 2})
        if spec.get("code") == 2:
            return 2                              # turned down before any work: no record of any step
        for node in job["nodes"]:
            if state["nodes"].get(node["id"], {}).get("status") == "done":
                continue                          # a round that is carried on keeps what it had finished
            time.sleep(self.pace)
            if stop.is_set():
                return None
            status = "escalated" if spec.get("none") or node["id"] in spec.get("fail", []) else \
                     "pending" if node["id"] in spec.get("pending", []) else "done"
            if status == "done" and any(state["nodes"].get(need, {}).get("status") != "done" for need in node["needs"]):
                status = "blocked"
            state["nodes"][node["id"]] = {
                "status": status, "rung": 0, "dead_ends": [], "tokens": 1200 if status != "pending" else 0, "seconds": 9.0,
                "why": {"done": "passed on attempt 1 (worker)", "escalated": "stall: the same failure came back twice",
                        "blocked": "a step it depends on was escalated", "pending": "stopped"}[status],
                "attempts": [] if status in ("pending", "blocked") else
                [{"n": 1, "role": "worker", "model": "inkling", "passed": status == "done", "turns": 3, "checks": 1, "tokens": 1200,
                  "seconds": 9.0, "feedback": "", "signature": "", "when": hive.now(), "agent": "w1"}]}
            if status == "done":
                for output in node["outputs"]:
                    target = os.path.join(run_dir, "done", node["id"], output)
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with open(target, "w", encoding="utf-8") as handle:
                        handle.write(spec.get("text") or f"# {node['id']}\n\nWhat {node['id']} found in {name}: the Ayr Advertiser, "
                                                          f"1893-04-12, page 3.\n")
            hive.write_json(path, state)
        hive.write_json(path, state)
        with open(os.path.join(run_dir, "RESPONSE.md"), "w", encoding="utf-8") as handle:
            handle.write((spec.get("response") or f"The round found two articles and put them in one list ({name}).") +
                         "\n\n---\nfacts line\n")
        if spec.get("then"):
            spec["then"](self)
        return spec.get("code", 0)

    def kill_job(self):
        pass

    def ask(self, roles, system, user, max_tokens, on_delta=None):
        time.sleep(self.pace)
        self.asked.append({"roles": roles, "system": system, "user": user})
        if not self.up:
            return None, "no swarm is up"
        if system == persist.SUPERVISOR:
            answer = self.script["checks"].pop(0) if self.script["checks"] else \
                '{"verdict": "finished", "why": "Everything asked for is in one list.", "instruction": ""}'
            return (answer, "Scripted reviewer") if answer is not None else (None, "the model server did not answer")
        text = self.script.get("report") or "Seven articles were found, 1889 to 1897.\n\n## What was done\n\n- Each round searched two more places."
        if on_delta:
            for at in range(0, len(text), 40):
                time.sleep(self.pace / 20)
                on_delta("writing", text[at:at + 40])
        return text, "Scripted foreman"

    def room(self, roles):
        return 12000

    def wait(self, seconds, stop):
        self.waits.append(seconds)
        time.sleep(min(self.pace, 0.5))

    def ended(self, mission, text):
        self.ended_with = text
