"""Add the local models and the launchers' chat agents to the user's OpenCode config.

  python -I setup\\opencode_merge.py [--config <path to opencode.json>] [--dry-run]

Default config: %USERPROFILE%\\.config\\opencode\\opencode.json. Only these keys are written:
  provider.local                         the llama-swap endpoint and the models that are in <lab>\\config.yaml
  provider.tap                           the live-viewer endpoint (only when the coding workers are installed)
  agent.chat-think, chat-fast-qwen, chat, chat-inkling, and worker (worker only with the coding workers)
Everything else in the file is left exactly as it is, and the file is saved as opencode.json.bak-<time>
before it is changed. If the file is not plain JSON (it has comments, say) nothing is written: add the
blocks printed by --dry-run by hand.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.dirname(HERE)


def served_models():
    """{model id: (context per conversation, listed in pickers)} from <lab>\\config.yaml."""
    with open(os.path.join(LAB, "config.yaml"), encoding="utf-8") as handle:
        text = handle.read()
    body = text[text.index("\nmodels:"):]
    found = {}
    for match in re.finditer(r'(?ms)^  "([^"]+)":\s*$(.*?)(?=^  "[^"]+":\s*$|\Z)', body):
        name, block = match.group(1), match.group(2)
        ctx = re.search(r"(?:^|\s)-c (\d+)", block)
        slots = re.search(r"(?:^|\s)-np (\d+)", block)
        context = int(ctx.group(1)) // (int(slots.group(1)) if slots else 1) if ctx else 32768
        found[name] = (context, "unlisted: true" not in block)
    return found


def main():
    args = sys.argv[1:]
    dry = "--dry-run" in args
    path = args[args.index("--config") + 1] if "--config" in args else \
        os.path.join(os.path.expanduser("~"), ".config", "opencode", "opencode.json")
    with open(os.path.join(HERE, "opencode.agents.json"), encoding="utf-8") as handle:
        data = json.load(handle)
    served = served_models()

    local_models = {}
    for name, (context, listed) in served.items():
        if not listed:
            continue
        local_models[name] = {"name": data["model_names"].get(name, name),
                              "limit": {"context": context, "output": 32000 if context >= 65536 else 8192}}
    add_provider = {"local": {"npm": "@ai-sdk/openai-compatible", "name": "Local models (llama-swap)",
                              "options": {"baseURL": "http://127.0.0.1:9292/v1"}, "models": local_models}}
    add_agent = dict(data["agents"])
    if "swarm-inkling" in served:
        add_agent["worker"] = data["worker_agent"]
        add_provider["tap"] = {
            "npm": "@ai-sdk/openai-compatible",
            "name": "Coding workers through the live viewer (127.0.0.1:9393, needs swarm\\tap.mjs running)",
            "options": {"baseURL": "http://127.0.0.1:9393/v1"},
            "models": {"swarm-inkling": {"name": "SWARM workers - Inkling 2 Mini + OpenCode adapter (live view)",
                                         "limit": {"context": served["swarm-inkling"][0], "output": 16000}}}}

    config = {"$schema": "https://opencode.ai/config.json"}
    existed = os.path.exists(path)
    if existed:
        with open(path, encoding="utf-8-sig") as handle:
            raw = handle.read()
        try:
            config = json.loads(raw)
        except ValueError as exc:
            print(f"FAIL {path} is not plain JSON ({exc}); nothing was written. Add these blocks by hand:")
            print(json.dumps({"provider": add_provider, "agent": add_agent}, indent=2))
            return 1
    before = json.dumps(config, sort_keys=True)
    config.setdefault("provider", {}).update(add_provider)
    config.setdefault("agent", {}).update(add_agent)
    print(f"OpenCode config: {path}")
    print("  provider.local models:", ", ".join(local_models))
    print("  agents:", ", ".join(add_agent))
    if json.dumps(config, sort_keys=True) == before:
        print("  already up to date; nothing written")
        return 0
    if dry:
        print("  --dry-run: nothing written")
        return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if existed:
        backup = path + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
        with open(backup, "w", encoding="utf-8", newline="") as handle:
            handle.write(raw)
        print("  the previous file was saved as", os.path.basename(backup))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(config, handle, indent=2)
        handle.write("\n")
    os.replace(tmp, path)
    print("  written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
