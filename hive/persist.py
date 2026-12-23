"""Persistent mode: a job the swarm works on by itself, round after round, for hours or days.

Asked for on 2026-12-22 ("add a persistent mode to the ai swarm app like u did for the ai models app"). In the AI
Models app one model works alone and a supervisor looks in on it. A swarm already splits a job into checked steps, but
its job ends when the steps the foreman planned at the start are done. A long job cannot be planned whole at the start:
what to do next depends on what was found. So here a persistent job is done in ROUNDS:

    the foreman plans a round  ->  the agents carry it out (every step checked, as always)  ->  what the round
    produced is kept in the job folder  ->  a supervisor with a fresh head rules: on track, off track, stuck or
    finished, and says what the next round must do  ->  the foreman plans the next round from that

until the supervisor rules it finished, or the time the user gave it is up. Nothing waits for a click: the plan is run
without "Run this plan", a question the foreman would have asked is listed instead of waited for, and what the user types
while it works is added to the job. The state is on disk after every step of this loop, so a job that was cut off
(the panel closed, the PC restarted) carries on from where it was.

The job folder, persistent\\<id>\\ :

    goal.md        what the user asked for, in his words, and anything he added later
    plan.md        every round: what was planned, how it went, what the supervisor said next
    findings.md    what every round produced (the start of each finished file; the files are whole in rounds\\)
    rounds\\        round-01\\<step>\\<file> ...: every round's finished files. Later rounds read them as pc/earlier/
    checks.log     every supervisor check: the time, the verdict, what it told the foreman
    waiting.md     things that needed the user while he was away, and were decided without him or left out
    report.md      the final report
    state.json     where the job stands

Each round is an ordinary job under jobs\\, so the agents view, Files and Report work on it as on any job.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)  # -I mode drops the script folder

JOBS = os.path.join(HERE, "jobs")
ROOT = os.path.join(HERE, "persistent")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "AgentSwarmPersistentJob"
NO_WINDOW = 0x08000000

RETRY_WAITS = (5, 20, 60, 120, 300)   # seconds before trying again (the swarm did not start, a round was cut off); then every 5 minutes
NO_PROGRESS_ROUNDS = 3                # this many rounds in a row with no step passed end the job
BAD_PLANS = 3                         # this many plans in a row that cannot be used end the job
UNREAD_CHECKS = 2                     # a job with no time limit ends when the supervisor cannot be read this often in a row
MAX_ROUNDS_UNTIMED = 100              # a job with no time limit never runs more rounds than this
STUCK_RERUNS = 12                     # a round that is cut off this often without one more step passing is taken as it is
LATE_KILL_S = 180                     # a round still running this long after the job's time ran out is stopped
VERDICTS = {"on_track": "on track", "off_track": "off track", "stuck": "stuck", "finished": "finished", "unchecked": "not checked"}

UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
SMALL_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
                 "ten": 10, "twelve": 12, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
# "work on this for 50 hours", "keep going for two days": the wording the AI Models app understands, and the plain
# job verbs too ("find every article about X for 3 hours"). In a message that starts a long job, "for N hours" after
# such a verb is nearly always the time he is giving it; the line above the box shows what was understood.
DURATION = re.compile(r"(?i)\b(?:work|working|keep|run|running|going|go|continue|carry\s+on|stay|monitor|watch|grind|loop|search|searching|"
                      r"research|researching|dig|digging|spend|find|finding|look|looking|hunt|hunting|scan|scanning|check|checking|read|"
                      r"reading|collect|collecting|gather|gathering|browse|browsing|investigate|investigating|review|reviewing|study|"
                      r"studying|explore|exploring|crawl|crawling|build|building|write|writing|make|making|generate|generating|test|"
                      r"testing|do|doing|try|trying)\b[^.?!\n]{0,160}?\bfor\s+"
                      r"(?:the\s+next\s+|about\s+|around\s+|at\s+least\s+|up\s+to\s+)?(\d+(?:\.\d+)?|" + "|".join(SMALL_NUMBERS) + r")\s*"
                      r"(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)\b")

RULES = """

THIS IS A PERSISTENT JOB, and these rules replace any rule above that says otherwise:
- The user is away. Always answer with a plan. Never answer with {"answer": ...}.
- Never ask a question: "questions" must be []. Decide yourself and say what you decided in "understanding".
- You plan ONE ROUND at a time. After the team has carried a round out, a supervisor looks at the result and you are asked for the next round. So plan the next piece of the job, sized so the team finishes it in one go, not the whole job at once.
- Do not repeat work an earlier round finished. Build on its files: they are in the folder named "earlier", which is added to your plan for you (do not list it under "folders"). Tell a step exactly which of those files to read.
- When the job can be finished in this round, end the round with ONE step that needs the others and puts everything, from this round and the earlier ones, together into one finished result.
- Keep the whole team busy. The brief says how many agents work at the same time. Where a round's work can be split, split it into at least that many steps that do not depend on each other (one source, one file or one item for each step), so no agent waits while another works. A round with one step leaves the rest of the team idle: plan one only when the work cannot be split. Only one agent at a time can use the computer (use_computer), so give the other agents steps that do not need it.
- Anything under "ADDED BY THE USER WHILE THE JOB WAS RUNNING" is what the user typed while the team worked, and it is part of the job. When a line there is addressed to someone, act on that: a line to the foreman or the planner is an instruction to you; a line to the workers or the agents is for them, so write it into the steps you give them, in the user's words; a line to the supervisor, the judge or the reviewer is for the supervisor, who reads it too, so do not act on it yourself. A line addressed to nobody is for the whole team."""

SUPERVISOR = (
    "You are the supervisor of a long job that a team of AI workers is carrying out on the user's PC while they are away. The job is done in "
    "rounds: a foreman plans a round, the workers carry it out, and then you look at the result. You cannot act. You rule on whether the "
    "job is finished and, if it is not, what the next round must do. Judge four things. Is the team still doing THE JOB as the user worded it, "
    "all of it, and not a narrower, easier or different one? Is it getting somewhere, or repeating itself (the same searches, the same "
    "files, the same failure)? Are the results real: does the write-up hold actual findings, or does it only say that work was done? Is the "
    "job complete?\n"
    "Verdicts: on_track (keep going), off_track (it has drifted from the job), stuck (it is repeating itself or blocked), finished "
    "(everything the user asked for is done, or shown to be impossible, and one finished result puts it together).\n"
    "Be strict about finished: a team likes to stop early. But do not invent work the user did not ask for. Be concrete: your instruction is "
    "handed to the foreman as the order for the next round, so name what to do, on what, and what to produce. Never tell the team to ask "
    "the user, who is away.\n"
    "Anything under ADDED BY THE USER WHILE THE JOB WAS RUNNING is what the user typed while the team worked, and it is part of the job. When "
    "a line there is addressed to you (to the supervisor, the judge or the reviewer), it is an instruction to you about how to rule: "
    "follow it from this round on, and say in your why that you did. A line addressed to the foreman or the workers is for them: check "
    "that the next round takes it up, and put it in your instruction if it has not. A line addressed to nobody is for the whole team.\n"
    'Reply with one JSON object and nothing else: {"verdict": "on_track" | "off_track" | "stuck" | "finished", "why": "one or two '
    'sentences", "instruction": "what the next round must do, in one to three sentences"}')

REPORT = """You are the foreman of a team of AI workers on the user's PC. The team has just finished a long job for them, done in several rounds while they were away. Write the reply they read first, the way a good colleague reports back after a long piece of work.

Shape of the reply (markdown):
1. Start with the answer to what the user asked, in one or two plain sentences. No "Here is", no greeting.
2. Then the result itself. If the finished product is short (under about 300 words), include it in full. If it is long, give the main findings as a short list or a table and name the file that holds the full version.
3. A short "What was done" list: one line for each round, or for each group of rounds that did the same kind of work.
4. If anything the user asked for was not finished, a "Not finished" list saying what and why, plainly. If everything was done, leave this out.

Rules: use only the material below; never add a fact that is not in it. Plain words, short sentences. Use a heading for each part after the first. Under 400 words, unless you are including the full product."""


def asked_seconds(said):
    """How long the user asked for the work to go on, in seconds ("keep searching for 12 hours"), or 0."""
    found = DURATION.search(said or "")
    if not found:
        return 0
    try:
        amount = SMALL_NUMBERS.get(found.group(1).lower()) or float(found.group(1))
    except ValueError:
        return 0
    return int(min(amount * UNITS[found.group(2)[0].lower()], 60 * 86400))


def spell_time(seconds):
    seconds = max(0.0, float(seconds or 0))
    for size, word in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            n = seconds / size
            n = round(n) if abs(n - round(n)) < 0.05 or n >= 10 else round(n, 1)
            return f"{n:g} {word}{'' if n == 1 else 's'}"
    n = round(seconds)
    return f"{n} second{'' if n == 1 else 's'}"


def read_verdict(text):
    """The supervisor's answer -> {"verdict", "why", "instruction"}, or None when it cannot be read."""
    text = str(text or "")
    start = text.find("{")
    while start >= 0:
        depth, in_string, escape = 0, False, False
        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                if escape:
                    escape = False
                elif char == "\\":
                    escape = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    try:
                        data = json.loads(text[start:index + 1])
                    except ValueError:
                        data = None
                    verdict = re.sub(r"[\s-]+", "_", str(data.get("verdict", "")).strip().lower()) if isinstance(data, dict) else ""
                    if verdict in VERDICTS and verdict != "unchecked":
                        return {"verdict": verdict, "why": " ".join(str(data.get("why") or "").split())[:600],
                                "instruction": " ".join(str(data.get("instruction") or "").split())[:900]}
                    break
        start = text.find("{", start + 1)
    return None


def swap_in(temp, path):
    """Put a freshly written file in place of the old one. On Windows that fails for the instant something else has the
    old file open, so try a few times: over days, one such instant must not end a job."""
    for attempt in range(20):
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05 * (attempt + 1))


def autostart(on, name=None):
    """While a persistent job is running, Windows starts the panel again when the user signs in (after an update restarted
    the PC, say), and the panel carries the job on. The entry is removed as soon as the job ends or is stopped.
    True when the registry now says what was asked."""
    name = name or RUN_NAME
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if on:
                pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ,
                                  f'"{pythonw if os.path.isfile(pythonw) else sys.executable}" -I "{os.path.join(HERE, "panel.py")}"')
            else:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def autostart_entry(name=None):
    """What the start-up entry says now, or None when there is none."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            return winreg.QueryValueEx(key, name or RUN_NAME)[0]
    except Exception:
        return None


def same_path(text):
    return str(text or "").replace("/", "\\").rstrip("\\").lower()


class Mission:
    """One persistent job: its folder and where it stands."""

    def __init__(self, folder):
        self.dir = os.path.abspath(folder)
        self.id = os.path.basename(self.dir)
        self.lock = threading.RLock()
        self.stage = ""          # what it is doing this minute, for the window (not kept on disk)
        self.draft = ""          # the report as it is being written
        self.state = {}
        try:
            with open(self.path("state.json"), encoding="utf-8") as handle:
                self.state = json.load(handle)
        except (OSError, ValueError):
            pass

    @classmethod
    def new(cls, root=None):
        root = root or ROOT
        os.makedirs(root, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        name, n = stamp, 1
        while os.path.exists(os.path.join(root, name)):
            n += 1
            name = f"{stamp}-{n}"
        return cls(os.path.join(root, name))

    # ---- files

    def path(self, *names):
        return os.path.join(self.dir, *names)

    def exists(self):
        return bool(self.state.get("started"))

    @property
    def active(self):
        return bool(self.state.get("active"))

    def save(self):
        with self.lock:
            os.makedirs(self.dir, exist_ok=True)
            temp = self.path("state.json.tmp")
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump(self.state, handle, indent=1)
                handle.flush()
                os.fsync(handle.fileno())
            swap_in(temp, self.path("state.json"))

    def _text(self, name):
        try:
            with open(self.path(name), encoding="utf-8") as handle:
                return handle.read()
        except OSError:
            return ""

    def _add(self, name, text):
        os.makedirs(self.dir, exist_ok=True)
        with open(self.path(name), "a", encoding="utf-8") as handle:
            handle.write(text)

    # ---- what the user asked for

    def hear(self, text):
        """Record something the user said. The first thing this job hears is the goal. What he says while it works is added
        to it. What he says after it ended is the next thing he wants, with everything it found still to hand.
        Returns "goal", "added" or "afterwards"."""
        text = str(text or "").strip()
        with self.lock:
            st = self.state
            if not self._text("goal.md").strip():
                self._add("goal.md", text + "\n")
                kind = "goal"
            elif not st.get("active") and st.get("status"):
                ended = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.get("ended") or time.time()))
                self._add("goal.md", f"\n\nEVERYTHING ABOVE WAS FINISHED AND REPORTED ({ended}). Do not do it again; what it produced is in "
                                     f"the earlier rounds' files. ASKED AFTERWARDS ({time.strftime('%Y-%m-%d %H:%M')}):\n{text}\n")
                kind = "afterwards"
            else:
                self._add("goal.md", f"\n\nADDED BY THE USER WHILE THE JOB WAS RUNNING ({time.strftime('%Y-%m-%d %H:%M')}):\n{text}\n")
                kind = "added"
            st.setdefault("said", []).append(text[:4000])
            st.setdefault("started", time.time())
            self.save()
        return kind

    def begin(self, hours=0, lineup="", agents=0, vision=False, autostart_on=True, said=""):
        """Set the job going (a new one, or one that had ended and was asked for more). `hours` is the menu's choice;
        a time in his own words ("for 12 hours") wins over it."""
        seconds = asked_seconds(said) or max(0.0, float(hours or 0)) * 3600
        with self.lock:
            st = self.state
            st.update(active=True, phase="plan", status=None, end_reason=None, ended=None, instruction="",
                      no_progress=0, bad_plans=0, unread=0, duration=seconds or None,
                      until=time.time() + seconds if seconds else None, autostart=bool(autostart_on),
                      first_round=len(st.get("rounds", [])) + 1)
            if lineup:
                st.update(lineup=lineup, agents=int(agents or 1), vision=bool(vision))
            st.setdefault("rounds", [])
            self.save()

    def goal(self, limit=8000):
        text = self._text("goal.md").strip()
        return text if len(text) <= limit else text[:limit // 2] + "\n[...]\n" + text[-limit // 2:]

    def time_left(self):
        until = self.state.get("until")
        return None if not until else max(0.0, until - time.time())

    def out_of_time(self):
        left = self.time_left()
        return left is not None and left <= 0

    def typed(self, path):
        """Did the user type this folder's path himself, in the job or anything he added?"""
        want = same_path(path)
        said = same_path(self._text("goal.md") + "\n" + "\n".join(self.state.get("said", [])))
        return bool(want) and want in said

    # ---- what the rounds leave behind

    def waiting(self, line, why):
        self._add("waiting.md", f"- {time.strftime('%Y-%m-%d %H:%M')}  {' '.join(str(line).split())[:600]}  ({why})\n")
        with self.lock:
            self.state["waiting"] = self.state.get("waiting", 0) + 1
            self.save()

    def record_check(self, verdict, why, instruction, after_round):
        with self.lock:
            n = self.state.get("checks", 0) + 1
            self._add("checks.log", f"{time.strftime('%Y-%m-%d %H:%M:%S')}  check {n} (after round {after_round}): {VERDICTS.get(verdict, verdict)}. "
                                    f"{' '.join(str(why).split())}" + (f"  NEXT: {' '.join(str(instruction).split())}" if instruction else "") + "\n")
            self.state.update(checks=n, last_check={"n": n, "t": time.time(), "verdict": verdict, "why": str(why)[:600],
                                                    "instruction": str(instruction)[:900], "round": after_round})
            self.save()
        return n

    def earlier_files(self, limit=40):
        """The finished files of earlier rounds, as a later round's workers name them: ["pc/earlier/round-01/step/file", ...],
        newest round first, and how many there are in all."""
        found, top = [], self.path("rounds")
        for dirpath, _dirs, names in os.walk(top):
            for name in names:
                full = os.path.join(dirpath, name)
                found.append((os.path.relpath(full, top).replace("\\", "/"), os.path.getsize(full)))
        found.sort(key=lambda item: (item[0].split("/")[0], item[0]), reverse=True)
        return [f"pc/earlier/{rel}  ({size:,} bytes)" for rel, size in found[:limit]], len(found)

    def ledger(self, room=12000):
        """What every finished round did, oldest first, for the foreman and the supervisor. The newest rounds are given
        with their whole write-up; when the room runs out, older ones are cut to their first lines."""
        rounds = [r for r in self.state.get("rounds", []) if r.get("ended")]
        blocks, left = [], room
        for r in reversed(rounds):
            head = f"Round {r['n']}" + (f" ({r['minutes']:.0f} min)" if r.get("minutes") else "") + \
                   f": the plan was: {' '.join(str(r.get('understanding') or '').split())[:500]}\n" + \
                   (f"  Result: {r.get('done', 0)} of {r.get('total', 0)} steps passed their check." if r.get("status") != "rejected"
                    else "  Result: the plan could not be run.")
            if r.get("unfinished"):
                head += "\n  Not finished: " + "; ".join(f"{t} ({w})" for t, w in r["unfinished"][:6])
            summary = str(r.get("summary") or "").strip()
            if summary:
                take = summary if left - len(head) - len(summary) > 0 else summary[:300] + " [...]"
                head += "\n  What it produced, in the team's own write-up:\n" + "\n".join("    " + line for line in take.splitlines())
            check = r.get("check")
            if check:
                head += f"\n  The supervisor then ruled: {VERDICTS.get(check['verdict'], check['verdict'])}. {check.get('why', '')}"
            left -= len(head)
            blocks.append(head)
        return "\n\n".join(reversed(blocks))

    def time_line(self, for_supervisor=False):
        worked, left, duration = self.state.get("worked_s", 0), self.time_left(), self.state.get("duration")
        rounds = sum(1 for r in self.state.get("rounds", []) if r.get("ended"))
        text = f"TIME: the team has worked on it for {spell_time(worked)}, {rounds} round{'' if rounds == 1 else 's'} so far. "
        if left is None:
            return text + "There is no time limit: the job ends when everything the user asked for is done."
        text += f"The user gave it {spell_time(duration)}, and {spell_time(left)} of that is left."
        if for_supervisor:
            text += (" If the job as worded is complete but time is left, say finished only when nothing worthwhile remains; otherwise say "
                     "on_track and name what would make the result better (checking findings against a second source, widening the "
                     "search, filling gaps).")
        return text

    def brief(self, n):
        """What the foreman is given to plan round `n` (in place of "The user now says")."""
        st = self.state
        parts = ["THIS IS A PERSISTENT JOB: a long job the user left the team to finish by itself. It is done in rounds: you plan one round, "
                 "the team carries it out, a supervisor looks at the result, and you are asked for the next round.",
                 "THE JOB, in the user's own words:\n<<<\n" + self.goal(6000) + "\n>>>", self.time_line(),
                 f"THE TEAM: {st.get('agents') or 1} agent{'' if (st.get('agents') or 1) == 1 else 's'} work at the same time.", f"THIS IS ROUND {n}."]
        ledger = self.ledger(st.get("ledger_room", 12000))
        if ledger:
            parts.append("WHAT THE EARLIER ROUNDS DID, oldest first:\n" + ledger)
        if st.get("instruction"):
            parts.append("THE SUPERVISOR'S ORDER FOR THIS ROUND:\n" + st["instruction"])
        files, count = self.earlier_files()
        if files:
            parts.append("FILES THE EARLIER ROUNDS FINISHED. Workers can read them in the folder named \"earlier\" (it is added to your "
                         "plan for you). Name the exact file in a step's instructions:\n" + "\n".join(f"- {line}" for line in files) +
                         (f"\n- and {count - len(files)} more; a worker can list them with list_files on pc/earlier/" if count > len(files) else ""))
        parts.append(f"Plan ONLY round {n}: the next piece of the job. Answer with the JSON plan.")
        return "\n\n".join(parts)

    def check_text(self, room=12000):
        """What the supervisor is shown after a round."""
        rounds = [r for r in self.state.get("rounds", []) if r.get("ended")]
        parts = ["THE JOB, in the user's own words:\n<<<\n" + self.goal(5000) + "\n>>>", self.time_line(for_supervisor=True),
                 "WHAT EACH ROUND DID, oldest first:\n" + (self.ledger(room) or "(nothing has been finished yet)")]
        newest = rounds[-1] if rounds else None
        if newest and newest.get("files"):
            shown, left = [], max(2000, room // 2)
            for rel in newest["files"][:8]:
                try:
                    with open(self.path("rounds", *rel.split("/")), "rb") as handle:
                        raw = handle.read(left + 1)
                except OSError:
                    continue
                if b"\x00" in raw[:4000]:
                    continue
                text = raw.decode("utf-8", "replace")
                piece = text[:max(600, left // max(1, min(8, len(newest["files"]))))]
                shown.append(f"--- {rel} ---\n{piece}" + ("\n[...]" if len(piece) < len(text) else ""))
            if shown:
                parts.append(f"THE START OF THE FILES ROUND {newest['n']} FINISHED:\n" + "\n\n".join(shown))
        return "\n\n".join(parts)

    def vet(self, draft):
        """Checked before a round's plan is accepted (nobody reads the plan before it runs, so this code does).
        Returns the problems, for the foreman to fix. It also hands the round the earlier rounds' files."""
        problems = []
        if not isinstance(draft, dict):
            return ["the answer must be one JSON object"]
        if draft.get("answer") and not draft.get("steps"):
            return ["this is a persistent job and the user is away: answer with a plan for this round (\"steps\"), not with {\"answer\": ...}"]
        folders = [f for f in (draft.get("folders") or []) if isinstance(f, dict) and str(f.get("name", "")).lower() != "earlier"]
        for folder in folders:
            if folder.get("access") == "write" and not self.typed(folder.get("path")):
                problems.append(f"folder \"{folder.get('path')}\": write access is not given, because the user did not type that folder's path "
                                "themselves. Use \"read\" access, and have the workers write their results to their own workspace")
        if os.path.isdir(self.path("rounds")) and any(names for _d, _s, names in os.walk(self.path("rounds"))):
            folders.append({"name": "earlier", "path": self.path("rounds"), "access": "read"})
        draft["folders"] = folders
        return problems

    # ---- how it ends

    def end(self, status, reason, report=""):
        with self.lock:
            if report.strip():
                os.makedirs(self.dir, exist_ok=True)
                temp = self.path("report.md.tmp")
                with open(temp, "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(f"# Report\n\nWritten {time.strftime('%Y-%m-%d %H:%M')}. The job:\n\n> " +
                                 self.goal(1500).replace("\n", "\n> ") + "\n\n" + report.strip() + "\n")
                swap_in(temp, self.path("report.md"))
            self.state.update(active=False, phase="ended", status=status, end_reason=reason, ended=time.time())
            self.stage, self.draft = "", ""
            self.save()

    def facts(self):
        """The line of plain facts under a report. Counted by this code, not written by a model."""
        st = self.state
        rounds = [r for r in st.get("rounds", []) if r.get("ended") and r.get("status") != "rejected"]
        done, total = sum(r.get("done", 0) for r in rounds), sum(r.get("total", 0) for r in rounds)
        tokens = sum(r.get("tokens", 0) for r in rounds)
        return (f"{len(rounds)} round{'' if len(rounds) == 1 else 's'} · {done} of {total} steps passed their check · worked "
                f"{spell_time(st.get('worked_s', 0))} · {tokens:,} local tokens · {st.get('findings', 0)} finished file"
                f"{'' if st.get('findings', 0) == 1 else 's'} kept · {st.get('checks', 0)} supervisor check{'' if st.get('checks', 0) == 1 else 's'}"
                + (f" · {st['waiting']} thing{'' if st['waiting'] == 1 else 's'} decided without you (see waiting.md)" if st.get("waiting") else "")
                + f" · job folder: `{self.dir}`")

    def plain_report(self, why):
        """A report put together by this code alone, for when no model can be asked (Stop, or the swarm is gone)."""
        rounds = [r for r in self.state.get("rounds", []) if r.get("ended")]
        lines = [f"**{why}**", ""]
        if rounds:
            lines += ["## What each round did", ""]
            for r in rounds[-12:]:
                summary = " ".join(str(r.get("summary") or "").split())
                lines.append(f"- **Round {r['n']}**: {r.get('done', 0)} of {r.get('total', 0)} steps passed. " +
                             (summary[:500] + (" [...]" if len(summary) > 500 else "") if summary else
                              " ".join(str(r.get("understanding") or "").split())[:300]))
            if len(rounds) > 12:
                lines.insert(4, f"- (the {len(rounds) - 12} rounds before these are in plan.md)")
        else:
            lines.append("No round was finished.")
        files, count = self.earlier_files(12)
        if files:
            lines += ["", "## Files", ""] + [f"- `{line.split('  (')[0].replace('pc/earlier/', '')}`" for line in files] + \
                     ([f"- and {count - len(files)} more"] if count > len(files) else []) + \
                     ["", f"They are in `{self.path('rounds')}`; `findings.md` beside it has the start of each."]
        return "\n".join(lines)

    def view(self, detail=12):
        """What the window shows about the job."""
        st = self.state
        rounds = []
        all_rounds = st.get("rounds", [])
        for index, r in enumerate(all_rounds):
            item = {key: r.get(key) for key in ("n", "job", "steps", "planned", "ended", "done", "total", "minutes", "check", "status", "tokens")}
            if index >= len(all_rounds) - detail:      # the newest rounds carry their plan and write-up; older ones only the headline
                item.update(text=r.get("text"), summary=r.get("summary"), understanding=r.get("understanding"))
            rounds.append(item)
        keep = ("started", "active", "ended", "status", "phase", "end_reason", "findings", "checks", "last_check", "waiting", "worked_s",
                "until", "duration", "first_round", "lineup", "agents")
        return dict({key: st[key] for key in keep if key in st}, id=self.id, dir=self.dir, rounds=rounds, stage=self.stage,
                    draft=self.draft, report=os.path.isfile(self.path("report.md")))


class Ops:
    """Everything the loop does to the outside world: the swarm, the foreman, the job runner, the models. The panel
    hands in its own (so the window shows what is going on); the tests hand in a scripted one."""

    def __init__(self, jobs=None):
        self.jobs = jobs or JOBS
        self.proc = None

    def log(self, text):
        print(f"[persistent] {text}", flush=True)

    def swarm(self):
        import servers
        return servers.read_state()

    def start_swarm(self, lineup, agents, vision):
        """Start the swarm this job was started with. (ok, why not)."""
        args = [sys.executable, "-I", "servers.py", "up", str(lineup), str(agents)] + (["--vision"] if vision else [])
        done = subprocess.run(args, cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        out = (done.stdout or "").strip()
        for line in out.splitlines():
            self.log(line)
        why = next((line for line in out.splitlines() if re.search(r"NOT STARTED|FAILED|missing|unknown", line)), out.splitlines()[-1] if out else "")
        return done.returncode == 0, " ".join(why.split())[:240]

    def stop_swarm(self):
        """Stop the model servers (only called between rounds, to start them again with what the job needs)."""
        subprocess.run([sys.executable, "-I", "servers.py", "down"], cwd=HERE, capture_output=True, creationflags=NO_WINDOW)

    def history(self):
        return ""

    def plan(self, goal, brief, vet, on_delta=None):
        import foreman
        return foreman.plan(goal, on_delta=on_delta, history=self.history(), brief=brief, rules=RULES, vet=vet)

    def save(self, result):
        """Write the round's plan as a job folder. Its name is made its own: two rounds planned in the same minute
        under the same name would otherwise share one folder."""
        import foreman
        job = result["job"]
        while os.path.exists(os.path.join(foreman.JOBS, f"{job['name']}-{time.strftime('%m%d-%H%M')}")):
            job["name"] = (job["name"][:28] + "x")[-30:] if len(job["name"]) >= 30 else job["name"] + "x"
        return foreman.save(result)

    def set_minutes(self, name, minutes):
        """A round's own time limit: what is left of the job's time (the runner then ends the round by itself)."""
        path = os.path.join(self.jobs, name, "job.json")
        try:
            with open(path, encoding="utf-8") as handle:
                job = json.load(handle)
            job.setdefault("budget", {})["max_minutes"] = max(1, int(minutes))
            temp = path + ".tmp"
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump(job, handle, indent=1)
            swap_in(temp, path)
        except (OSError, ValueError):
            pass

    def started(self, proc, name):
        """The runner for a round has been started (the panel notes it, so its agents view and Stop work)."""

    def run_job(self, name, stop, kill_at=None):
        """Run (or carry on) one round's job and wait for it. Returns the runner's exit code; None when it was stopped."""
        run_dir = os.path.join(self.jobs, name, "run")
        os.makedirs(run_dir, exist_ok=True)
        with open(os.path.join(run_dir, "console.log"), "a", encoding="utf-8") as console:
            self.proc = subprocess.Popen([sys.executable, "-I", "hive.py", "run", os.path.join(self.jobs, name)], cwd=HERE, stdout=console,
                                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            self.started(self.proc, name)
            while self.proc.poll() is None:
                if stop.is_set() or (kill_at and time.time() > kill_at):
                    self.kill_job()
                    break
                time.sleep(0.4)
            code = self.proc.wait()
        return None if stop.is_set() else code

    def kill_job(self):
        proc = self.proc
        if proc and proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)

    def round_result(self, name, since=0):
        """How a round's job stands, from its own records: counts, what is not finished, the finished end products
        (the output of every passed step that no other step builds on) and the team's write-up. None when there is
        no record at all."""
        import hive
        jobdir = os.path.join(self.jobs, name)
        try:
            job = hive.load_job(jobdir)
            with open(os.path.join(jobdir, "run", "state.json"), encoding="utf-8") as handle:
                state = json.load(handle)
        except (OSError, ValueError, KeyError):
            return None
        nodes = state.get("nodes", {})
        counts = {}
        for entry in nodes.values():
            counts[entry["status"]] = counts.get(entry["status"], 0) + 1
        titles = {node["id"]: hive.node_title(node) for node in job["nodes"]}
        built_on = {need for node in job["nodes"] for need in node["needs"]}
        products = []
        for node in job["nodes"]:
            if node["id"] in built_on or nodes.get(node["id"], {}).get("status") != "done":
                continue
            for output in node["outputs"]:
                path = os.path.join(jobdir, "run", "done", node["id"], output)
                if os.path.isfile(path):
                    products.append({"step": node["id"], "title": titles[node["id"]], "file": output, "path": path})
        response = ""
        path = os.path.join(jobdir, "run", "RESPONSE.md")
        try:
            if os.path.getmtime(path) >= since - 1:
                with open(path, encoding="utf-8") as handle:
                    response = handle.read(40_000).split("\n---\n")[0].strip()
        except OSError:
            pass
        return {"total": len(nodes), "done": counts.get("done", 0),
                "pending": counts.get("pending", 0) + counts.get("running", 0),
                "unfinished": [(titles.get(n, n), " ".join(str(e.get("why") or e["status"]).split())[:160])
                               for n, e in nodes.items() if e["status"] in ("escalated", "blocked")],
                "tokens": sum(e.get("tokens", 0) for e in nodes.values()),
                "seconds": sum(e.get("seconds", 0) for e in nodes.values()), "products": products, "response": response}

    def ask(self, roles, system, user, max_tokens, on_delta=None):
        """One question to a model of the running swarm, in a fresh context: the first of `roles` the swarm has.
        Returns (answer, the model's name), or (None, why not)."""
        import hive
        swarm = self.swarm()
        if not swarm:
            return None, "no swarm is up"
        role = next((swarm["roles"][name] for name in roles if name in swarm["roles"]), None)
        if not role:
            return None, "the swarm has no such model"
        try:
            message, _meta, _seconds = hive.chat(role["url"], [{"role": "system", "content": system}, {"role": "user", "content": user}],
                                                 None, max_tokens, on_delta)
        except (hive.InfraError, hive.ToolError) as exc:
            return None, str(exc)
        return (message.get("content") or "").strip(), role["label"]

    def room(self, roles):
        """Characters of material that fit in one question to the first of `roles` the swarm has."""
        swarm = self.swarm() or {}
        role = next((swarm["roles"][name] for name in roles if name in swarm.get("roles", {})), None)
        return max(6000, int((role or {}).get("ctx_per_slot", 32768) * 2.0) - 14000)

    def wait(self, seconds, stop):
        stop.wait(seconds)

    def ended(self, mission, text):
        """The job has ended; `text` is the reply for the conversation."""


class Runner:
    """Carries one persistent job on from wherever its state says it is, until it ends or is stopped."""

    def __init__(self, mission, ops):
        self.m, self.ops, self.stop = mission, ops, threading.Event()
        self.mark = None      # when the piece of work in hand began (None until the loop runs)

    def put(self, **changes):
        """Record a step forward. Refused once this runner has been stopped, so a model call that returns late cannot
        write over a job that was ended (or started again) meanwhile."""
        with self.m.lock:
            if self.stop.is_set():
                return False
            self.m.state.update(changes)
            self.m.save()
            return True

    def halt(self):
        """Stop working (the panel is closing, or the user pressed Stop). The job's state stays as it is on disk."""
        self.stop.set()
        self.ops.kill_job()

    def loop(self):
        m = self.m
        self.mark = time.time()
        try:
            while not self.stop.is_set() and m.state.get("active"):
                phase = m.state.get("phase") or "plan"
                if phase == "ended":
                    break
                step = {"plan": self.plan_round, "run": self.run_round, "collect": self.collect_round, "check": self.check_round,
                        "report": self.write_report}.get(phase)
                if not step:
                    self.put(phase="plan")
                    continue
                if phase in ("plan", "run", "check") and not self.ensure_swarm():
                    continue
                step()
                now = time.time()
                with m.lock:
                    if not self.stop.is_set():
                        m.state["worked_s"] = m.state.get("worked_s", 0) + (now - self.mark)
                        m.save()
                self.mark = now
        except Exception as exc:      # a fault in this loop must not leave a job that looks alive and is not
            self.ops.log(f"the persistent job stopped on an error: {exc!r}")
            if not self.stop.is_set():
                text = m.plain_report(f"The job stopped on an error in the panel itself: {exc!r}. What was finished before that is kept.")
                text = f"{text}\n\n---\n{m.facts()}\n"
                self.ops.ended(m, text)
                m.end("error", f"an error in the panel: {exc!r}"[:300], text)
                autostart(False)
        finally:
            if not self.stop.is_set():
                m.stage = ""

    # ---- the swarm must be up

    def ensure_swarm(self):
        m, tries = self.m, 0
        while not self.stop.is_set():
            swarm = self.ops.swarm()
            if swarm and (swarm.get("vision") or not m.state.get("vision")):
                return True
            if swarm:
                # Found 2026-12-22 (the user switched Computer use on while a swarm was up): the switch is read when a
                # swarm starts, so a job would have used the running swarm and had no computer use, silently. This
                # is only ever reached between rounds, when nothing is running in the swarm.
                m.stage = "Restarting the swarm with computer use"
                self.ops.log("the running swarm was started without computer use and this job has it switched on: starting it again")
                self.ops.stop_swarm()
            if m.out_of_time():
                self.put(phase="report", end_reason="The time you gave it ran out while the swarm could not be started.")
                return False
            m.stage = "Starting the swarm"
            ok, why = self.ops.start_swarm(m.state.get("lineup"), m.state.get("agents"), m.state.get("vision"))
            if ok and self.ops.swarm():
                return True
            wait = RETRY_WAITS[min(tries, len(RETRY_WAITS) - 1)]
            tries += 1
            m.stage = f"The swarm did not start ({why or 'see the log'}). Trying again in {spell_time(wait)}"
            self.ops.wait(wait, self.stop)
        return False

    # ---- one round

    def plan_round(self):
        m, st = self.m, self.m.state
        rounds = st.get("rounds", [])
        n = len(rounds) + 1
        if m.out_of_time():
            self.put(phase="report", end_reason="The time you gave it is up.")
            return
        if not st.get("until") and n - st.get("first_round", 1) >= MAX_ROUNDS_UNTIMED:
            self.put(phase="report", end_reason=f"It had run {MAX_ROUNDS_UNTIMED} rounds without the supervisor calling it finished, which is "
                                                "the most a job with no time limit gets.")
            return
        m.stage = f"Planning round {n}"
        st["ledger_room"] = self.ops.room(["worker"])
        try:
            result = self.ops.plan(m.goal(6000), m.brief(n), m.vet)
        except Exception as exc:
            result = {"ok": False, "error": repr(exc)}
        if self.stop.is_set():
            return
        if not result.get("ok") or not result.get("job"):
            bad = st.get("bad_plans", 0) + 1
            why = " ".join(str(result.get("error") or "the foreman answered instead of planning").split())[:500]
            self.ops.log(f"round {n} could not be planned ({bad} in a row): {why}")
            m._add("plan.md", f"\n## Round {n}: no usable plan ({time.strftime('%Y-%m-%d %H:%M')})\n\n{why}\n")
            if bad >= BAD_PLANS:
                self.put(bad_plans=bad, phase="report", end_reason=f"The foreman could not make a usable plan for round {n}, {BAD_PLANS} times in a row.")
            elif self.put(bad_plans=bad):
                self.ops.wait(RETRY_WAITS[min(bad - 1, len(RETRY_WAITS) - 1)], self.stop)
            return
        left = m.time_left()
        if left is not None:
            result["job"].setdefault("budget", {})["max_minutes"] = max(1, int(left // 60) + 1)
        result["job"]["name"] = f"{str(result['job'].get('name') or 'job')[:24].strip('-')}-r{n:02d}"
        name = self.ops.save(result)
        plan = result.get("plan") or {}
        for question in plan.get("questions") or []:
            m.waiting(f"Round {n}, the foreman would have asked: {question}", "nobody was there, so it decided itself; say so if it decided wrong")
        entry = {"n": n, "job": name, "planned": time.time(), "understanding": str(plan.get("understanding") or "")[:1200],
                 "text": str(result.get("text") or "")[:6000], "steps": len(result["job"].get("nodes", [])), "planner": result.get("planner", "")}
        m._add("plan.md", f"\n## Round {n} ({time.strftime('%Y-%m-%d %H:%M')}, job `{name}`)\n\n" +
               (f"The supervisor's order: {st['instruction']}\n\n" if st.get("instruction") else "") + entry["text"] + "\n")
        self.put(rounds=rounds + [entry], phase="run", bad_plans=0)
        self.ops.log(f"round {n} planned as '{name}': {entry['steps']} step(s)")

    def run_round(self):
        m, st = self.m, self.m.state
        entry = st["rounds"][-1]
        n, name = entry["n"], entry["job"]
        m.stage = f"Round {n}: the agents are working"
        left = m.time_left()
        if left is not None:
            self.ops.set_minutes(name, left // 60 + 1)
        code = self.ops.run_job(name, self.stop, kill_at=st["until"] + LATE_KILL_S if st.get("until") else None)
        if self.stop.is_set():
            return
        result = self.ops.round_result(name, entry.get("planned", 0))
        if result is None or (code == 2 and not result["done"]):
            # the runner turned the job down before any work (a contract fault, or the computer could not be switched on)
            entry.update(status="rejected", ended=time.time(), done=0, total=(result or {}).get("total", entry.get("steps", 0)))
            bad = st.get("bad_plans", 0) + 1
            m._add("plan.md", f"\nRound {n} could not be run: the job runner turned the plan down.\n")
            self.put(bad_plans=bad, phase="report" if bad >= BAD_PLANS else "plan",
                     **({"end_reason": f"The job runner turned the foreman's plan down {BAD_PLANS} times in a row."} if bad >= BAD_PLANS else {}))
            return
        if result["pending"] and not m.out_of_time():
            # cut off before it finished: the model servers went away, or the runner died. Carry the same round on.
            reruns, seen = entry.get("reruns", 0) + 1, entry.get("done_seen", -1)
            stuck = entry.get("stuck", 0) + 1 if result["done"] <= seen else 0
            entry.update(reruns=reruns, done_seen=result["done"], stuck=stuck)
            if stuck < STUCK_RERUNS:
                wait = RETRY_WAITS[min(stuck, len(RETRY_WAITS) - 1)]
                self.ops.log(f"round {n} was cut off with {result['pending']} step(s) to go; carrying it on in {wait} s")
                m.stage = f"Round {n} was cut off with {result['pending']} steps to go. Carrying it on in {spell_time(wait)}"
                if self.put():
                    self.ops.wait(wait, self.stop)
                return
        self.put(phase="collect")

    def collect_round(self):
        """Keep what the round produced in the job folder, where later rounds, the supervisor and the user find it."""
        m, st = self.m, self.m.state
        entry = st["rounds"][-1]
        n, name = entry["n"], entry["job"]
        m.stage = f"Round {n}: keeping what it produced"
        result = self.ops.round_result(name, entry.get("planned", 0)) or {"total": 0, "done": 0, "pending": 0, "unfinished": [], "tokens": 0,
                                                                         "seconds": 0, "products": [], "response": ""}
        kept, lines = [], []
        for product in result["products"]:
            rel = f"round-{n:02d}/{product['step']}/{product['file']}"
            target = m.path("rounds", *rel.split("/"))
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copyfile(product["path"], target)
                kept.append(rel)
                with open(target, "rb") as handle:
                    raw = handle.read(6001)
                body = "(not a text file)" if b"\x00" in raw[:4000] else raw.decode("utf-8", "replace")[:6000].strip()
                lines.append(f"### {product['title']}: `{rel}`\n\n{body}" + ("\n[... the file goes on]" if len(raw) > 6000 else "") + "\n")
            except OSError as exc:
                self.ops.log(f"could not keep {rel}: {exc!r}")
        minutes = (time.time() - entry.get("planned", time.time())) / 60
        entry.update(ended=time.time(), done=result["done"], total=result["total"], unfinished=result["unfinished"][:20], tokens=result["tokens"],
                     minutes=round(minutes, 1), files=kept, summary=result["response"][:2500])
        m._add("findings.md", f"\n## Round {n} ({time.strftime('%Y-%m-%d %H:%M')}): {result['done']} of {result['total']} steps passed, "
                              f"{len(kept)} finished file(s)\n\n" + ("\n".join(lines) if lines else "Nothing was finished in this round.\n"))
        m._add("plan.md", f"\nRound {n} ended {time.strftime('%Y-%m-%d %H:%M')}: {result['done']} of {result['total']} steps passed" +
               (f"; not finished: {'; '.join(t for t, _w in result['unfinished'][:8])}" if result["unfinished"] else "") + ".\n")
        idle = st.get("no_progress", 0) + 1 if not result["done"] else 0
        changes = {"findings": st.get("findings", 0) + len(kept), "no_progress": idle}
        if idle >= NO_PROGRESS_ROUNDS:
            changes.update(phase="report", end_reason=f"{NO_PROGRESS_ROUNDS} rounds in a row finished nothing, so it stopped instead of going round in circles.")
        elif m.out_of_time():
            changes.update(phase="report", end_reason="The time you gave it is up.")
        else:
            changes["phase"] = "check"
        self.put(**changes)

    def check_round(self):
        """The supervisor: a model with a fresh head (the swarm's reviewer where it has one, so it is not the model that
        made the plan) rules on the job so far and gives the order for the next round."""
        m, st = self.m, self.m.state
        entry = st["rounds"][-1]
        n = entry["n"]
        m.stage = f"The supervisor is looking round {n} over"
        roles = ["judge", "second", "worker"]
        answer, who = self.ops.ask(roles, SUPERVISOR, m.check_text(self.ops.room(roles)), 3000)
        if self.stop.is_set():
            return
        verdict = read_verdict(answer) if answer else None
        if not verdict:
            unread = st.get("unread", 0) + 1
            why = "The supervisor could not be asked, or its answer could not be read."
            m.record_check("unchecked", why, "", n)
            entry["check"] = {"verdict": "unchecked", "why": why, "instruction": "", "by": who if answer else ""}
            if not st.get("until") and unread >= UNREAD_CHECKS:
                self.put(unread=unread, phase="report", end_reason=f"The supervisor could not be read {UNREAD_CHECKS} times in a row, and with no "
                                                                   "time limit nothing else says when to stop.")
            else:
                self.put(unread=unread, phase="plan", instruction="")
            return
        m.record_check(verdict["verdict"], verdict["why"], verdict["instruction"], n)
        entry["check"] = dict(verdict, by=who)
        m._add("plan.md", f"\nThe supervisor ({who}) after round {n}: {VERDICTS[verdict['verdict']]}. {verdict['why']}" +
               (f"\nNext: {verdict['instruction']}" if verdict["instruction"] and verdict["verdict"] != "finished" else "") + "\n")
        self.ops.log(f"supervisor after round {n}: {verdict['verdict']}. {verdict['why'][:200]}")
        if verdict["verdict"] == "finished":
            self.put(unread=0, phase="report", end_reason="The supervisor ruled it finished.")
        else:
            self.put(unread=0, phase="plan", instruction=verdict["instruction"])

    # ---- the end

    def write_report(self):
        m, st = self.m, self.m.state
        m.stage, m.draft = "Writing the report", ""
        reason = st.get("end_reason") or "The job ended."
        room = self.ops.room(["worker"])
        rounds = [r for r in st.get("rounds", []) if r.get("ended")]
        material = [f"What the user asked for:\n<<<\n{m.goal(5000)}\n>>>", f"Why the job ended: {reason}",
                    "What each round did, oldest first:\n" + (m.ledger(room // 2) or "(no round was finished)")]
        shown, left = [], room // 2
        for r in reversed(rounds):
            for rel in r.get("files") or []:
                if left < 800:
                    break
                try:
                    with open(m.path("rounds", *rel.split("/")), "rb") as handle:
                        raw = handle.read(left + 1)
                except OSError:
                    continue
                if b"\x00" in raw[:4000]:
                    continue
                text = raw.decode("utf-8", "replace")
                piece = text[:min(len(text), max(1500, left // 3))]
                shown.append(f"--- {m.path('rounds', *rel.split('/'))} ---\n{piece}" +
                             (f"\n[... {len(text) - len(piece)} more characters in the file]" if len(piece) < len(text) else ""))
                left -= len(piece)
            if left < 800 or len(shown) >= 8:
                break
        if shown:
            material.append("The newest finished files (full path, then the content):\n\n" + "\n\n".join(shown))

        def drafting(kind, piece):
            if kind == "writing":
                m.draft = (m.draft + piece)[-12000:]
        text, who = None, ""
        if rounds and self.ops.swarm():
            text, who = self.ops.ask(["worker"], REPORT, "\n\n".join(material), 3000, drafting)
        if self.stop.is_set():
            return
        if text:
            writer = f"written by {who} from what the rounds produced"
        else:
            text, writer = m.plain_report(reason), "put together by script (no model was asked)"
        text = f"{text.strip()}\n\n---\n{reason} {m.facts()}\n\n*Report {writer}.*\n"
        with m.lock:
            if self.stop.is_set():
                return
            # "done" is a job that reached its end (finished, or its time was up); anything else gave up early
            ok = reason.startswith(("The supervisor ruled", "The time you gave it is up"))
            # the conversation gets the report first, then the job is marked ended: the window never shows a job
            # that is neither running nor reported
            self.ops.ended(m, text)
            m.end("done" if ok else "gave_up", reason, text)
        if st.get("autostart"):
            autostart(False)
        self.ops.log(f"the persistent job ended: {reason}")


def stop_job(mission, runner, ops):
    """The user pressed Stop: the job ends for good, with a report of what there is, put together by script at once."""
    if runner:
        runner.halt()
    if not mission.active:
        return ""
    if runner and runner.mark:
        # the round that was cut short was worked on too (the first stopped job said "worked 12 seconds" after 4 minutes)
        with mission.lock:
            mission.state["worked_s"] = mission.state.get("worked_s", 0) + (time.time() - runner.mark)
    text = mission.plain_report(f"Stopped by you at {time.strftime('%H:%M')}. What the rounds had finished is kept.")
    text = f"{text}\n\n---\n{mission.facts()}\n\n*Report put together by script. Send a message with Persistent on to carry this job on.*\n"
    ops.ended(mission, text)
    mission.end("stopped", "You stopped it.", text)
    if mission.state.get("autostart"):
        autostart(False)
    return text


def main(argv):
    """python -I persist.py list            every persistent job on this PC, newest first
       python -I persist.py show <id>       where one stands"""
    if argv[:1] == ["list"]:
        try:
            names = sorted(os.listdir(ROOT), reverse=True)
        except OSError:
            names = []
        for name in names:
            mission = Mission(os.path.join(ROOT, name))
            if mission.exists():
                st = mission.state
                print(f"{name}  {'running' if st.get('active') else st.get('status') or '?':8}  {len(st.get('rounds', []))} round(s)  "
                      f"{' '.join(mission.goal(90).split())}")
        return 0
    if argv[:1] == ["show"] and len(argv) > 1:
        mission = Mission(os.path.join(ROOT, argv[1]))
        print(json.dumps(mission.view(), indent=1))
        return 0
    print(main.__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
