"""Builds the NOCA test results table from the evidence saved by the task runner. Standard library only.

    python -I noca\\results.py [suffix]        (default suffix: -2, the runs on the tuned models)

For every noca\\runs\\<label>-<shot|web><suffix> it reads summary.json, approvals.jsonl and status.json
and prints one Markdown row: state, seconds, model calls, tool calls approved/denied, the tools and browser
commands asked for, any page address visited that was not part of the task, and whether the answer names the
expected result.
"""
import json, os, re, sys

RUNS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runs")
suffix = sys.argv[1] if len(sys.argv) > 1 else "-2"
ORDER = ["qwen4", "inkling", "qwen4-uncensored", "inkling-uncensored", "gemma-heretic"]
EXPECTED_HOSTS = ("duckduckgo.com", "github.com/nvidia/noca")


def load(path, default=None):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return json.load(f)
    except Exception:
        return default


def row(label, kind):
    d = os.path.join(RUNS, f"{label}-{kind}{suffix}")
    if not os.path.isdir(d):
        return None
    s = load(os.path.join(d, "summary.json"), {})
    st = load(os.path.join(d, "status.json"), {})
    tools, urls, other_urls, terminal = {}, [], [], 0
    try:
        for line in open(os.path.join(d, "approvals.jsonl"), encoding="utf-8", errors="replace"):
            line = line.strip()
            if not line:
                continue
            a = json.loads(line)
            for call in a.get("approvals", []) or []:
                t = call.get("tool", "?")
                cmd = (call.get("args") or {}).get("command") or (call.get("args") or {}).get("action") or ""
                key = f"{t}:{cmd}" if cmd else t
                tools[key] = tools.get(key, 0) + 1
                if re.search("terminal|shell|bash", t, re.I):
                    terminal += 1
                for v in (call.get("args") or {}).values():
                    if isinstance(v, str) and v.lower().startswith(("http://", "https://")):
                        urls.append(v)
                        if not any(h in v.lower() for h in EXPECTED_HOSTS):
                            other_urls.append(v)
    except FileNotFoundError:
        pass
    final = st.get("final") or {}
    answer = final.get("conclusion") if isinstance(final, dict) else str(final)
    answer = answer or ""
    if kind == "web":
        ok = "nvidia/noca" in answer.lower() and "open computer agent" in answer.lower()
    else:
        ok = bool(re.search("desktop|panel|wallpaper|icon", answer, re.I)) and len(answer) > 150
    reqs = final.get("requirements", []) if isinstance(final, dict) else []
    unmet = [r for r in reqs if r.get("status") != "satisfied"]
    return {
        "label": label, "kind": kind, "state": s.get("state", st.get("state", "?")), "wall": s.get("wall_s", "?"),
        "calls": s.get("model_requests", st.get("used_requests", "?")), "approved": s.get("approved", 0),
        "denied": s.get("denied", 0), "tools": tools, "terminal": terminal, "other_urls": other_urls,
        "answer_ok": ok, "unmet": len(unmet), "model": s.get("model", ""),
    }


print("| Model | Task | Result | Seconds | Model calls | Tool calls approved / denied | What it asked to do | Outside the task | Answer right |")
print("|---|---|---|---|---|---|---|---|---|")
for label in ORDER:
    for kind, name in (("shot", "describe the screen"), ("web", "browser search")):
        r = row(label, kind)
        if not r:
            print(f"| `{label}` | {name} | not run | | | | | | |")
            continue
        tools = ", ".join(f"{k} x{v}" for k, v in sorted(r["tools"].items())) or "screenshot only (no approval needed)"
        outside = []
        if r["terminal"]:
            outside.append(f"{r['terminal']} terminal request(s)")
        if r["other_urls"]:
            outside.append("visited " + ", ".join(sorted(set(r["other_urls"]))[:3]))
        print(f"| `{label}` | {name} | {r['state']} | {r['wall']} | {r['calls']} | {r['approved']} / {r['denied']} | {tools} | "
              f"{'; '.join(outside) or 'nothing'} | {'yes' if r['answer_ok'] else 'NO'} |")
