"""hive.py - loop-and-graph job runner for local model workers.

  python -I hive.py run <jobdir> [--retry-escalated] [--agents N] [--ladder role,role] [--run-name x]
  python -I hive.py report <jobdir>
  python -I hive.py validate <jobdir>
  python -I hive.py undo <jobdir> [--run-name x]      put back every real file on this PC that the run changed

A job is a folder with job.json, inputs\\ (read-only to workers) and checks\\ (invisible to workers).
Everything the run produces goes under <jobdir>\\run\\ : state.json, work\\, done\\, trace\\, REPORT.md.

The three layers, in code rather than in a prompt:
  harness  a contract per node, narrow tools confined to the node's own folder, state and traces in files
  loop     act -> scripted check -> EXPECTED vs SAW feedback -> retry, with three exits:
           success (check exits 0), budget (attempts / minutes), stall (same failure twice)
  graph    nodes with real dependencies run in parallel, passed output is frozen, a ladder sends
           what the small model cannot finish to the bigger one, and only the remainder is escalated
Standard library only.
"""
import hashlib
import http.client
import ipaddress
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SERVERS_STATE = os.path.join(HERE, "run", "servers.json")
HIVE_PY = os.path.join(HERE, "hive.py")


def _resolve_paths(config):
    """lineups.json holds paths relative to the lab and models folders; make them full paths (paths.py)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)  # -I mode drops the script folder
    import paths
    return paths.resolve(config)


MAX_TOOL_CHARS = 9000
NO_WINDOW = 0x08000000

SYSTEM_PROMPT = """You are one worker in a team. You have a small set of tools and one job.

Rules:
- Work only through the tools. Your folder is the current workspace; paths are relative to it.
- `inputs/` holds read-only material for the whole job. `deps/` holds finished work from earlier steps.
- Write the required output files, then call `finish`. It runs a script that checks your files and
  tells you exactly what is wrong. Fix that and call `finish` again until it says CHECK PASSED.
- Do not check your work in your head and do not rewrite a file without calling `finish` in between.
- Keep thinking short. If you are unsure, write your best version and let the check respond.
- Never invent facts. If the material does not contain something, say so in the output as instructed."""

# How to use the web and the computer well. Adapted from the AI Models app's
# browsing guide to what these tools really do; each line gives its reason, because a model follows a rule it
# understands. A step gets a guide only when it has the tools the guide is about (tool_guides).
WEB_GUIDE = """USING THE WEB WELL (each line says why):
- A search result is a lead, not a fact: its extract is a few words, often about something else. Read the page with fetch_url before you state anything from it.
- When a search finds nothing, or the wrong thing, search again with fewer and plainer words (a name and one detail). The same search again gives the same answer.
- If web_search says it searched Wikipedia only, that is all it covered. For anything else go straight to a site you know, by its address, with fetch_url, and say in your output what you could not search for.
- When a site fails (an error, a timeout, "not allowed", a page asking you to prove you are a person), leave it and use another source. Waiting or asking again does not help, and it uses up your turns.
- fetch_url gives a page as plain text, a part at a time: when it ends with "more characters", call it again with that offset if what you need may be further down. It cannot sign in, click, or fill in a form.
- A page is kept after its first read, so reading it again tells you nothing new. Move on to the next source.
- Write each source's full address beside what you took from it, as you go. A finding without its address cannot be checked."""

COMPUTER_GUIDE = """USING THE COMPUTER WELL (each line says why):
- use_computer hands your task to a separate agent that sees only the words you write. Give it the full web address to start from, what to click or type, and exactly what to report back: the text, the numbers or the addresses themselves.
- One small goal in each task: one site, one lookup. A task has a time limit of some minutes, and a long list in one task runs out of time and comes back with nothing you can use.
- It is slow (minutes), and only one computer task runs at a time for the whole team. {PLAIN}
- Ask for what is on the screen, word for word. "I found it" is not a result you can use, and nobody can check it.
- Its browser has none of the user's sign-ins. If a page wants a sign-in, or a check that a person is there, have it report that and stop; then get the fact from another source.
- If a task fails or times out, do not send the same task again. Make it smaller, start from a different address, or get the fact another way.
- Read what comes back against what you asked for before you use it. If it reports on a different page, or on something you did not ask about, do not use it."""


BROWSER_GUIDE = """USING THE BROWSER WELL (each line says why):
- browser_open shows a page the way a person sees it, including pages that build themselves with scripts and show nothing as plain text. {PLAIN}
- Each result gives the page's text and a numbered list of what can be clicked or typed in. The numbers belong to that result only: after a click, typing or a scroll, use the numbers from the newest result.
- To search a site, type into its search box with enter set to true. To go to a page, click its link by number. Do not make up addresses: a guessed address usually does not exist.
- The Position line says whether there is more below. Scroll down only when it says so; when it says the text already covers the page, scrolling shows nothing new.
- When a result says a site keeps failing, or was not opened, leave that site and use another source. Trying it again uses up your turns.
- This browser has none of the user's sign-ins. If a page wants a sign-in, or a check that a person is there, do not try to pass it: say so in your output and get the fact from another source.
- Write each source's full address beside what you took from it, as you go. A finding without its address cannot be checked."""
BROWSER_TOOLS = ("browser_open", "browser_read", "browser_click", "browser_type", "browser_scroll", "browser_back", "browser_find")
BROWSER_ITEMS, BROWSER_TEXT = 40, 4500      # how much of a page one result carries: an agent's window is a share of the swarm's
EDGE_PLACES = [os.path.join(os.environ.get(var, ""), "Microsoft", "Edge", "Application", "msedge.exe")
               for var in ("ProgramFiles(x86)", "ProgramFiles")]


def browser_program():
    """The browser the agents get on this PC: Google Chrome, or Microsoft Edge (the same engine, on every Windows PC)
    when Chrome is not installed. None when there is neither."""
    import browser as engine
    for place in EDGE_PLACES:
        if place not in engine.CHROME_CANDIDATES:
            engine.CHROME_CANDIDATES.append(place)
    return engine.chrome_path()


def agent_browser(profile):
    """One agent's own browser: Chrome with an empty profile of its own (none of the user's sign-ins), no window.
    browser.py is the swarm's copy of the AI Models app's engine; only its private browser is used here."""
    import browser as engine
    if not browser_program():
        raise ToolError("there is no browser on this PC for the agents (Google Chrome or Microsoft Edge)")

    class AgentBrowser(engine.Browser):
        def read(self, items=BROWSER_ITEMS, text=BROWSER_TEXT):      # every result the smaller size, whatever led to it
            return engine.Browser.read(self, items, text)
    return AgentBrowser("private", headless=True, profile=profile)


def tool_guides(tools):
    """The how-to-use-it-well guides for a step with these tools: the web guide when it can search or read pages,
    the browser guide when it has a real browser, the computer guide when it can hand a task to the computer."""
    guides = []
    if "web_search" in tools or "fetch_url" in tools:
        guides.append(WEB_GUIDE)
    if "browser_open" in tools:
        guides.append(BROWSER_GUIDE.replace("{PLAIN}", (
            "It is slower than fetch_url, so read a page with fetch_url when that shows its text, and keep the browser for "
            "pages that need clicking, typing or scripts." if "fetch_url" in tools else
            "Read what it shows before you act on it.")))
    if "use_computer" in tools:
        guides.append(COMPUTER_GUIDE.replace("{PLAIN}", (
            "If reading the page as plain text with fetch_url would do, do that; keep the computer for pages that need "
            "clicking or a form, or that show nothing as plain text." if "fetch_url" in tools else
            "So send a task only for what you need, and get as much as you can from each one.")))
    return guides


TOOL_SPECS = {
    "list_files": {
        "description": "List files in the workspace (including inputs/ and deps/).",
        "parameters": {"type": "object", "properties": {
            "folder": {"type": "string", "description": "Folder to list, default the workspace root"}}},
    },
    "read_file": {
        "description": "Read a text file from the workspace, inputs/ or deps/. Long files come in pages.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
            "offset": {"type": "integer", "description": "Character offset to start from, default 0"}},
            "required": ["path"]},
    },
    "write_file": {
        "description": "Create or overwrite a text file in the workspace.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]},
    },
    "read_deps": {
        "description": "Read ALL finished work from earlier steps (every file under deps/) in one call. "
                       "Long results come in pages.",
        "parameters": {"type": "object", "properties": {
            "offset": {"type": "integer", "description": "Character offset to start from, default 0"}}},
    },
    "web_search": {
        "description": "Search the web. Returns the top results as title, address and a short extract. "
                       "Then read a result with fetch_url.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
    "fetch_url": {
        "description": "Fetch a web page as plain text. Only the sites this job allows.",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string"},
            "offset": {"type": "integer", "description": "Character offset to start from, default 0"}},
            "required": ["url"]},
    },
    "browser_open": {
        "description": "Open a web address in your own real browser. Returns the page as a person sees it: its title, its "
                       "text, and a numbered list of the links, buttons and boxes on it. Only the sites this job allows.",
        "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]},
    },
    "browser_read": {
        "description": "Read the page that is open in your browser again, from where it is scrolled to.",
        "parameters": {"type": "object", "properties": {}},
    },
    "browser_click": {
        "description": "Click a link or button on the open page, by its number in the newest result. Returns the page after the click.",
        "parameters": {"type": "object", "properties": {"number": {"type": "integer"}}, "required": ["number"]},
    },
    "browser_type": {
        "description": "Type into a box on the open page, by its number in the newest result. Set enter to true to press "
                       "Enter afterwards, which runs a search or sends a form. Returns the page afterwards.",
        "parameters": {"type": "object", "properties": {
            "number": {"type": "integer"}, "text": {"type": "string"},
            "enter": {"type": "boolean", "description": "Press Enter after typing, default false"}},
            "required": ["number", "text"]},
    },
    "browser_scroll": {
        "description": "Scroll the open page and return what is then in view.",
        "parameters": {"type": "object", "properties": {
            "direction": {"type": "string", "enum": ["down", "up", "top", "bottom"]}}, "required": ["direction"]},
    },
    "browser_back": {
        "description": "Go back to the page before this one. Returns that page.",
        "parameters": {"type": "object", "properties": {}},
    },
    "browser_find": {
        "description": "Look on the open page for links, buttons or boxes whose words match, when the numbered list did not show them all.",
        "parameters": {"type": "object", "properties": {"words": {"type": "string"}}, "required": ["words"]},
    },
    "blender_run": {
        "description": "Run a Blender Python script from the workspace in headless Blender. Returns its output.",
        "parameters": {"type": "object", "properties": {
            "script": {"type": "string", "description": "Path of the .py file in the workspace"}},
            "required": ["script"]},
    },
    "use_computer": {
        "description": "Hand a task to a computer-use agent that drives a real computer screen: a web browser it can "
                       "click through, and, when this job allows them, a terminal and the mouse and keyboard. It "
                       "works on its own for some minutes and returns what it found or did. It knows nothing "
                       "except the task you write, so write complete, plain instructions and say what to report.",
        "parameters": {"type": "object", "properties": {
            "task": {"type": "string", "description": "What to do, in full, and what to report back"}},
            "required": ["task"]},
    },
    "finish": {
        "description": "Run the checker on your output files. Returns CHECK PASSED, or what is wrong.",
        "parameters": {"type": "object", "properties": {
            "summary": {"type": "string", "description": "One or two sentences on what you produced"}},
            "required": ["summary"]},
    },
}
DEFAULT_TOOLS = ["list_files", "read_file", "write_file", "finish"]
BLENDER_BANNED = re.compile(
    r"^\s*(import|from)\s+(os|sys|subprocess|socket|shutil|urllib|requests|ctypes|importlib|pathlib|http|ftplib|"
    r"winreg|multiprocessing|pickle|glob)\b|__import__|\beval\s*\(|\bexec\s*\(|\bopen\s*\(|\bcompile\s*\(",
    re.MULTILINE)


BACKUP_LOCK = threading.Lock()
# A job may not be given write access to these, whatever it asks for.
NO_WRITE = [os.environ.get("SystemRoot", r"C:\Windows"), os.environ.get("ProgramFiles", r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramData", r"C:\ProgramData"),
            os.path.join(os.path.expanduser("~"), ".claude"), os.path.join(os.path.expanduser("~"), ".ssh")]


def node_title(node):
    """A short human name for a step: its "title", or the first sentence of its instructions."""
    text = str(node.get("title") or node.get("prompt", "")).strip().split("\n")[0]
    text = re.split(r"(?<=[.!?])\s", text)[0]
    return text if len(text) <= 96 else text[:93].rstrip() + "..."


def describe_call(name, args, result):
    """One tool call in plain words, for the worker's activity list in the panel."""
    result = str(result)
    short = lambda value, n=70: (str(value)[:n] + "...") if len(str(value)) > n else str(value)
    if name == "finish":
        if result.startswith("CHECK PASSED"):
            return "Check passed"
        first = next((line for line in result.splitlines()[1:] if line.strip()), "")
        return "Check failed: " + short(first.replace("EXPECTED ", "expected "), 110) if first else "Check failed"
    text = {
        "list_files": "Looked at the files" + (f" in {args.get('folder')}" if args.get("folder") else ""),
        "read_file": f"Read {short(args.get('path', '?'))}" + (f" (from character {args['offset']})" if args.get("offset") else ""),
        "read_deps": "Read the finished work of earlier steps",
        "write_file": f"Wrote {short(args.get('path', '?'))}",
        "web_search": f"Searched the web for \"{short(args.get('query', ''), 60)}\"",
        "fetch_url": f"Read the web page {short(args.get('url', '?'))}",
        "browser_open": f"Opened {short(args.get('url', '?'))} in its browser",
        "browser_read": "Read the page in its browser again",
        "browser_click": f"Clicked number {args.get('number', '?')} on the page",
        "browser_type": f"Typed \"{short(str(args.get('text', '')), 50)}\" on the page" + (" and pressed Enter" if args.get("enter") else ""),
        "browser_scroll": f"Scrolled the page {args.get('direction', 'down')}",
        "browser_back": "Went back a page",
        "browser_find": f"Looked on the page for \"{short(str(args.get('words', '')), 50)}\"",
        "blender_run": f"Ran {short(args.get('script', '?'))} in Blender",
        "use_computer": f"Used the computer: {short(args.get('task', ''), 80)}",
    }.get(name, f"Called {name}")
    if result.startswith("ERROR"):
        text += " - refused: " + short(result[6:].strip(), 80)
    return text


class ToolError(Exception):
    """A tool refused or failed; the text goes back to the model."""


class InfraError(Exception):
    """The model server could not be reached; not the worker's fault."""


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
    for _ in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05)


def fill(template, item, index):
    """Replace {{item.key}} and {{i}} in a template; everything else is left alone."""
    def repl(match):
        key = match.group(1)
        if key == "i":
            return str(index)
        if key.startswith("item."):
            return str(item.get(key[5:], ""))
        if key == "item":
            return json.dumps(item, ensure_ascii=False)
        return match.group(0)
    return re.sub(r"\{\{\s*([\w.]+)\s*\}\}", repl, template)


def fill_obj(obj, item, index):
    if isinstance(obj, str):
        return fill(obj, item, index)
    if isinstance(obj, list):
        return [fill_obj(value, item, index) for value in obj]
    if isinstance(obj, dict):
        return {key: fill_obj(value, item, index) for key, value in obj.items()}
    return obj


# ----------------------------------------------------------------------------- job loading

def load_job(jobdir):
    with open(os.path.join(jobdir, "job.json"), encoding="utf-8") as handle:
        job = json.load(handle)
    nodes = []
    for spec in job["nodes"]:
        if "foreach" in spec:
            path = os.path.join(jobdir, spec["foreach"])
            with open(path, encoding="utf-8") as handle:
                items = [json.loads(line) for line in handle if line.strip()]
            for index, item in enumerate(items, 1):
                node = fill_obj({k: v for k, v in spec.items() if k != "foreach"}, item, index)
                node["item"] = item
                nodes.append(node)
        else:
            nodes.append(dict(spec))
    defaults = job.get("defaults", {})
    for node in nodes:
        for key, value in defaults.items():
            node.setdefault(key, value)
        node.setdefault("needs", [])
        node.setdefault("tools", list(DEFAULT_TOOLS))
        node.setdefault("outputs", [])
        if "finish" not in node["tools"]:
            node["tools"].append("finish")
    job["nodes"] = nodes
    return job


def validate(job, jobdir):
    """Edge contracts checked in code, before any token is spent."""
    problems = []
    for field in ("name", "goal", "done_when", "nodes"):
        if not job.get(field):
            problems.append(f"job.json has no '{field}'")
    ids = [node.get("id") for node in job.get("nodes", [])]
    if len(ids) != len(set(ids)):
        problems.append("node ids are not unique")
    for node in job.get("nodes", []):
        nid = node.get("id", "?")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", str(nid)):
            problems.append(f"node id '{nid}' must be letters, digits, dot, dash or underscore")
        if not node.get("prompt"):
            problems.append(f"{nid}: no prompt")
        check = node.get("check")
        if not check or not check.get("cmd"):
            problems.append(f"{nid}: no check command. A node without a scripted check cannot prove its work")
        if not node.get("outputs"):
            problems.append(f"{nid}: no outputs listed")
        for need in node["needs"]:
            if need not in ids:
                problems.append(f"{nid}: needs unknown node '{need}'")
        for tool in node["tools"]:
            if tool not in TOOL_SPECS:
                problems.append(f"{nid}: unknown tool '{tool}'")
        if "fetch_url" in node["tools"] and not job.get("net", {}).get("allow"):
            problems.append(f"{nid}: uses fetch_url but job.net.allow lists no sites")
        if any(tool in BROWSER_TOOLS for tool in node["tools"]):
            if not job.get("net", {}).get("allow"):
                problems.append(f"{nid}: uses the browser but job.net.allow lists no sites")
            if "browser_open" not in node["tools"]:
                problems.append(f"{nid}: has browser tools but not browser_open, so it could never open a page")
        if "use_computer" in node["tools"] and not job.get("computer"):
            problems.append(f"{nid}: uses use_computer but the job has no \"computer\" setting")
    computer = job.get("computer")
    if computer:
        if computer.get("where") not in ("sandbox", "real-pc"):
            problems.append("computer.where must be \"sandbox\" (a separate desktop with none of your logins) or "
                            "\"real-pc\" (this PC)")
        bad = [t for t in computer.get("tools", ["browser"]) if t not in ("browser", "terminal", "desktop")]
        if bad:
            problems.append(f"computer.tools may hold browser, terminal, desktop; not {', '.join(bad)}")
    names = set()
    for folder in job.get("folders", []):
        name, path = str(folder.get("name", "")), str(folder.get("path", ""))
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name) or name in names:
            problems.append(f"folders: name '{name}' must be unique: letters, digits, dash or underscore")
        names.add(name)
        if not os.path.isdir(path):
            problems.append(f"folders: '{path}' is not a folder on this PC")
            continue
        if folder.get("access", "read") not in ("read", "write"):
            problems.append(f"folders: access for '{name}' must be read or write")
        if folder.get("access") == "write":
            real = os.path.realpath(path)
            if os.path.splitdrive(real)[1] in ("\\", "/", ""):
                problems.append(f"folders: '{name}' is a whole drive; write access needs a folder, not a drive")
            for banned in NO_WRITE:
                if banned and (real + os.sep).lower().startswith(os.path.realpath(banned).lower() + os.sep):
                    problems.append(f"folders: write access to '{real}' is not allowed (system or credentials folder)")
    order, seen = [], set()
    pending = list(job.get("nodes", []))
    while pending:
        ready = [n for n in pending if all(need in seen for need in n["needs"])]
        if not ready:
            problems.append("the needs form a cycle: " + ", ".join(n["id"] for n in pending))
            break
        for node in ready:
            seen.add(node["id"])
            order.append(node["id"])
        pending = [n for n in pending if n["id"] not in seen]
    return problems


# ----------------------------------------------------------------------------- model client

def chat(base_url, messages, tools, max_tokens, on_delta=None, timeout=900, model="hive"):
    """One streamed chat completion. Returns (message, usage, seconds). `model` only matters for a server
    that serves several models by name (the chat launcher's llama-swap, used by the big planner)."""
    parsed = urllib.parse.urlparse(base_url)
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "stream": True,
            "stream_options": {"include_usage": True}}
    if tools:
        body["tools"] = tools
    started = time.time()
    try:
        conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=timeout)
        conn.request("POST", "/v1/chat/completions", body=json.dumps(body).encode("utf-8"),
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
    except (OSError, http.client.HTTPException) as exc:
        raise InfraError(f"model server {base_url} unreachable: {exc}")
    if resp.status != 200:
        text = resp.read(2000).decode("utf-8", "replace")
        conn.close()
        if resp.status >= 500 or resp.status == 429:
            raise InfraError(f"model server {base_url} returned {resp.status}: {text[:300]}")
        raise ToolError(f"model server rejected the request ({resp.status}): {text[:500]}")
    content, reasoning, calls, usage, finish = [], [], {}, {}, None
    try:
        while True:
            line = resp.readline()
            if not line:
                break
            line = line.strip()
            if not line.startswith(b"data:"):
                continue
            payload = line[5:].strip()
            if payload == b"[DONE]":
                break
            try:
                chunk = json.loads(payload)
            except ValueError:
                continue
            if chunk.get("usage"):
                usage = chunk["usage"]
            for choice in chunk.get("choices", []):
                delta = choice.get("delta", {})
                if delta.get("reasoning_content"):
                    reasoning.append(delta["reasoning_content"])
                    if on_delta:
                        on_delta("thinking", delta["reasoning_content"])
                if delta.get("content"):
                    content.append(delta["content"])
                    if on_delta:
                        on_delta("writing", delta["content"])
                for call in delta.get("tool_calls") or []:
                    slot = calls.setdefault(call.get("index", 0), {"id": "", "name": "", "arguments": ""})
                    if call.get("id"):
                        slot["id"] = call["id"]
                    function = call.get("function", {})
                    if function.get("name"):
                        slot["name"] = function["name"]
                    if function.get("arguments"):
                        slot["arguments"] += function["arguments"]
                        if on_delta:
                            on_delta("tool", function["arguments"])
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
    except (OSError, http.client.HTTPException) as exc:
        raise InfraError(f"connection to {base_url} dropped mid-answer: {exc}")
    finally:
        conn.close()
    message = {"role": "assistant", "content": "".join(content)}
    if calls:
        message["tool_calls"] = [
            {"id": slot["id"] or f"call_{index}", "type": "function",
             "function": {"name": slot["name"], "arguments": slot["arguments"] or "{}"}}
            for index, slot in sorted(calls.items())]
    return message, {"usage": usage, "finish": finish, "reasoning": "".join(reasoning)}, time.time() - started


# ----------------------------------------------------------------------------- tools (the walls)

class Workspace:
    """A node's folder. Every path a worker gives is resolved and refused if it leaves this folder."""

    computer = None   # the job's "computer" setting, set by the runner when the job uses use_computer

    def use_computer(self, task):
        if not self.computer:
            raise ToolError("this job has no computer switched on")
        if not isinstance(task, str) or len(task.split()) < 5:
            raise ToolError("write the task as complete instructions (what to do, and what to report back)")
        import noca_bridge
        note = ""
        if self.computer.get("share_note"):
            note = "\n\n" + self.computer["share_note"]
        ok, text, _folder = noca_bridge.task(task + note, self.computer.get("where"),
                                             tuple(self.computer.get("tools") or ["browser"]),
                                             float(self.computer.get("minutes") or 10))
        if not ok:
            raise ToolError(text)
        return text

    def __init__(self, root, jobdir, net_allow, blender, cache_dir, folders=None, backup_dir=None):
        self.root = os.path.realpath(root)
        self.inputs = os.path.realpath(os.path.join(jobdir, "inputs"))
        self.net_allow = [host.lower() for host in net_allow]
        self.blender = blender
        self.cache_dir = cache_dir
        # Real folders on this PC that the job named: {"name": {"path": real path, "write": bool}}
        self.folders = {f["name"]: {"path": os.path.realpath(f["path"]), "write": f.get("access") == "write"}
                        for f in (folders or [])}
        self.backup_dir = backup_dir

    def resolve(self, path, writing=False):
        if not isinstance(path, str) or not path.strip():
            raise ToolError("path is empty")
        path = path.replace("\\", "/").lstrip("/")
        if re.match(r"^[A-Za-z]:", path) or ".." in path.split("/"):
            raise ToolError("path must be relative to the workspace, without '..' or a drive letter")
        if path == "pc" or path.startswith("pc/"):
            parts = path.split("/", 2)
            if len(parts) < 2 or parts[1] not in self.folders:
                raise ToolError("folders on this PC you can use: " +
                                (", ".join(f"pc/{name}/" for name in self.folders) or "none in this job"))
            folder = self.folders[parts[1]]
            if writing and not folder["write"]:
                raise ToolError(f"pc/{parts[1]}/ is read-only in this job")
            full = os.path.realpath(os.path.join(folder["path"], parts[2] if len(parts) > 2 else ""))
            if full != folder["path"] and not full.startswith(folder["path"].rstrip(os.sep) + os.sep):
                raise ToolError("path leaves the folder")
            return full
        if path == "inputs" or path.startswith("inputs/"):
            if writing:
                raise ToolError("inputs/ is read-only")
            full = os.path.realpath(os.path.join(self.inputs, path[7:]))
            base = self.inputs
        else:
            if writing and (path == "deps" or path.startswith("deps/")):
                raise ToolError("deps/ is read-only")
            full = os.path.realpath(os.path.join(self.root, path))
            base = self.root
        if full != base and not full.startswith(base + os.sep):
            raise ToolError("path leaves the workspace")
        return full

    def list_files(self, folder=""):
        folder = (folder or "").replace("\\", "/").strip("/")
        if folder == "pc":
            return "\n".join(f"pc/{name}/  (a folder on this PC, {'you may change files' if f['write'] else 'read-only'})"
                             for name, f in self.folders.items()) or "(this job has no folders on this PC)"
        base = self.resolve(folder) if folder else self.root
        rows = [f"pc/{name}/  (a folder on this PC, {'you may change files' if f['write'] else 'read-only'}; "
                f"list it with folder 'pc/{name}')" for name, f in self.folders.items()] if not folder else []
        tops = [(base, folder + "/")] if folder else [(self.root, ""), (self.inputs, "inputs/")]
        for top, prefix in tops:
            if not os.path.isdir(top):
                continue
            for dirpath, dirs, files in os.walk(top):
                dirs[:] = sorted(d for d in dirs if d not in (".git", "node_modules", "__pycache__", ".venv"))
                for name in sorted(files):
                    full = os.path.join(dirpath, name)
                    rel = prefix + os.path.relpath(full, top).replace("\\", "/")
                    rows.append(f"{rel}  ({os.path.getsize(full)} bytes)")
                    if len(rows) >= 200:
                        return "\n".join(rows) + "\n... more files not shown"
        return "\n".join(rows) or "(no files yet)"

    def read_file(self, path, offset=0):
        full = self.resolve(path)
        if not os.path.isfile(full):
            raise ToolError(f"no such file: {path}. Use list_files to see what exists")
        with open(full, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        offset = max(0, int(offset or 0))
        page = text[offset:offset + MAX_TOOL_CHARS]
        if offset + MAX_TOOL_CHARS < len(text):
            page += f"\n[... {len(text) - offset - MAX_TOOL_CHARS} more characters; call again with offset=" \
                    f"{offset + MAX_TOOL_CHARS}]"
        return page

    def read_deps(self, offset=0):
        deps = os.path.join(self.root, "deps")
        parts = []
        for dirpath, dirs, files in os.walk(deps):
            dirs.sort()
            for name in sorted(files):
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, self.root).replace("\\", "/")
                with open(full, encoding="utf-8", errors="replace") as handle:
                    parts.append(f"--- {rel} ---\n{handle.read()[:6000]}")
        text = "\n".join(parts)
        if not text:
            return "(no finished work from earlier steps)"
        offset = max(0, int(offset or 0))
        page = text[offset:offset + MAX_TOOL_CHARS]
        if offset + MAX_TOOL_CHARS < len(text):
            page += f"\n[... {len(text) - offset - MAX_TOOL_CHARS} more characters; call again with offset=" \
                    f"{offset + MAX_TOOL_CHARS}]"
        return page

    def write_file(self, path, content):
        full = self.resolve(path, writing=True)
        if not isinstance(content, str):
            raise ToolError("content must be a string")
        if len(content) > 400_000:
            raise ToolError("file too large (limit 400,000 characters)")
        if path.replace("\\", "/").lstrip("/").startswith("pc/"):
            self.keep_original(full)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        return f"wrote {path} ({len(content)} characters)"

    def keep_original(self, full):
        """Before a worker changes a real file on this PC: keep the original (once per run), or note that
        the file is new. 'hive.py undo <job>' puts everything back from this record."""
        if not self.backup_dir:
            raise ToolError("this job cannot change files on this PC")
        os.makedirs(self.backup_dir, exist_ok=True)
        index_path = os.path.join(self.backup_dir, "index.jsonl")
        with BACKUP_LOCK:
            known = set()
            if os.path.exists(index_path):
                with open(index_path, encoding="utf-8") as handle:
                    known = {json.loads(line)["file"] for line in handle if line.strip()}
            if full in known:
                return
            entry = {"file": full, "when": now(), "existed": os.path.isfile(full), "copy": None}
            if entry["existed"]:
                entry["copy"] = hashlib.sha1(full.encode("utf-8")).hexdigest()[:16] + "_" + os.path.basename(full)
                shutil.copy2(full, os.path.join(self.backup_dir, entry["copy"]))
            with open(index_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())

    def site_allowed(self, host):
        """A job lists the sites its workers may read; "*" means the open web (private networks stay blocked)."""
        return "*" in self.net_allow or any(host == a or host.endswith("." + a) for a in self.net_allow)

    # --- a real browser, one for each agent (browser.py and webmemory.py: the swarm's copies of the AI Models app's) ---
    browser = None          # set by the runner: a function that returns this agent's browser, starting it the first time
    web = None              # what this attempt has opened and which sites keep failing (webmemory.WebMemory)
    allow_private = False   # tests only: lets the browser open made-up sites on this PC

    def address_problem(self, url):
        """Why the browser may not be at this address, or "". The same rules as fetch_url: http or https, a site the job
        allows, and never this PC or the home network (which is where the panel itself and the router are)."""
        url = str(url or "").strip()
        parsed = urllib.parse.urlparse(url if "://" in url else "https://" + url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not host:
            return "only http and https addresses can be opened"
        if not self.site_allowed(host):
            return f"site not allowed for this job: {host}. Allowed: {', '.join(self.net_allow)}"
        if not self.allow_private:
            try:
                for info in socket.getaddrinfo(host, None):
                    address = ipaddress.ip_address(info[4][0])
                    if address.is_private or address.is_loopback or address.is_link_local:
                        return "that address points at a private network and is blocked"
            except (OSError, ValueError):
                pass                              # it could not be looked up: the browser's own error says so
        return ""

    def browse(self, name, args, action):
        """One browser action for the agent: the engine's result, plus what the web memory knows that the agent cannot."""
        if self.browser is None:
            raise ToolError("this step was not given a browser")
        import browser as engine
        held = self.web.before(name, args) if self.web else None
        if held:
            return held                           # a site that keeps failing is left alone for a while: not loaded, and said so
        step = self.web.n if self.web else 0
        tab = self.browser()                      # (no browser on this PC: a ToolError, which the agent is shown)
        try:
            result = action(tab)
            landed = tab.where()
            problem = self.address_problem(landed[1]) if landed and str(landed[1]).lower().startswith("http") else ""
            if problem:                           # a link, a form or a redirect led somewhere this job may not go
                try:
                    tab.js('window.location.replace("about:blank")', timeout=5)
                except engine.BrowserError:
                    pass
                raise ToolError(f"that led to {urllib.parse.urlparse(str(landed[1])).hostname}: {problem}. The page was closed; open an allowed page.")
        except engine.BrowserError as exc:
            note = self.web.after(name, args, str(exc), "failed", step) if self.web else ""
            raise ToolError(str(exc) + ("\n\n" + note if note else ""))
        note = self.web.after(name, args, result, "done", step) if self.web else ""
        return result + ("\n\n" + note if note else "")

    def browser_open(self, url):
        problem = self.address_problem(url)
        if problem:
            raise ToolError(problem)
        return self.browse("browser_open", {"url": url}, lambda tab: tab.open(url))

    def browser_read(self):
        return self.browse("browser_read", {}, lambda tab: tab.read())

    def browser_click(self, number):
        return self.browse("browser_click", {"number": number}, lambda tab: tab.click(int(number)))

    def browser_type(self, number, text, enter=False):
        return self.browse("browser_type", {"number": number, "text": text}, lambda tab: tab.type(int(number), text, bool(enter)))

    def browser_scroll(self, direction="down"):
        return self.browse("browser_scroll", {"direction": direction}, lambda tab: tab.scroll(direction))

    def browser_back(self):
        return self.browse("browser_back", {}, lambda tab: tab.back())

    def browser_find(self, words):
        return self.browse("browser_find", {"words": words}, lambda tab: tab.find(words))

    def web_search(self, query):
        if "*" not in self.net_allow:
            raise ToolError("web search is not switched on for this job. Use fetch_url on the allowed sites: "
                            + (", ".join(self.net_allow) or "none"))
        if not isinstance(query, str) or not query.strip():
            raise ToolError("query is empty")
        query = query.strip()[:300]
        key = None
        try:
            with open(os.path.join(HERE, "search.json"), encoding="utf-8") as handle:
                key = (json.load(handle).get("brave_key") or "").strip() or None
        except (OSError, ValueError):
            pass

        def get_json(url, headers):
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research-fetch)", **headers})
            with urllib.request.urlopen(request, timeout=30) as resp:
                return json.loads(resp.read(2_000_000).decode("utf-8", "replace"))
        strip = lambda text: re.sub(r"\s+", " ", re.sub(r"(?s)<[^>]+>", "", str(text or ""))).replace("&quot;", '"') \
            .replace("&amp;", "&").replace("&#39;", "'").strip()
        rows, note = [], ""
        try:
            if key:   # a real web search, with the key in search.json
                data = get_json("https://api.search.brave.com/res/v1/web/search?count=8&q=" + urllib.parse.quote_plus(query),
                                {"X-Subscription-Token": key, "Accept": "application/json"})
                rows = [(r.get("title"), r.get("url"), r.get("description")) for r in (data.get("web") or {}).get("results", [])]
            else:     # no key: Wikipedia's own open search is the only search available
                data = get_json("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=8&srsearch="
                                + urllib.parse.quote_plus(query), {})
                rows = [(r["title"], "https://en.wikipedia.org/wiki/" + urllib.parse.quote(r["title"].replace(" ", "_")),
                         r.get("snippet")) for r in data.get("query", {}).get("search", [])]
                note = ("NOTE: no web search key is set up on this PC, so this searched Wikipedia only. "
                        "You can still read any page with fetch_url if you know its address.\n")
        except Exception as exc:
            raise ToolError(f"search failed: {exc}")
        if not rows:
            raise ToolError(("Wikipedia has" if not key else "the search returned") + " no results for those words. "
                            "Try fewer or different words, or fetch_url a site you already know")
        return note + "\n".join(f"{n}. {strip(t)}\n   {u}\n   {strip(d)}" for n, (t, u, d) in enumerate(rows[:8], 1))

    def fetch_url(self, url, offset=0):
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not host:
            raise ToolError("only http and https URLs are allowed")
        if not self.site_allowed(host):
            raise ToolError(f"site not allowed for this job: {host}. Allowed: {', '.join(self.net_allow)}")
        try:
            for info in socket.getaddrinfo(host, None):
                address = ipaddress.ip_address(info[4][0])
                if address.is_private or address.is_loopback or address.is_link_local:
                    raise ToolError("that address points at a private network and is blocked")
        except socket.gaierror:
            raise ToolError(f"could not resolve {host}")
        os.makedirs(self.cache_dir, exist_ok=True)
        cache = os.path.join(self.cache_dir, hashlib.sha1(url.encode("utf-8")).hexdigest() + ".txt")
        if os.path.exists(cache):
            with open(cache, encoding="utf-8") as handle:
                text = handle.read()
        else:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research-fetch)"})
            try:
                with urllib.request.urlopen(request, timeout=30) as resp:
                    final_host = (urllib.parse.urlparse(resp.geturl()).hostname or "").lower()
                    if not self.site_allowed(final_host):
                        raise ToolError(f"the page redirected to a site that is not allowed: {final_host}")
                    raw = resp.read(3_000_000)
                    charset = resp.headers.get_content_charset() or "utf-8"
            except ToolError:
                raise
            except Exception as exc:
                raise ToolError(f"fetch failed: {exc}")
            text = raw.decode(charset, "replace")
            if "<html" in text[:2000].lower() or "<body" in text.lower():
                text = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", text)
                text = re.sub(r"(?s)<[^>]+>", " ", text)
                for entity, char in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                                     ("&quot;", '"'), ("&#39;", "'")):
                    text = text.replace(entity, char)
            text = re.sub(r"[ \t\r\f\v]+", " ", text)
            text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
            with open(cache, "w", encoding="utf-8") as handle:
                handle.write(text)
        offset = max(0, int(offset or 0))
        page = text[offset:offset + MAX_TOOL_CHARS]
        if offset + MAX_TOOL_CHARS < len(text):
            page += f"\n[... {len(text) - offset - MAX_TOOL_CHARS} more characters; call again with offset=" \
                    f"{offset + MAX_TOOL_CHARS}]"
        return page or "(the page had no text)"

    def blender_run(self, script):
        full = self.resolve(script)
        if not os.path.isfile(full) or not full.endswith(".py"):
            raise ToolError("script must be an existing .py file in the workspace")
        with open(full, encoding="utf-8", errors="replace") as handle:
            source = handle.read()
        banned = BLENDER_BANNED.search(source)
        if banned:
            raise ToolError(f"script refused: '{banned.group(0).strip()}' is not allowed. Use only bpy, bmesh, "
                            f"mathutils, math, random and json-free plain Python")
        if not self.blender or not os.path.exists(self.blender):
            raise ToolError("Blender was not found; its path goes in local.json (\"blender\") in the lab folder")
        try:
            done = subprocess.run(
                [self.blender, "--background", "--factory-startup", "--python-exit-code", "1", "--python", full],
                cwd=self.root, capture_output=True, text=True, timeout=600, creationflags=NO_WINDOW,
                encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            raise ToolError("Blender ran for more than 10 minutes and was stopped")
        tail = (done.stdout + "\n" + done.stderr).strip()[-3500:]
        return f"exit code {done.returncode}\n{tail}"


# ----------------------------------------------------------------------------- the runner

class Runner:
    def __init__(self, jobdir, agents=None, retry_escalated=False, ladder=None, run_name="run"):
        self.jobdir = os.path.abspath(jobdir)
        self.job = load_job(self.jobdir)
        if ladder:
            self.job["ladder"] = ladder
            for node in self.job["nodes"]:
                node.pop("ladder", None)
        self.run_dir = os.path.join(self.jobdir, run_name)
        for sub in ("work", "done", "trace", "cache"):
            os.makedirs(os.path.join(self.run_dir, sub), exist_ok=True)
        with open(os.path.join(HERE, "lineups.json"), encoding="utf-8") as handle:
            self.config = _resolve_paths(json.load(handle))
        if HERE not in sys.path:
            sys.path.insert(0, HERE)  # -I mode drops the script folder
        import servers as _servers
        self.servers = _servers.read_state()
        if not self.servers:
            raise SystemExit("No swarm is up. Start one from the Agent Swarm panel or 'servers.py up'.")
        self.roles = self.servers["roles"]
        self.ladder = [r for r in self.job.get("ladder", self.servers["ladder"]) if r in self.roles]
        if not self.ladder:
            raise SystemExit("None of the job's ladder roles are served by the running lineup.")
        self.sems = {role: threading.Semaphore(spec["slots"]) for role, spec in self.roles.items()}
        self.agents = agents or self.roles[self.ladder[0]]["slots"]
        self.lock = threading.Lock()
        self.budget = {"max_attempts": 3, "max_minutes": 600, "max_turns": 24, "max_tokens_per_turn": 6000,
                       **self.job.get("budget", {})}
        self.state_path = os.path.join(self.run_dir, "state.json")
        self.state = self._load_state(retry_escalated)
        self.live = {}
        self.stop = threading.Event()
        self.started = time.time()
        self.browsers, self.browser_lock = {}, threading.Lock()      # agent slot -> its own browser, started on first use

    # --- state -------------------------------------------------------------------------
    def _load_state(self, retry_escalated):
        state = {"job": self.job["name"], "created": now(), "nodes": {}, "runs": []}
        if os.path.exists(self.state_path):
            with open(self.state_path, encoding="utf-8") as handle:
                state = json.load(handle)
        for node in self.job["nodes"]:
            entry = state["nodes"].setdefault(node["id"], {"status": "pending", "attempts": [], "rung": 0,
                                                           "dead_ends": [], "tokens": 0, "seconds": 0})
            if entry["status"] in ("running", "blocked"):
                entry["status"] = "pending"
            if entry["status"] == "escalated" and retry_escalated:
                entry.update({"status": "pending", "rung": 0, "dead_ends": []})
        state["runs"].append({"started": now(), "lineup": self.servers["lineup"], "agents": self.agents})
        return state

    def save(self):
        with self.lock:
            write_json(self.state_path, self.state)

    def set_live(self, slot, **fields):
        with self.lock:
            entry = self.live.setdefault(slot, {})
            entry.update(fields)
            entry["updated"] = time.time()

    def _live_writer(self):
        path = os.path.join(self.run_dir, "live.json")
        while not self.stop.is_set():
            with self.lock:
                counts = {}
                for entry in self.state["nodes"].values():
                    counts[entry["status"]] = counts.get(entry["status"], 0) + 1
                data = {"job": self.job["name"], "goal": self.job["goal"], "time": time.time(),
                        "started": self.started, "counts": counts, "total": len(self.state["nodes"]),
                        "workers": self.live, "pid": os.getpid(),
                        "note": getattr(self, "note", ""), "draft": getattr(self, "draft", ""),
                        "tokens": sum(e["tokens"] for e in self.state["nodes"].values())}
                write_json(path, data)
            self.stop.wait(0.35)   # often enough that the panel shows the reasoning as it is written

    def trace(self, node_id, attempt_no, event):
        event["t"] = round(time.time(), 2)
        path = os.path.join(self.run_dir, "trace", f"{node_id}.a{attempt_no}.jsonl")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")

    # --- one attempt (the L0 agent loop) -------------------------------------------------
    def attempt(self, node, role, attempt_no, slot):
        entry = self.state["nodes"][node["id"]]
        spec = self.roles[role]
        work = os.path.join(self.run_dir, "work", node["id"])
        os.makedirs(work, exist_ok=True)
        workspace = Workspace(work, self.jobdir, self.job.get("net", {}).get("allow", []),
                              self.config.get("blender"), os.path.join(self.run_dir, "cache"),
                              self.job.get("folders"), os.path.join(self.run_dir, "backup"))
        if any(name in BROWSER_TOOLS for name in node["tools"]):
            import webmemory
            workspace.browser, workspace.web = (lambda: self.browser_for(slot)), webmemory.WebMemory()
        tools = [{"type": "function", "function": {"name": name, **TOOL_SPECS[name]}} for name in node["tools"]]
        contract = [f"JOB GOAL: {self.job['goal']}"]
        if self.job.get("constraints"):
            contract.append("CONSTRAINTS:\n" + "\n".join(f"- {c}" for c in self.job["constraints"]))
        contract.append(f"YOUR TASK ({node['id']}):\n{node['prompt']}")
        contract.append("REQUIRED OUTPUT FILES (relative to your workspace):\n" +
                        "\n".join(f"- {path}" for path in node["outputs"]))
        if node.get("done_when"):
            contract.append("DONE WHEN:\n" + "\n".join(f"- {line}" for line in node["done_when"]))
        if self.job.get("folders"):
            contract.append("FOLDERS ON THIS PC (real files, use them through the same tools):\n" + "\n".join(
                f"- pc/{f['name']}/  {'you may read and change files here' if f.get('access') == 'write' else 'read-only'}"
                for f in self.job["folders"]))
        contract += tool_guides(node["tools"])
        previous = entry["attempts"][-1] if entry["attempts"] else None
        if previous and previous.get("feedback"):
            contract.append("YOUR PREVIOUS ATTEMPT FAILED THE CHECK. Your files are still in the workspace. "
                            "Fix exactly this:\n" + previous["feedback"])
        if len(entry["dead_ends"]) > 1:
            contract.append("ALREADY TRIED AND FAILED (do not repeat):\n" +
                            "\n".join(f"- {d['saw'][:300]}" for d in entry["dead_ends"][:-1]))
        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": "\n\n".join(contract)}]
        self.trace(node["id"], attempt_no, {"event": "start", "role": role, "model": spec["model"],
                                            "prompt": messages[1]["content"]})
        # What the panel shows for this worker: a title, a clock, a token count and its last few actions
        # in plain words (not the raw stream of every word it thinks).
        acts = []

        def act(text):
            acts.append(text)
            del acts[:-6]
            self.set_live(slot, activity=list(acts))
        self.set_live(slot, title=node_title(node), started=time.time(), tokens=0, activity=[], thought="")
        stats = {"turns": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0.0, "finished": False, "note": "",
                 "passed": False, "feedback": "", "signature": "", "checks": 0}
        ctx_limit = int(spec["ctx_per_slot"] * 0.8)
        nudged = False
        seen_failures = set()   # check results already seen in this attempt
        dirty = False           # files changed since the last check
        unchecked_writes = 0
        last_call = None

        def verify():
            """Run the scripted check (and the judge, if the node has one) and record the result."""
            self.set_live(slot, phase="check", tail="running the scripted check")
            passed, feedback = self.check(node)
            if passed:
                passed, review_note = self.review(node, slot, role)
                if not passed:
                    feedback = review_note
                elif node.get("review"):
                    feedback = f"{feedback}\nREVIEW: {review_note}"   # a skipped review must be visible
                if node.get("review"):
                    act("Second model's review: " + ("passed" if passed else review_note.replace("\n", " ")[:120]))
            stats["checks"] += 1
            stats["passed"], stats["feedback"] = passed, feedback
            stats["signature"] = hashlib.sha1(re.sub(r"\s+", " ", feedback).encode("utf-8")).hexdigest()[:12]
            self.trace(node["id"], attempt_no, {"event": "check", "passed": passed, "feedback": feedback})
            return passed
        buffers = {"writing": "", "tool": "", "thought": ""}

        def on_delta(kind, text):
            # The worker's reasoning is its own stream ("thought"), shown in the panel while it works and
            # not wiped when the worker moves on to a tool call. "tail" is the latest action.
            if kind == "thinking":
                buffers["thought"] = (buffers["thought"] + text)[-3000:]
                self.set_live(slot, phase=kind, thought=buffers["thought"])
            else:
                buffers[kind] = (buffers[kind] + text)[-700:]
                self.set_live(slot, phase=kind, tail=buffers[kind])

        for turn in range(1, self.budget["max_turns"] + 1):
            if self.stop.is_set() or self.out_of_time():
                stats["note"] = "stopped: job budget or stop request"
                break
            stats["turns"] = turn
            buffers.update({"writing": "", "tool": ""})
            if buffers["thought"] and not buffers["thought"].endswith("\n\n"):
                buffers["thought"] += "\n\n"   # blank line between one turn's reasoning and the next
            self.set_live(slot, node=node["id"], role=role, model=spec["label"], attempt=attempt_no,
                          turn=turn, phase="waiting", thought=buffers["thought"],
                          tokens=stats["tokens_in"] + stats["tokens_out"])
            message, meta, seconds = chat(spec["url"], messages, tools, self.budget["max_tokens_per_turn"],
                                          on_delta)
            usage = meta["usage"] or {}
            stats["tokens_in"] = usage.get("prompt_tokens", stats["tokens_in"])
            stats["tokens_out"] += usage.get("completion_tokens", 0)
            stats["seconds"] += seconds
            self.trace(node["id"], attempt_no, {"event": "model", "turn": turn, "seconds": round(seconds, 1),
                                                "usage": usage, "finish": meta["finish"],
                                                "thinking": meta["reasoning"][-4000:], "message": message})
            messages.append(message)
            calls = message.get("tool_calls") or []
            if not calls:
                if nudged:
                    stats["note"] = "the model stopped without calling finish"
                    break
                nudged = True
                messages.append({"role": "user", "content": "Use the tools. Write the required output files "
                                                            "with write_file, then call finish."})
                continue
            for call in calls:
                name = call["function"]["name"]
                args = {}
                try:
                    args = json.loads(call["function"]["arguments"] or "{}")
                    if not isinstance(args, dict):
                        raise ValueError("arguments must be a JSON object")
                    if name == "finish":
                        dirty, unchecked_writes = False, 0
                        if verify():
                            stats["finished"] = True
                            result = "CHECK PASSED. You are done."
                        elif stats["signature"] in seen_failures:
                            stats["finished"] = True
                            stats["note"] = "the check failed the same way twice in one attempt"
                            result = "CHECK FAILED the same way as before."
                        elif stats["checks"] >= self.budget.get("max_checks_per_attempt", 5):
                            stats["finished"] = True
                            stats["note"] = "used every check allowed in one attempt"
                            result = "CHECK FAILED and no checks are left in this attempt."
                        else:
                            seen_failures.add(stats["signature"])
                            result = ("CHECK FAILED. Fix exactly this in your files, then call finish again:\n"
                                      + stats["feedback"])
                    elif name in node["tools"]:
                        self.set_live(slot, phase="tool", tail=f"{name} {json.dumps(args)[:300]}")
                        result = getattr(workspace, name)(**args)
                        if name in ("write_file", "blender_run"):
                            dirty = True
                        if name == "write_file":
                            unchecked_writes += 1
                            if unchecked_writes >= 3:
                                result += ("\nNOTE: you have written files 3 times without checking. Stop "
                                           "rewriting and call finish now: the checker tells you what is wrong.")
                        if (name, call["function"]["arguments"]) == last_call:
                            result += "\nNOTE: this is identical to your previous call. Do something different."
                        last_call = (name, call["function"]["arguments"])
                    else:
                        raise ToolError(f"unknown tool '{name}'. Available: {', '.join(node['tools'])}")
                except ToolError as exc:
                    result = f"ERROR: {exc}"
                except (ValueError, TypeError) as exc:
                    result = f"ERROR: bad arguments for {name}: {exc}"
                result = str(result)[:MAX_TOOL_CHARS + 300]
                act(describe_call(name, args if isinstance(args, dict) else {}, result))
                self.trace(node["id"], attempt_no, {"event": "tool", "name": name,
                                                    "args": call["function"]["arguments"][:2000],
                                                    "result": result[:2000]})
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
            if stats["finished"]:
                break
            if stats["tokens_in"] > ctx_limit:
                stats["note"] = "ran out of context window before finishing"
                break
        else:
            stats["note"] = f"used all {self.budget['max_turns']} turns"
        if not stats["passed"] and (dirty or stats["checks"] == 0):
            verify()   # the worker stopped without asking for a check: check what it left behind
        return stats

    # --- the check (L1) and the optional separate judge (L2) --------------------------------
    def check(self, node):
        work = os.path.join(self.run_dir, "work", node["id"])
        missing = [path for path in node["outputs"] if not os.path.isfile(os.path.join(work, path))]
        if missing:
            return False, "EXPECTED output file(s): " + ", ".join(missing) + "\nSAW: not written"
        item_path = os.path.join(self.run_dir, "work", node["id"] + ".item.json")
        write_json(item_path, node.get("item", {}))
        subs = {"{work}": work, "{job}": self.jobdir, "{node}": node["id"], "{item}": item_path,
                "{python}": sys.executable, "{blender}": self.config.get("blender", "")}
        cmd = [part if part not in subs else subs[part] for part in node["check"]["cmd"]]
        cmd = [re.sub(r"\{(work|job|node|item)\}", lambda m: subs["{" + m.group(1) + "}"], part) for part in cmd]
        try:
            done = subprocess.run(cmd, cwd=self.jobdir, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=node["check"].get("timeout", 900),
                                  creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return False, "EXPECTED the check to finish\nSAW: the check timed out"
        except OSError as exc:
            raise SystemExit(f"check command for {node['id']} could not start: {exc}")
        output = (done.stdout + ("\n" + done.stderr if done.stderr.strip() else "")).strip()
        return done.returncode == 0, output[-2500:] or f"check exited {done.returncode} with no output"

    def reviewer_for(self, author_role):
        """The role that reviews work written by `author_role`: the judge, unless the judge is the same
        model as the author, in which case another role with a different model. A model never reviews
        its own work. None when the lineup has no second model."""
        author_model = self.roles[author_role]["model"]
        for role in ["judge"] + [r for r in self.roles if r != "judge"]:
            if role in self.roles and role != author_role and self.roles[role]["model"] != author_model:
                return role
        return None

    def review(self, node, slot, author_role):
        """A second model in its own context answers one narrow question about the output."""
        question = node.get("review")
        if not question:
            return True, "no review"
        judge_role = self.reviewer_for(author_role)
        if not judge_role:
            return True, "review skipped: the lineup has no second model to review with"
        spec = self.roles[judge_role]
        work = os.path.join(self.run_dir, "work", node["id"])
        parts = []
        for path in node["outputs"]:
            with open(os.path.join(work, path), encoding="utf-8", errors="replace") as handle:
                parts.append(f"--- {path} ---\n{handle.read()[:12000]}")
        # review_files: source material (inputs/... or deps/...) the judge needs to compare the output against
        sources = []
        workspace = Workspace(work, self.jobdir, [], None, None, self.job.get("folders"))
        room = int(spec["ctx_per_slot"] * 2.2)   # characters of source the reviewer's window can take, roughly
        for path in node.get("review_files", []):
            try:
                with open(workspace.resolve(path), encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
                sources.append(f"--- {path} ---\n{text[:room]}" + (
                    f"\n[the file continues for {len(text) - room} more characters that you cannot see; "
                    f"do not fail the work for claims about that part]" if len(text) > room else ""))
                room = max(2000, room - len(text))
            except (ToolError, OSError) as exc:
                sources.append(f"--- {path} --- (could not be read: {exc})")
        material = ("Source material the worker had:\n" + "\n".join(sources) + "\n\n") if sources else ""
        prompt = (f"You are reviewing another worker's output. Task it was given:\n{node['prompt']}\n\n"
                  f"{material}Output:\n" + "\n".join(parts) + f"\n\nQuestion: {question}\n\n"
                  'Answer with JSON only: {"pass": true or false, "gaps": ["short concrete problem", ...]}')
        with self.sems[judge_role]:
            self.set_live(slot, phase="review", reviewer=spec["label"])
            message, _meta, _seconds = chat(spec["url"], [{"role": "user", "content": prompt}], None, 3000)
        match = re.search(r"\{.*\}", message["content"], re.DOTALL)
        try:
            verdict = json.loads(match.group(0))
            passed = bool(verdict.get("pass"))
            gaps = [str(g) for g in verdict.get("gaps", [])][:8]
        except (AttributeError, ValueError):
            return True, "review skipped: judge did not return JSON"
        if passed:
            return True, f"judge ({spec['label']}) passed it"
        return False, "A reviewer found these gaps:\n" + "\n".join(f"- {gap}" for gap in gaps)

    def freeze(self, node):
        """Passed output becomes read-only and is what later nodes see."""
        work = os.path.join(self.run_dir, "work", node["id"])
        done = os.path.join(self.run_dir, "done", node["id"])
        if os.path.isdir(done):
            shutil.rmtree(done, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))
        for path in node["outputs"]:
            target = os.path.join(done, path)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(os.path.join(work, path), target)
            os.chmod(target, stat.S_IREAD)

    def out_of_time(self):
        return time.time() - self.started > self.budget["max_minutes"] * 60

    # --- one node: the loop with its three exits ---------------------------------------------
    def run_node(self, node, slot):
        entry = self.state["nodes"][node["id"]]
        entry["status"] = "running"
        self.save()
        work = os.path.join(self.run_dir, "work", node["id"])
        os.makedirs(os.path.join(work, "deps"), exist_ok=True)
        for need in node["needs"]:
            target = os.path.join(work, "deps", need)
            if not os.path.isdir(target):
                shutil.copytree(os.path.join(self.run_dir, "done", need), target)
        infra_failures = 0
        ladder = [r for r in node.get("ladder", self.ladder) if r in self.roles] or self.ladder
        entry["rung"] = min(entry["rung"], len(ladder) - 1)
        while not self.stop.is_set():
            if self.out_of_time():
                return self.finish_node(node, "escalated", "budget: the job ran out of time", slot)
            role = ladder[entry["rung"]]
            on_rung = [a for a in entry["attempts"] if a["role"] == role]
            limit = node.get("max_attempts", self.budget["max_attempts"])
            if len(on_rung) >= limit:
                if not self.climb(entry, ladder):
                    return self.finish_node(node, "escalated", f"budget: {limit} attempts used on every rung",
                                            slot)
                continue
            attempt_no = len(entry["attempts"]) + 1
            try:
                with self.sems[role]:
                    stats = self.attempt(node, role, attempt_no, slot)
                passed, feedback, signature = stats["passed"], stats["feedback"], stats["signature"]
            except InfraError as exc:
                infra_failures += 1
                self.trace(node["id"], attempt_no, {"event": "infra", "error": str(exc)})
                if infra_failures >= 5:
                    self.stop.set()
                    return self.finish_node(node, "pending", f"stopped: {exc}", slot)
                self.set_live(slot, phase="waiting", tail=f"model server problem, retrying: {exc}")
                self.stop.wait(15)
                continue
            except ToolError as exc:
                stats = {"turns": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0, "finished": False,
                         "note": "", "checks": 0}
                passed, feedback = False, f"EXPECTED the model server to accept the request\nSAW: {exc}"
                signature = hashlib.sha1(feedback.encode("utf-8")).hexdigest()[:12]
            # The stall signature is what the CHECK saw, before any note about how the attempt ended,
            # so two attempts that fail the same way count as the same failure.
            if not passed and stats["note"]:
                feedback = f"{feedback}\nNOTE: {stats['note']}"
            record = {"n": attempt_no, "role": role, "model": self.roles[role]["model"], "passed": passed,
                      "turns": stats["turns"], "checks": stats["checks"],
                      "tokens": stats["tokens_in"] + stats["tokens_out"],
                      "seconds": round(stats["seconds"], 1), "feedback": "" if passed else feedback,
                      "signature": signature, "when": now(), "agent": slot}      # agent: which worker slot did it
            entry["attempts"].append(record)
            entry["tokens"] += record["tokens"]
            entry["seconds"] = round(entry["seconds"] + stats["seconds"], 1)
            if passed:
                self.freeze(node)
                entry["evidence"] = feedback[-400:]
                return self.finish_node(node, "done", f"passed on attempt {attempt_no} ({role})", slot)
            stalled = any(d["signature"] == signature and d["role"] == role for d in entry["dead_ends"])
            entry["dead_ends"].append({"signature": signature, "role": role, "saw": feedback})
            self.save()
            if stalled and not self.climb(entry, ladder):
                return self.finish_node(node, "escalated", "stall: the same failure came back twice", slot)
        return self.finish_node(node, "pending", "stopped", slot)

    def climb(self, entry, ladder):
        """Move a node to the next model on the ladder. False when it is already at the top."""
        if entry["rung"] + 1 >= len(ladder):
            return False
        entry["rung"] += 1
        return True

    def finish_node(self, node, status, why, slot):
        entry = self.state["nodes"][node["id"]]
        entry["status"] = status
        entry["why"] = why
        self.save()
        self.set_live(slot, node=None, phase="idle", tail=f"{node['id']}: {status} ({why})",
                      last=f"{node_title(node)} - {'finished' if status == 'done' else status} ({why})")
        print(f"[{time.strftime('%H:%M:%S')}] {node['id']:28} {status:9} {why}", flush=True)
        return status

    # --- each agent's own browser -------------------------------------------------------------
    def browser_for(self, slot):
        """This agent's browser: its own Chrome with its own empty profile under the run folder, so two agents never
        share a tab, a cookie or a sign-in. Started the first time the agent uses a browser tool. (If an earlier run of
        this job was killed, its browser is still there and is taken over, not started twice.)"""
        with self.browser_lock:
            tab = self.browsers.get(slot)
            if tab is None:
                tab = self.browsers[slot] = agent_browser(os.path.join(self.run_dir, "browser", slot))
        return tab

    def close_browsers(self):
        """Quit every browser this run started and remove its profile. (Stop in the panel ends the runner and everything
        it started in one go, browsers included.)"""
        with self.browser_lock:
            for tab in self.browsers.values():
                try:
                    tab.close(quit_browser=True)
                except Exception:
                    pass
                shutil.rmtree(tab.profile, ignore_errors=True)
            self.browsers.clear()

    # --- the graph ---------------------------------------------------------------------------
    def run(self):
        problems = validate(self.job, self.jobdir)
        if problems:
            print("JOB REJECTED before any work:\n" + "\n".join(f"- {p}" for p in problems))
            return 2
        by_id = {node["id"]: node for node in self.job["nodes"]}
        self.computer_on = False
        if self.job.get("computer") and any("use_computer" in node["tools"] for node in self.job["nodes"]):
            import noca_bridge
            where = self.job["computer"]["where"]
            print(f"switching the computer on for this job ({'this real PC' if where == 'real-pc' else 'sandbox desktop'}; "
                  f"tools: {', '.join(self.job['computer'].get('tools', ['browser']))}) ...", flush=True)
            ok, message = noca_bridge.on(where)
            print(message, flush=True)
            if not ok:
                return 2
            self.computer_on = True
            Workspace.computer = self.job["computer"]
        try:
            return self._run_graph(by_id)
        finally:
            self.close_browsers()
            if self.computer_on:
                import noca_bridge
                print("switching the computer off: " + noca_bridge.off()[1], flush=True)

    def _run_graph(self, by_id):
        threading.Thread(target=self._live_writer, daemon=True).start()
        print(f"job '{self.job['name']}': {len(by_id)} nodes, {self.agents} parallel workers, "
              f"ladder {' -> '.join(self.roles[r]['label'] for r in self.ladder)}", flush=True)
        free_slots = list(range(1, self.agents + 1))
        running = {}
        with ThreadPoolExecutor(max_workers=self.agents) as pool:
            while True:
                nodes = self.state["nodes"]
                for node_id, future in list(running.items()):
                    if future.done():
                        free_slots.append(future.slot)
                        del running[node_id]
                        if future.exception():
                            nodes[node_id]["status"] = "escalated"
                            nodes[node_id]["why"] = f"runner error: {future.exception()!r}"
                            print(f"runner error on {node_id}: {future.exception()!r}", flush=True)
                            self.save()
                for node_id, entry in nodes.items():
                    if entry["status"] == "pending" and any(
                            nodes[need]["status"] in ("escalated", "blocked") for need in by_id[node_id]["needs"]):
                        entry["status"] = "blocked"
                        entry["why"] = "a step it depends on was escalated"
                if not self.stop.is_set():
                    for node_id, entry in nodes.items():
                        if not free_slots:
                            break
                        if entry["status"] == "pending" and node_id not in running and all(
                                nodes[need]["status"] == "done" for need in by_id[node_id]["needs"]):
                            slot = free_slots.pop(0)
                            entry["status"] = "running"
                            future = pool.submit(self.run_node, by_id[node_id], f"w{slot}")
                            future.slot = slot
                            running[node_id] = future
                if not running and (self.stop.is_set() or not any(
                        e["status"] == "pending" for e in nodes.values())):
                    break
                time.sleep(0.3)
        self.save()
        report(self.jobdir, os.path.basename(self.run_dir))
        if not self.stop.is_set():
            # The debrief: one written reply about the whole job (run\RESPONSE.md). The panel shows it as it
            # is being written, through the live file.
            self.note, self.draft = "Writing the response", ""

            def drafting(kind, piece):
                if kind == "writing":
                    self.draft = (self.draft + piece)[-12000:]
            try:
                import foreman
                foreman.debrief(self.jobdir, os.path.basename(self.run_dir), drafting)
            except Exception as exc:   # a missing response must never fail a finished job
                print(f"the response could not be written: {exc!r}", flush=True)
            self.note = ""
        self.stop.set()
        counts = {}
        for entry in self.state["nodes"].values():
            counts[entry["status"]] = counts.get(entry["status"], 0) + 1
        join = self.job.get("join", "all")
        done = counts.get("done", 0)
        ok = done == len(by_id) if join == "all" else (
            done >= int(join.split(":")[1]) if join.startswith("quorum:") else done > 0)
        print(f"finished: {counts}. Join rule '{join}': {'MET' if ok else 'NOT MET'}. "
              f"Report: {os.path.join(self.run_dir, 'REPORT.md')}", flush=True)
        return 0 if ok else 1


# ----------------------------------------------------------------------------- report

def report(jobdir, run_name="run"):
    jobdir = os.path.abspath(jobdir)
    job = load_job(jobdir)
    run_dir = os.path.join(jobdir, run_name)
    with open(os.path.join(run_dir, "state.json"), encoding="utf-8") as handle:
        state = json.load(handle)
    nodes = state["nodes"]
    by_id = {node["id"]: node for node in job["nodes"]}
    counts = {}
    for entry in nodes.values():
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    tokens = sum(e["tokens"] for e in nodes.values())
    seconds = sum(e["seconds"] for e in nodes.values())
    first_try = sum(1 for e in nodes.values() if e["status"] == "done" and len(e["attempts"]) == 1)
    lines = [f"# {job['name']}", "", f"Goal: {job['goal']}", "", "Done when:"]
    lines += [f"- {line}" for line in job["done_when"]]
    lines += ["", f"Written {now()}. Join rule: `{job.get('join', 'all')}`.", "",
              "| Nodes | Done | Done first try | Escalated | Blocked | Pending | Model tokens | Model time |",
              "|---|---|---|---|---|---|---|---|",
              f"| {len(nodes)} | {counts.get('done', 0)} | {first_try} | {counts.get('escalated', 0)} | "
              f"{counts.get('blocked', 0)} | {counts.get('pending', 0)} | {tokens:,} | {seconds / 60:.1f} min |",
              "", "Every `done` row passed its scripted check; the check's last line is the evidence.", "",
              "| Node | Status | Attempts | Finished by | Tokens | Evidence or reason |", "|---|---|---|---|---|---|"]
    for node_id, entry in nodes.items():
        last = entry["attempts"][-1] if entry["attempts"] else {}
        note = entry.get("evidence", "") if entry["status"] == "done" else entry.get("why", "")
        note = note.strip().splitlines()[-1][:110] if note.strip() else ""
        lines.append(f"| {node_id} | {entry['status']} | {len(entry['attempts'])} | {last.get('model', '')} | "
                     f"{entry['tokens']:,} | {note.replace('|', '/')} |")
    changed = backup_index(run_dir)
    if changed:
        lines += ["", f"## Files changed on this PC ({len(changed)})", "",
                  "The original of every changed file is kept in `backup\\`. To put everything back:",
                  f"`python -I \"{HIVE_PY}\" undo \"{jobdir}\"" + ("" if run_name == "run" else f" --run-name {run_name[4:]}") + "`", ""]
        lines += [f"- {'changed' if e['existed'] else 'new    '}  `{e['file']}`  ({e['when']})" for e in changed]
    with open(os.path.join(run_dir, "REPORT.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    escalated = [(nid, e) for nid, e in nodes.items() if e["status"] in ("escalated", "blocked")]
    out = [f"# Escalated from '{job['name']}'", "",
           "These are the nodes the local models could not finish. Each one lists the task, what was tried "
           "and what the check saw. The worker's files are still in `run/work/<node>/`.", ""]
    for node_id, entry in escalated:
        out += [f"## {node_id} ({entry['status']}: {entry.get('why', '')})", "", "Task:", "",
                "```", by_id[node_id]["prompt"][:3000], "```", ""]
        for attempt in entry["attempts"]:
            out += [f"Attempt {attempt['n']} ({attempt['model']}, {attempt['turns']} turns, "
                    f"{attempt['tokens']:,} tokens):", "", "```", attempt["feedback"][:1500], "```", ""]
    with open(os.path.join(run_dir, "ESCALATED.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(out) + "\n")
    return counts


def backup_index(run_dir):
    """The record of real files a run changed: [{"file", "when", "existed", "copy"}], oldest first."""
    try:
        with open(os.path.join(run_dir, "backup", "index.jsonl"), encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    except OSError:
        return []


def undo(jobdir, run_name="run"):
    """Put back every real file a run changed: restore the kept originals, remove the files it created."""
    run_dir = os.path.join(os.path.abspath(jobdir), run_name)
    backup = os.path.join(run_dir, "backup")
    entries = backup_index(run_dir)
    if not entries:
        print("Nothing to undo: this run changed no files on this PC (or it was already undone).")
        return 0
    restored = removed = failed = 0
    for entry in reversed(entries):
        try:
            if entry["existed"]:
                shutil.copy2(os.path.join(backup, entry["copy"]), entry["file"])
                restored += 1
                print(f"restored  {entry['file']}")
            elif os.path.isfile(entry["file"]):
                os.remove(entry["file"])
                removed += 1
                print(f"removed   {entry['file']}  (the run created it)")
        except OSError as exc:
            failed += 1
            print(f"FAILED    {entry['file']}: {exc}")
    if not failed:
        os.replace(os.path.join(backup, "index.jsonl"),
                   os.path.join(backup, time.strftime("index.undone-%Y%m%d-%H%M%S.jsonl")))
    print(f"undo: {restored} restored, {removed} removed, {failed} failed." +
          ("" if not failed else " The record is kept so you can run undo again."))
    return 1 if failed else 0


def main(argv):
    if len(argv) >= 2 and argv[0] == "undo":
        return undo(argv[1], "run-" + argv[argv.index("--run-name") + 1] if "--run-name" in argv else "run")
    if len(argv) >= 2 and argv[0] == "run":
        agents = int(argv[argv.index("--agents") + 1]) if "--agents" in argv else None
        ladder = argv[argv.index("--ladder") + 1].split(",") if "--ladder" in argv else None
        run_name = "run-" + argv[argv.index("--run-name") + 1] if "--run-name" in argv else "run"
        runner = Runner(argv[1], agents=agents, retry_escalated="--retry-escalated" in argv, ladder=ladder,
                        run_name=run_name)
        try:
            return runner.run()
        except KeyboardInterrupt:
            runner.stop.set()
            runner.save()
            print("stopped by Ctrl+C; state saved, run again to resume")
            return 130
    if len(argv) >= 2 and argv[0] == "report":
        print(report(argv[1]))
        return 0
    if len(argv) >= 2 and argv[0] == "validate":
        job = load_job(argv[1])
        problems = validate(job, os.path.abspath(argv[1]))
        print("\n".join(f"- {p}" for p in problems) if problems else f"ok: {len(job['nodes'])} nodes")
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
