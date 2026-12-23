"""The foreman: turns what the user says, in their own words, into a job the swarm can run.

  python -I foreman.py "what you want, in plain words"            plan it and print the plan (needs a swarm up)
  python -I foreman.py --run "what you want"                      plan it, then run it

A local model (the swarm's own worker model, already loaded) reads the request and writes a plan: what it
understood, the steps, full instructions for each step, and what each step's output must look like. This
script checks the plan the way the runner checks any job, sends it back to the model to fix if it is not
valid, and writes it as a normal job folder under jobs\\. Nothing here needs Claude or the internet.

What a planned job can and cannot promise: every step gets a mechanical check (file written, right format
and length, required things mentioned, code compiles) and a review question answered by a second model.
That is weaker than a job Claude writes with checks made for the task, and the report says which kind it was.
"""
import fnmatch
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hive  # noqa: E402
import servers  # noqa: E402

JOBS = os.path.join(HERE, "jobs")
SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".next", "vendor", "__pycache__", ".godot", ".venv"}

SYSTEM = """You are the foreman of a team of small AI workers on the user's own PC. The user tells you, in their own casual words, what they want done. You turn that into a plan the team can carry out without asking them anything else. Assume they mean the sensible thing.

How the team works:
- Each step is done by ONE worker that knows NOTHING except the instructions you write for that step. Write each step's instructions as complete, plain, specific sentences: what to read, what to produce, in what form, what to leave out. Never write "as discussed" or "the above".
- Steps with no dependency on each other run at the same time, so split big work into many small independent steps. Use "for_each" (a list of things) or "for_each_file" (every matching file in a folder) to make one step per item; write {item} where the item goes.
- A step can depend on earlier steps with "needs": it then gets their finished output files to read. Use a final step that needs the others to combine results into ONE deliverable.
- Each step writes exactly one output file with a fixed plain name such as summary.md (a repeating step uses that same name for every item: each item gets its own folder, so never put {item} in "output"). A script checks its form (format, length, things it must mention) and a second AI answers your "review" question about it. Make the review question narrow and checkable, for example "Does the summary state anything the source does not say?".
- Workers can: read and write files in their own workspace; read folders on this PC that you list under "folders" (and change them only when access is "write"); search the web and read web pages when the step has "web": true.
- Workers cannot: run programs, open applications, see pictures, log in to websites, or ask the user questions.{COMPUTER}

Rules for you:
- You remember the conversation so far; it is shown before the user's new message. A follow-up such as "do the same for the other folder", "expand the second point" or "now fix those" refers to it. To build on earlier work, list that job's files folder under "folders" with read access and tell the workers exactly which files to read there.
- If the new message is a question you can answer completely and truthfully from the conversation so far, do not plan anything. Answer with this instead of a plan: {"answer": "your reply to the user, in markdown"}. Use it only when no new work is needed.
- If the user asks you to open or show something from the conversation ("open it", "open that file", "show me the folder"), do not plan anything. Answer with {"answer": "one short line saying what you are opening", "open": ["the full path of the file or folder"]}. Use only paths given in the conversation so far; for "it", use the finished file of the most recent job.
- Only ask a question if the request truly cannot be planned without the answer (for example, no folder was given and one is needed). Otherwise decide yourself and say what you decided in "understanding". At most 2 questions. If you ask questions, still give your best plan.
- Only list a folder if the user gave its path. Give "write" access only if they clearly asked for files to be changed or created there.
- Keep it as small as does the job well: usually 2 to 12 steps before for_each expands.
- Do not invent facts about the task. Do not do the work yourself; only plan it.

Answer with ONE JSON object and nothing else, in exactly this shape:
{
  "understanding": "2-4 sentences: what the user wants and any decision you made for them",
  "questions": [],
  "name": "short-name-with-dashes",
  "goal": "one sentence",
  "constraints": ["rule every worker must follow", "..."],
  "done_when": ["what must be true at the end", "..."],
  "folders": [{"name": "short", "path": "C:\\\\full\\\\path", "access": "read"}],
  "steps": [
    {
      "id": "short-id",
      "needs": [],
      "for_each": ["only if this step repeats per item"],
      "for_each_file": {"folder": "short", "pattern": "*.md"},
      "web": false,
      "instructions": "complete instructions for the worker. Use {item} if the step repeats.",
      "output": "file-name.md",
      "format": "markdown",
      "min_words": 0,
      "max_words": 0,
      "json_keys": [],
      "must_mention": [],
      "needs_sources": false,
      "review": "one narrow question about the output"
    }
  ]
}
Leave out "for_each" and "for_each_file" when the step does not repeat. "format" is one of: text, markdown, json, python, csv. Use 0 for no word limit.
"must_mention" is a list of exact words a script looks for in the output, letter for letter (capitals aside). Use it only for words you already know the finished output must hold: a name, an address or a number that the user gave or that you wrote into the step's instructions. Never a description of what to include ("the author", "a definition", "an example"): a good output does not hold those words and would fail. Leave it empty when unsure; the "review" question is the place to check content."""


def findable(step, request, fill):
    """The step's "must_mention" as the checker will get it: only words it could ever find. The checker looks for each
    entry letter for letter, so an entry is kept when those words are in the request or in the step's own instructions
    (a name, an address, a number, the item of a repeating step). A planner often writes a description there instead
    ("author of each quote", "definition"), which fails good work; those are left out, and the review question, which a
    model answers, is what checks content."""
    known = " ".join((str(request), fill(step.get("instructions", "")))).lower()
    kept = []
    for entry in step.get("must_mention") or []:
        words = " ".join(fill(entry).split())
        if words and words.lower() in " ".join(known.split()) and words not in kept:
            kept.append(words)
    return kept[:12]


def slug(text, fallback="job"):
    text = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:32].strip("-")
    return text or fallback


def find_json(text):
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in the answer")
    depth, in_string, escape = 0, False, False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            escape = (char == "\\") and not escape
            if char == '"' and not escape:
                in_string = False
            if char != "\\":
                escape = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start:index + 1])
    raise ValueError("the JSON object is not closed (the answer was cut off)")


def build_job(plan, request):
    """Plan (from the model) -> job dict + per-step check specs. Raises ValueError listing every problem."""
    problems = []
    for key in ("understanding", "goal", "steps"):
        if not plan.get(key):
            problems.append(f"\"{key}\" is missing or empty")
    steps = plan.get("steps") if isinstance(plan.get("steps"), list) else []
    folders = []
    for folder in plan.get("folders") or []:
        name, path = slug(folder.get("name", ""), "folder").replace("-", "_"), str(folder.get("path", ""))
        if not os.path.isdir(path):
            problems.append(f"folder \"{path}\" does not exist on this PC; only list folders the user named")
            continue
        folders.append({"name": name, "path": os.path.realpath(path),
                        "access": "write" if folder.get("access") == "write" else "read", "_given": folder.get("name")})
    by_given = {f["_given"]: f for f in folders} | {f["name"]: f for f in folders}
    nodes, specs, expanded = [], {}, {}
    seen = set()
    for index, step in enumerate(steps, 1):
        sid = slug(step.get("id") or f"step-{index}", f"step-{index}")
        if sid in seen:
            sid = f"{sid}-{index}"
        seen.add(sid)
        step["_id"] = sid
        if not str(step.get("instructions", "")).strip() or len(str(step["instructions"]).split()) < 12:
            problems.append(f"step \"{sid}\": instructions are missing or too short; the worker knows nothing else, "
                            "so write complete instructions (what to read, what to produce, in what form)")
        if not re.fullmatch(r"[\w.-]{1,60}", str(step.get("output", ""))):
            problems.append(f"step \"{sid}\": \"output\" must be one plain file name such as summary.md, without "
                            "{item} or folders. Keep the step repeating: every item gets its own folder, so the "
                            "same file name for every item is correct")
        items = None
        if step.get("for_each_file"):
            spec = step["for_each_file"]
            folder = by_given.get(spec.get("folder"))
            if not folder:
                problems.append(f"step \"{sid}\": for_each_file names the folder \"{spec.get('folder')}\", which is not "
                                "in \"folders\"")
            else:
                items = []
                for dirpath, dirs, names in os.walk(folder["path"]):
                    dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                    for name in sorted(names):
                        if fnmatch.fnmatch(name.lower(), str(spec.get("pattern", "*")).lower()):
                            rel = os.path.relpath(os.path.join(dirpath, name), folder["path"]).replace("\\", "/")
                            items.append(f"pc/{folder['name']}/{rel}")
                if not items:
                    problems.append(f"step \"{sid}\": no file in {folder['path']} matches \"{spec.get('pattern')}\"")
                elif len(items) > 300:
                    problems.append(f"step \"{sid}\": {len(items)} files match; narrow the pattern to at most 300")
        elif step.get("for_each"):
            items = [str(i) for i in step["for_each"] if str(i).strip()][:300]
        if items is not None and "{item}" not in str(step.get("instructions", "")):
            problems.append(f"step \"{sid}\" repeats per item, so its instructions must contain {{item}}")
        expanded[sid] = [f"{sid}-{n:03d}" for n in range(1, len(items) + 1)] if items is not None else [sid]
        expanded[str(step.get("id"))] = expanded[sid]
        step["_items"] = items
    any_web = any(step.get("web") for step in steps)
    has_browser = any_web and browser_ready()      # a web step also gets a real browser of its own, when this PC has one
    for step in steps:
        sid = step["_id"]
        needs = []
        for need in step.get("needs") or []:
            if str(need) not in expanded and slug(need) not in expanded:
                problems.append(f"step \"{sid}\" needs \"{need}\", which is not a step id")
            else:
                needs += expanded.get(str(need)) or expanded[slug(need)]
        needs = [n for n in dict.fromkeys(needs) if n not in expanded[sid]]
        tools = ["list_files", "read_file", "write_file"] + (["read_deps"] if needs else []) + \
                (["web_search", "fetch_url"] if step.get("web") else []) + \
                (list(hive.BROWSER_TOOLS) if step.get("web") and has_browser else []) + \
                (["use_computer"] if step.get("computer") else [])
        for number, node_id in enumerate(expanded[sid], 1):
            item = step["_items"][number - 1] if step["_items"] is not None else None
            fill = lambda text: str(text).replace("{item}", item) if item is not None else str(text)
            output = fill(step.get("output", "out.txt")) if item is None else str(step.get("output", "out.txt"))
            prompt = fill(step.get("instructions", "")) + f"\n\nWrite your result to the file {output}."
            if needs:
                prompt += " The finished work of earlier steps is in deps/: call read_deps to read all of it."
            if step.get("web"):
                prompt += (" Use web_search to find sources and fetch_url to read them" +
                           (", and your browser for a page that needs a search box, a click or scripts to show its text"
                            if has_browser else "") + ". Give the web address of "
                           "every source you used. Do not state anything you did not read in a source.")
            node = {"id": node_id, "needs": needs, "tools": tools, "prompt": prompt, "outputs": [output],
                    "check": {"cmd": ["{python}", "-I", "checks/generic_check.py", "{work}",
                                      f"checks/specs/{node_id}.json"]}}
            if str(step.get("review", "")).strip():
                node["review"] = fill(step["review"])
                if item is not None and item.startswith("pc/"):
                    node["review_files"] = [item]
            nodes.append(node)
            specs[node_id] = {"output": output, "format": step.get("format") if step.get("format") in
                              ("text", "markdown", "json", "python", "csv") else "text",
                              "min_words": int(step.get("min_words") or 0), "max_words": int(step.get("max_words") or 0),
                              "json_keys": [str(k) for k in step.get("json_keys") or []],
                              "must_mention": findable(step, request, fill),
                              "needs_sources": bool(step.get("needs_sources") or step.get("web"))}
    if len(nodes) > 400:
        problems.append(f"the plan expands to {len(nodes)} steps; keep it under 400")
    job = {"name": slug(plan.get("name") or plan.get("goal") or "job"), "goal": str(plan.get("goal", "")),
           "constraints": [str(c) for c in plan.get("constraints") or []] + ["Say only what your sources show. Do not guess."],
           "done_when": [str(d) for d in plan.get("done_when") or []] or ["every step's output passes its check"],
           "join": "settled", "planned_by": "foreman", "request": request,
           "folders": [{k: v for k, v in f.items() if not k.startswith("_")} for f in folders],
           "budget": {"max_attempts": 3, "max_minutes": 600, "max_turns": 24, "max_tokens_per_turn": 6000},
           "nodes": nodes}
    if any_web:
        job["net"] = {"allow": ["*"]}
    if any(step.get("computer") for step in steps):
        # The foreman only ever gets the sandbox desktop's browser. Driving this real PC is for jobs
        # Claude or the user write on purpose (job.json "computer": {"where": "real-pc", ...}).
        job["computer"] = {"where": "sandbox", "tools": ["browser"], "minutes": 10}
    if not problems and nodes:
        loaded = {**job, "nodes": [dict(n) for n in nodes]}
        problems += hive.validate(loaded, HERE)
    if problems:
        raise ValueError("\n".join(f"- {p}" for p in problems))
    return job, specs


def describe(plan, job):
    """The plan in plain words, for the user to read before pressing Run."""
    lines = [plan.get("understanding", "").strip(), ""]
    if plan.get("questions"):
        lines += ["Questions (answer them and plan again, or run it as planned):"] + [f"  ? {q}" for q in plan["questions"]] + [""]
    for folder in job["folders"]:
        lines.append(f"Folder on this PC: {folder['path']}  -> workers may " +
                     ("CHANGE files here (originals are kept; one command undoes it)" if folder["access"] == "write" else "read it, not change it"))
    if job.get("net"):
        lines.append("Web: workers may search the web and read pages.")
    if job.get("computer"):
        lines.append("Computer: workers may drive the browser on the sandbox desktop (not this PC's own desktop).")
    lines += ["", f"{len(job['nodes'])} step(s):"]
    groups = {}
    for node in job["nodes"]:
        groups.setdefault(re.sub(r"-\d{3}$", "", node["id"]), []).append(node)
    for name, nodes in groups.items():
        first = nodes[0]
        count = f" x{len(nodes)}" if len(nodes) > 1 else ""
        after = f" (after {', '.join(sorted({re.sub(r'-\d{3}$', '', n) for n in first['needs']}))})" if first["needs"] else ""
        lines.append(f"  {name}{count}{after}: {first['prompt'].split(chr(10))[0][:240]}")
        if first.get("review"):
            lines.append(f"      reviewed by a second model: {first['review'][:160]}")
    return "\n".join(lines)


def browser_ready():
    """Whether web steps get a real browser: there is one on this PC, and it has not been switched off
    (search.json "browser": false)."""
    try:
        with open(os.path.join(HERE, "search.json"), encoding="utf-8") as handle:
            if json.load(handle).get("browser") is False:
                return False
    except (OSError, ValueError, AttributeError):
        pass
    try:
        return bool(hive.browser_program())
    except Exception:
        return False


def web_note():
    """What the planner must know to plan web steps that find something: how far the search on this PC reaches,
    and how to split web work. (Each worker is also given a guide to using the web well: hive.WEB_GUIDE.)"""
    try:
        with open(os.path.join(HERE, "search.json"), encoding="utf-8") as handle:
            key = bool((json.load(handle).get("brave_key") or "").strip())
    except (OSError, ValueError, AttributeError):
        key = False
    return ("\n\nPlanning web steps: give each web step ONE question or ONE source to cover, not a whole subject, and put the "
            "search words or the site's address in its instructions when the user gave any. " +
            ("Workers can search the whole web." if key else
             "On this PC the workers' search covers Wikipedia only (no search key is set up). They can still read any page whose "
             "address they are given, so name the sites to read, by address, wherever you can; a step told only to \"search the web\" "
             "will find little.") +
            (" Each web worker also has a real browser of its own, with none of the user's sign-ins: it can use a site's own search "
             "box, click through pages, and read pages that only show their text with scripts. It cannot sign in anywhere."
             if browser_ready() else "") +
            " Reading pages is quick; a \"computer\" step is slow, so use one only for " +
            ("something the workers' own browser cannot do." if browser_ready() else "a page that needs clicking or a form."))


def plan(request, answers="", on_delta=None, rounds=3, history="", planner=None, brief=None, rules="", vet=None):
    """Ask the planner model for a plan and keep at it until the plan is valid. `history` is the conversation
    so far, in plain text, so a follow-up is understood. Returns a dict:
    {"ok", "plan", "job", "specs", "text" (plain-words summary), "rounds", "error"}, or {"ok", "answer"} when
    the message could be answered from the conversation without new work.

    `planner` is for planning with a bigger model than the swarm's own (the panel's "Who makes the plan"):
    {"url", "label", "model" (its name on that server), "slots" (agents the swarm will have), "vision"}.
    Without it the swarm's worker model plans, which needs a swarm to be up.

    Persistent mode (persist.py) plans one round at a time with the last three: `brief` is given to the model in
    place of "The user now says" (the job in the user's words, what earlier rounds did, the supervisor's order), `rules` is
    added to the standing instructions, and `vet(draft)` returns problems with a draft plan, which go back to the
    model to fix like any other. `request` stays the user's own words: it is what the job records as the request."""
    state = servers.read_state()
    if planner:
        role, state = planner, {"vision": planner.get("vision")}
    elif not state:
        return {"ok": False, "error": "No swarm is up. Start one first: the foreman uses its worker model to plan."}
    else:
        role = state["roles"]["worker"]
    user = (f"The conversation so far (oldest first):\n{history.strip()}\n\n" if history.strip() else "") + \
        (brief.strip() if brief else f"The user now says:\n{request.strip()}")
    if answers.strip():
        user += f"\n\nThe user's answers to your earlier questions:\n{answers.strip()}"
    user += f"\n\nThe team has {role['slots']} workers running at once. Today is {time.strftime('%Y-%m-%d')}."
    user += web_note()
    computer = ("\n- This swarm has a computer: a step with \"computer\": true can hand a task to an agent that drives a "
                "real web browser on a separate sandbox desktop (it can click through pages and fill in forms, on "
                "sites that need no login). It is slow (minutes per task) and only one runs at a time, so use it "
                "only where reading pages with \"web\" is not enough."
                if state.get("vision") else "")
    messages = [{"role": "system", "content": SYSTEM.replace("{COMPUTER}", computer) + (rules or "")},
                {"role": "user", "content": user}]
    error = ""
    for attempt in range(1, rounds + 1):
        try:
            message, _meta, _seconds = hive.chat(role["url"], messages, None, role.get("max_tokens", 7000), on_delta,
                                                 model=role.get("model_name", "hive"))
        except (hive.InfraError, hive.ToolError) as exc:
            return {"ok": False, "error": f"The planning model could not be reached: {exc}"}
        try:
            draft = find_json(message["content"])
            if vet:
                faults = vet(draft)
                if faults:
                    raise ValueError("\n".join(f"- {fault}" for fault in faults))
            if isinstance(draft.get("answer"), str) and draft["answer"].strip() and not draft.get("steps"):
                return {"ok": True, "answer": draft["answer"].strip(), "rounds": attempt, "planner": role["label"],
                        "open": [str(p) for p in draft.get("open") or [] if isinstance(p, str)]}
            job, specs = build_job(draft, request)
            return {"ok": True, "plan": draft, "job": job, "specs": specs, "text": describe(draft, job),
                    "rounds": attempt, "planner": role["label"]}
        except ValueError as exc:
            error = str(exc)
            messages += [{"role": "assistant", "content": message["content"][:6000]},
                         {"role": "user", "content": "That plan cannot be used. Fix exactly these problems and answer "
                                                     "with the full corrected JSON object only:\n" + error}]
    return {"ok": False, "error": f"The foreman could not produce a usable plan in {rounds} tries. Last problems:\n{error}"}


def save(result):
    """Write a planned job as a job folder. Returns the job's folder name."""
    name = f"{result['job']['name']}-{time.strftime('%m%d-%H%M')}"
    folder = os.path.join(JOBS, name)
    os.makedirs(os.path.join(folder, "checks", "specs"), exist_ok=True)
    os.makedirs(os.path.join(folder, "inputs"), exist_ok=True)
    shutil.copy2(os.path.join(HERE, "foreman_check.py"), os.path.join(folder, "checks", "generic_check.py"))
    for node_id, spec in result["specs"].items():
        with open(os.path.join(folder, "checks", "specs", f"{node_id}.json"), "w", encoding="utf-8") as handle:
            json.dump(spec, handle, indent=1)
    job = dict(result["job"], name=name)
    with open(os.path.join(folder, "job.json"), "w", encoding="utf-8") as handle:
        json.dump(job, handle, indent=1)
    with open(os.path.join(folder, "PLAN.txt"), "w", encoding="utf-8") as handle:
        handle.write(f"Request:\n{job['request']}\n\nPlanned by {result.get('planner', '?')} in {result['rounds']} round(s):\n\n"
                     f"{result['text']}\n")
    return name


DEBRIEF = """You are the foreman of a team of AI workers on the user's PC. The team has just finished a job for them. Write the reply they read first, the way a good colleague reports back after a long piece of work.

Shape of the reply (markdown):
1. Start with the answer to what the user asked, in one or two plain sentences. No "Here is", no greeting.
2. Then the result itself. If the finished product is short (under about 300 words), include it in full. If it is long, give the main findings as a short list or a table and name the file that holds the full version.
3. A short "What was done" list: two to four bullets on how the work was split and anything worth knowing.
4. If any step was not finished, a "Not finished" list saying which and why, plainly. If everything passed, leave this out.

Rules: use only the material below; never add a fact that is not in it. Plain words, short sentences. Use a heading for each part after the first. Under 350 words, unless you are including the full product."""


def end_products(jobdir, run_name="run"):
    """(job, state, [(step title, file name, text)]) for the finished steps nothing else builds on."""
    job = hive.load_job(jobdir)
    with open(os.path.join(jobdir, run_name, "state.json"), encoding="utf-8") as handle:
        state = json.load(handle)
    built_on = {need for node in job["nodes"] for need in node["needs"]}
    products = []
    for node in job["nodes"]:
        if node["id"] in built_on or state["nodes"].get(node["id"], {}).get("status") != "done":
            continue
        for output in node["outputs"]:
            try:
                with open(os.path.join(jobdir, run_name, "done", node["id"], output), "rb") as handle:
                    raw = handle.read(200_000)
            except OSError:
                continue
            if b"\x00" not in raw[:4000]:
                products.append((hive.node_title(node), output, raw.decode("utf-8", "replace")))
    return job, state, products


def debrief(jobdir, run_name="run", on_delta=None):
    """Write <run>\\RESPONSE.md: one reply to the user about a finished job. The words come from the swarm's
    worker model; the facts line at the end is added by this script. With no swarm up (or if the model
    fails) the reply is put together by script alone, so there is always a response."""
    jobdir = os.path.abspath(jobdir)
    job, state, products = end_products(jobdir, run_name)
    nodes = state["nodes"]
    counts = {}
    for entry in nodes.values():
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    total, done = len(nodes), counts.get("done", 0)
    titles = {node["id"]: hive.node_title(node) for node in job["nodes"]}
    unfinished = [(titles.get(n, n), e["status"], e.get("why", "")) for n, e in nodes.items() if e["status"] != "done"]
    tokens = sum(e["tokens"] for e in nodes.values())
    stamp = lambda text: time.mktime(time.strptime(text, "%Y-%m-%d %H:%M:%S"))
    whens = [stamp(a["when"]) for e in nodes.values() for a in e["attempts"] if a.get("when")]
    minutes = (max(whens) - stamp(state["runs"][0]["started"])) / 60 if whens and state.get("runs") else 0
    changed = hive.backup_index(os.path.join(jobdir, run_name))
    folder = os.path.join(jobdir, run_name, "done")
    facts = (f"{done} of {total} steps passed their check" +
             (f", {total - done} not finished" if total - done else "") +
             f" · {minutes:.0f} min" * bool(minutes >= 1) + f" · {tokens:,} local tokens" +
             (f" · {len(changed)} file(s) changed on this PC (undo: see Report)" if changed else "") +
             f" · files: `{folder}`")

    room, material = 22_000, []
    for title, name, text in products[:12]:
        piece = text[:min(len(text), max(1500, room // max(1, min(len(products), 12))))]
        material.append(f"--- {name} (from the step: {title}) ---\n{piece}" +
                        (f"\n[... {len(text) - len(piece)} more characters in the file]" if len(piece) < len(text) else ""))
    if len(products) > 12:
        material.append(f"[{len(products) - 12} more finished files are in the folder]")
    request = job.get("request") or job.get("goal", "")
    user = (f"What the user asked for:\n{request}\n\nThe job's goal: {job.get('goal', '')}\n\n"
            f"Steps: {total} in all, {done} passed.\n" +
            ("Not finished:\n" + "\n".join(f"- {t}: {s} ({w})" for t, s, w in unfinished[:20]) + "\n" if unfinished else "") +
            ("\nFiles on the user's PC that were changed:\n" + "\n".join(f"- {e['file']}" for e in changed[:30]) + "\n" if changed else "") +
            "\nWhat the team produced:\n\n" + ("\n\n".join(material) or "(nothing was finished)"))
    text, writer = "", "put together by script (no model was available)"
    swarm = servers.read_state()
    if swarm and products:
        try:
            role = swarm["roles"]["worker"]
            message, _meta, _seconds = hive.chat(role["url"], [{"role": "system", "content": DEBRIEF},
                                                              {"role": "user", "content": user}], None, 2500, on_delta)
            text = (message.get("content") or "").strip()
            writer = f"written by {role['label']} from the team's finished work"
        except (hive.InfraError, hive.ToolError, KeyError):
            text = ""
    if not text:      # the fallback: plain, complete, no model
        text = (f"**{done} of {total} steps finished.**" if products else "**Nothing was finished.**") + "\n\n"
        for title, name, body in products[:6]:
            text += f"## {name}\n\n{body[:3000].strip()}\n\n"
        if unfinished:
            text += "## Not finished\n\n" + "\n".join(f"- {t}: {s} ({w})" for t, s, w in unfinished[:20]) + "\n"
    text = f"{text.strip()}\n\n---\n{facts}\n\n*Response {writer}.*\n"
    with open(os.path.join(jobdir, run_name, "RESPONSE.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return text


def main(argv):
    if argv[:1] == ["debrief"] and len(argv) > 1:
        sys.stdout.reconfigure(encoding="utf-8")
        print(debrief(argv[1]))
        return 0
    run = "--run" in argv
    words = [a for a in argv if a != "--run"]
    if not words:
        print(__doc__)
        return 2
    result = plan(" ".join(words))
    if not result["ok"]:
        print(result["error"])
        return 1
    name = save(result)
    print(result["text"])
    print(f"\nSaved as jobs\\{name} (planned by {result['planner']}, {result['rounds']} round(s)).")
    if run:
        return hive.main(["run", os.path.join(JOBS, name)])
    print(f"Run it:  python -I {os.path.join(HERE, 'hive.py')} run {os.path.join(JOBS, name)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
