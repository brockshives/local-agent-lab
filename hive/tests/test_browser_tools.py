"""Proves the agents' browser tools. No model and no graphics card: a real hidden browser (Chrome, or Edge when there
is no Chrome) with an empty profile in a temporary folder, against a made-up site on this PC (tests\\browser_site.py).

  python -I tests\\test_browser_tools.py        (run from the hive folder; about a minute)

Part 1  no browser: where a browser may go, what a job may ask for, what the agent is told.
Part 2  one agent's browser: open, read, click, type and Enter, a page built by a script, a long page, a link that
        leads off the allowed site, and what the web memory adds (opened before, keeps failing, left alone).
Part 3  two agents do not share a browser.
Part 4  a whole job through the real runner, with a scripted "model" that uses the browser to get its answer;
        afterwards nothing is left running and no profile is left on disk.

It never touches the browser the user has open, their profile, or any real website.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time

HIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIVE)
sys.path.insert(0, os.path.join(HIVE, "tests"))
import browser as engine   # noqa: E402
import browser_site        # noqa: E402
import hive                # noqa: E402
import servers             # noqa: E402
import webmemory           # noqa: E402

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


def refused(call):
    """The words of the refusal when a tool call is refused, or "" when it went through."""
    try:
        call()
    except hive.ToolError as exc:
        return str(exc)
    return ""


def number_of(result, words):
    """The number the page gave to the link, button or box with these words."""
    found = re.search(r'(?m)^\[(\d+)\] [^\n]*' + re.escape(words), result)
    return int(found.group(1)) if found else 0


if not hive.browser_program():
    print("There is no Chrome or Edge on this PC, so the browser tests were NOT run.")
    sys.exit(3)

scratch = tempfile.mkdtemp(prefix="hive-browsertest-")
site = browser_site.start()
tabs = []


def workspace(allow, private_ok=True, name="a"):
    """A workspace as the runner makes one for an agent on a web step, with its own browser."""
    ws = hive.Workspace(os.path.join(scratch, "work-" + name), scratch, allow, None, os.path.join(scratch, "cache"))
    tab = hive.agent_browser(os.path.join(scratch, "profile-" + name))
    tabs.append(tab)
    ws.browser, ws.web, ws.allow_private = (lambda: tab), webmemory.WebMemory(), private_ok
    return ws, tab


try:
    # ------------------------------------------------------------------ part 1: rules, no browser started
    print("\nPart 1: the rules (no browser)")
    plain = hive.Workspace(os.path.join(scratch, "work-p"), scratch, ["example.org"], None, os.path.join(scratch, "cache"))
    expect("1. a file on this PC cannot be opened", True, "only http and https" in plain.address_problem("file:///C:/Windows/win.ini"))
    expect("2. a site the job does not allow is refused", True, "site not allowed" in plain.address_problem("https://example.com/page"))
    expect("3. an allowed site and its sub-sites pass", ("", ""),
           (plain.address_problem("https://example.org/a"), plain.address_problem("news.example.org/b")))
    wide = hive.Workspace(os.path.join(scratch, "work-w"), scratch, ["*"], None, os.path.join(scratch, "cache"))
    expect("4. the open web does not include this PC", True, "private network" in wide.address_problem(site.url + "/"))
    expect("5. ...nor the home network", True, "private network" in wide.address_problem("http://192.168.1.1/"))
    expect("6. a step with no browser is told so, not crashed", True,
           "not given a browser" in refused(lambda: plain.browser_open("https://example.org/")))
    expect("7. a refused address never starts a browser", True,
           "site not allowed" in refused(lambda: plain.browser_open("https://example.com/")))
    for tool in hive.BROWSER_TOOLS:
        if tool not in hive.TOOL_SPECS or not callable(getattr(hive.Workspace, tool, None)):
            expect(f"every browser tool is described to the model and can be carried out: {tool}", True, False)
    expect("8. every browser tool is described to the model and can be carried out", 7, len(hive.BROWSER_TOOLS))
    node = {"id": "look", "prompt": "x", "needs": [], "outputs": ["a.txt"], "check": {"cmd": ["{python}", "-I", "-c", "pass"]}}
    job = {"name": "t", "goal": "g", "done_when": ["d"], "nodes": [{**node, "tools": ["write_file", "browser_open"]}]}
    expect("9. a job whose step has a browser but allows no sites is rejected", True,
           any("uses the browser but job.net.allow lists no sites" in p for p in hive.validate(job, scratch)))
    job = {**job, "net": {"allow": ["*"]}, "nodes": [{**node, "tools": ["write_file", "browser_click"]}]}
    expect("10. a step that could click but never open a page is rejected", True,
           any("not browser_open" in p for p in hive.validate(job, scratch)))
    job["nodes"] = [{**node, "tools": ["write_file"] + list(hive.BROWSER_TOOLS)}]
    expect("11. a step with the browser and allowed sites is accepted", [], hive.validate(job, scratch))
    guides = "\n".join(hive.tool_guides(["write_file", "fetch_url", "browser_open"]))
    expect("12. the agent is told how to use the browser, and to prefer plain reading when that works", (True, True),
           ("USING THE BROWSER WELL" in guides, "read a page with fetch_url when that shows its text" in guides))
    expect("13. ...and that it must not try to pass a sign-in or a check that a person is there", True,
           "do not try to pass it" in guides)
    expect("14. a step without the browser is not given the browser guide", False,
           "USING THE BROWSER WELL" in "\n".join(hive.tool_guides(["write_file", "fetch_url"])))
    expect("15. what the panel shows for a browser action is plain words", "Typed \"larkspur\" on the page and pressed Enter",
           hive.describe_call("browser_type", {"number": 2, "text": "larkspur", "enter": True}, "ok"))

    print("\n   ...what the foreman plans")
    import foreman
    plan = {"understanding": "u", "goal": "g", "name": "n", "steps": [
        {"id": "look", "web": True, "instructions": "Open the page at https://example.org/ and read all of it. Write a short note in markdown that gives the title of the page and the first sentence of its text, with the address of the page beside them.", "output": "note.md", "format": "markdown"},
        {"id": "write", "needs": ["look"], "instructions": "Read the note written by the earlier step. Write one line in markdown that gives only the title of the page as the note states it, and nothing else from the note.", "output": "line.md", "format": "markdown"}]}
    was = (foreman.browser_ready, foreman.HERE)
    try:
        foreman.browser_ready = lambda: True
        job, _specs = foreman.build_job(json.loads(json.dumps(plan)), "x")
        by = {n["id"]: n for n in job["nodes"]}
        expect("16. a web step is given the browser as well as plain reading; a step that is not a web step is not", (True, True, False),
               (set(hive.BROWSER_TOOLS) <= set(by["look"]["tools"]), "fetch_url" in by["look"]["tools"],
                any(t in hive.BROWSER_TOOLS for t in by["write"]["tools"])))
        expect("17. ...and its instructions say what the browser is for", True, "your browser for a page that needs a search box" in by["look"]["prompt"])
        foreman.browser_ready = lambda: False
        job, _specs = foreman.build_job(json.loads(json.dumps(plan)), "x")
        look = next(n for n in job["nodes"] if n["id"] == "look")
        expect("18. with the browser switched off a web step is as it was before", (False, False),
               (any(t in hive.BROWSER_TOOLS for t in look["tools"]), "your browser" in look["prompt"]))
        foreman.browser_ready = was[0]
        foreman.HERE = scratch
        expect("19. the browser is on when this PC has one and nothing says otherwise", True, foreman.browser_ready())
        with open(os.path.join(scratch, "search.json"), "w", encoding="utf-8") as handle:
            json.dump({"browser": False}, handle)
        expect("20. search.json \"browser\": false switches it off", False, foreman.browser_ready())
        os.remove(os.path.join(scratch, "search.json"))
    finally:
        foreman.browser_ready, foreman.HERE = was

    # ------------------------------------------------------------------ part 2: one agent's browser
    print("\nPart 2: one agent's browser against the made-up site")
    ws, tab = workspace(["127.0.0.1"])
    home = ws.browser_open(site.url + "/")
    expect("21. open gives the page's title, text and a numbered list", (True, True, True),
           ("Page title: Harbour Records" in home, "record of every ship" in home, "THINGS YOU CAN CLICK OR TYPE IN" in home))
    expect("22. the browser has no window", True, tab.headless)
    expect("23. its profile is the agent's own folder, not the user's", True,
           os.path.normcase(tab.profile).startswith(os.path.normcase(scratch)))
    ships = ws.browser_click(number_of(home, "List of ships"))
    expect("24. click follows a link and returns the new page", (True, True), ("Page title: Ships" in ships, "Marigold, a drifter" in ships))
    lark = ws.browser_click(number_of(ships, "Larkspur"))
    expect("25. ...and again, to the fact", True, "built in 1931 at Port Seton" in lark)
    back = ws.browser_back()
    expect("26. back returns to the page before", True, "Page title: Ships" in back)
    home = ws.browser_open(site.url + "/")
    expect("27. opening an address a second time says so", True, "NOTE: you have opened this address 1 time before" in home)
    found = ws.browser_type(number_of(home, "Search the records"), "larkspur", True)
    expect("28. typing into the search box and pressing Enter runs the site's own search", (True, True),
           ("Results for larkspur" in found, "built in 1931" in found))
    tides = ws.browser_open(site.url + "/tides")
    import urllib.request
    raw = urllib.request.urlopen(site.url + "/tides").read().decode()
    expect("29. a page whose text is put there by a script is read (plain reading does not have it)", (True, False),
           ("High water at 04:17 and 16:42" in tides, "High water" in raw))
    again = ws.browser_read()
    expect("30. read gives the open page again", True, "High water at 04:17" in again)
    long = ws.browser_open(site.url + "/long")
    expect("31. a long page fits what one result may carry, list of links included", (True, True, True),
           (len(long) <= hive.MAX_TOOL_CHARS, "THINGS YOU CAN CLICK OR TYPE IN" in long, "more are not listed" in long),
           f"{len(long)} characters")
    looked = ws.browser_find("record number 250")
    expect("32. find looks for a link the list did not show", True, "record number 250" in looked)
    down = ws.browser_scroll("down")
    expect("33. scroll shows the next part", True, "scrolled down" in down)
    expect("34. a scroll direction that is not one is refused in words", True,
           "must be down, up, top or bottom" in refused(lambda: ws.browser_scroll("sideways")))
    expect("35. a number that is not on the page is refused in words", True, bool(refused(lambda: ws.browser_click(999))))

    print("\n   ...a link that leads off the allowed site")
    home = ws.browser_open(site.url + "/")
    before = site.hits.get("/elsewhere", 0)
    away = refused(lambda: ws.browser_click(number_of(home, "Partner site")))
    expect("36. a click that leads to a site the job does not allow is refused, and says where it led", (True, True),
           ("that led to localhost" in away, "site not allowed" in away), away[:120])
    expect("37. ...and the agent is not left on that page", "about:blank", (tab.where() or ("", ""))[1])
    expect("38. opening that site directly is refused before anything is loaded", (True, before + 1),
           ("site not allowed" in refused(lambda: ws.browser_open(f"http://localhost:{site.port}/elsewhere")),
            site.hits.get("/elsewhere", 0)))

    print("\n   ...a site that keeps failing")
    one = ws.browser_open(site.url + "/broken")
    expect("39. a failed page shows the server's own answer", True, "Server answer: HTTP 502" in one)
    two = ws.browser_open(site.url + "/broken")
    expect("40. the second failure in a row is pointed out", True, "has now failed 2 times in a row" in two)
    three = ws.browser_open(site.url + "/broken")
    expect("41. after the third the site is left alone for a while, and the agent is told", True, "is being left alone until" in three)
    hits = site.hits.get("/broken", 0)
    four = ws.browser_open(site.url + "/")
    expect("42. an open of that site in the pause is not carried out", (True, hits, site.hits.get("/")),
           (four.startswith("Not opened:"), site.hits.get("/broken", 0), site.hits.get("/")), four[:90])

    # ------------------------------------------------------------------ part 3: two agents
    print("\nPart 3: two agents")
    one_ws, one_tab = workspace(["127.0.0.1"], name="b")
    two_ws, two_tab = workspace(["127.0.0.1"], name="c")
    one_ws.browser_open(site.url + "/setcookie")
    mine = one_ws.browser_open(site.url + "/cookie")
    theirs = two_ws.browser_open(site.url + "/cookie")
    expect("43. what one agent's browser holds (a cookie here), another's does not", (True, True),
           ("who=agent-one" in mine, "Cookie header: none" in theirs))
    expect("44. they are separate browsers with separate profiles", True, one_tab.profile != two_tab.profile and one_tab.cdp is not two_tab.cdp)
    for tab in tabs:
        tab.close(quit_browser=True)
    time.sleep(1.5)
    expect("45. closing them leaves none of these browsers running", [],
           [os.path.basename(t.profile) for t in tabs if engine.chrome_running(t.profile)])

    # ------------------------------------------------------------------ part 4: a whole job, scripted model
    print("\nPart 4: a whole job through the real runner (the model is scripted)")
    jobdir = os.path.join(scratch, "job")
    os.makedirs(os.path.join(jobdir, "inputs"))
    check = ["{python}", "-I", "-c",
             "import sys, os; t = open(os.path.join(sys.argv[1], 'answer.txt')).read(); sys.exit(0 if '1931' in t else 'EXPECTED the year 1931 in answer.txt')",
             "{work}"]
    tools = ["write_file"] + list(hive.BROWSER_TOOLS)
    step = {"needs": [], "tools": tools, "outputs": ["answer.txt"], "check": {"cmd": check},
            "prompt": f"Find the year the ketch Larkspur was built, using the search box on {site.url}/ . Write it to answer.txt."}
    with open(os.path.join(jobdir, "job.json"), "w", encoding="utf-8") as handle:
        json.dump({"name": "browser-job", "goal": "Find when Larkspur was built", "done_when": ["answer.txt holds the year"],
                   "net": {"allow": ["127.0.0.1"]}, "nodes": [{"id": "first", **step}, {"id": "second", **step}]}, handle)

    def scripted(url, messages, tools, max_tokens, on_delta=None, timeout=900, model="hive"):
        """Stands in for the model: opens the site, uses its search box, writes down what the page said, finishes."""
        meta = {"usage": {"prompt_tokens": 100, "completion_tokens": 10}, "finish": "tool_calls", "reasoning": ""}
        if not tools:
            return {"role": "assistant", "content": "Both steps found 1931."}, {**meta, "finish": "stop"}, 0.0
        results = [m["content"] for m in messages if m.get("role") == "tool"]

        def call(name, **args):
            return {"role": "assistant", "content": "", "tool_calls": [
                {"id": f"c{len(results)}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}, meta, 0.0
        if len(results) == 0:
            return call("browser_open", url=site.url + "/")
        if len(results) == 1:
            return call("browser_type", number=number_of(results[0], "Search the records"), text="larkspur", enter=True)
        if len(results) == 2:
            year = re.search(r"built in (\d{4})", results[1])
            return call("write_file", path="answer.txt", content=f"Larkspur was built in {year.group(1) if year else 'unknown'}. Source: {site.url}/search?q=larkspur")
        return call("finish", summary="The year, from the site's own search.")

    real = (servers.read_state, hive.chat, hive.Workspace.allow_private)
    servers.read_state = lambda: {"lineup": "scripted", "ladder": ["worker"], "roles": {
        "worker": {"model": "scripted", "label": "Scripted", "slots": 2, "ctx_per_slot": 32768, "url": "http://127.0.0.1:9"}}}
    hive.chat, hive.Workspace.allow_private = scripted, True
    profiles = []
    try:
        runner = hive.Runner(jobdir)
        made = runner.browser_for

        def watched(slot):
            tab = made(slot)
            if tab.profile not in profiles:
                profiles.append(tab.profile)
            return tab
        runner.browser_for = watched
        code = runner.run()
    finally:
        servers.read_state, hive.chat, hive.Workspace.allow_private = real
    state = {nid: entry["status"] for nid, entry in runner.state["nodes"].items()}
    expect("46. the job finishes with both steps done", (0, {"first": "done", "second": "done"}), (code, state))
    answer = open(os.path.join(runner.run_dir, "done", "first", "answer.txt"), encoding="utf-8").read() \
        if os.path.exists(os.path.join(runner.run_dir, "done", "first", "answer.txt")) else ""
    expect("47. the answer is what the page said, with its source", True, "1931" in answer and "/search?q=larkspur" in answer, answer[:90])
    expect("48. two agents at once each had a browser of their own", 2, len(profiles),
           ", ".join(os.path.relpath(p, jobdir) for p in profiles))
    trace = "".join(open(os.path.join(runner.run_dir, "trace", name), encoding="utf-8").read()
                    for name in os.listdir(os.path.join(runner.run_dir, "trace")))
    expect("49. the record of the job shows the browser being used", (True, True),
           ('"name": "browser_open"' in trace, '"name": "browser_type"' in trace))
    time.sleep(1.5)
    expect("50. when the job ends its browsers are closed", ([], {}),
           ([os.path.basename(p) for p in profiles if engine.chrome_running(p)], runner.browsers))
    expect("51. ...and their profiles are gone from the job's folder", [], [p for p in profiles if os.path.exists(p)])
finally:
    for tab in tabs:
        try:
            tab.close(quit_browser=True)
        except Exception:
            pass
    site.stop()
    time.sleep(1)
    shutil.rmtree(scratch, ignore_errors=True)

print(f"\nRESULT: {'ALL PASS' if not failures else 'FAIL'} ({count - len(failures)} of {count})")
for label in failures:
    print("  failed:", label)
sys.exit(1 if failures else 0)
