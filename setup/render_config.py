"""Write <lab>\\config.yaml (what llama-swap serves) from config.template.yaml.

  python -I setup\\render_config.py [--vram-gb N]

{{LAB}} becomes the lab folder and {{MODELS}} the models folder. A model entry is kept only if every file it
names (-m, --mmproj, --lora) exists, so the launchers and OpenCode offer exactly what is installed.

The template's context windows were measured on a 32 GB card. With less than 30 GB of GPU memory (read from
nvidia-smi, or given with --vram-gb) every chat window is written as 32,768 tokens and the long-document
entries are left out. That is the setting the models were first run with, but it has only been measured on
the 32 GB card: on a smaller one, check each model with tuning\\verify.py after it is installed.

An existing config.yaml is saved as config.yaml.bak-<time> first. llama-swap reads the file when it starts,
so restart it after running this.
"""
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(LAB, "hive"))
import paths  # noqa: E402

SMALL_CTX = 32768


def gpu_total_gb():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20).stdout.strip().splitlines()
        return max(float(line) for line in out) / 1024
    except Exception:
        return None


def main():
    args = sys.argv[1:]
    vram = float(args[args.index("--vram-gb") + 1]) if "--vram-gb" in args else gpu_total_gb()
    models_dir = paths.models_dir()
    for name, folder in (("lab", LAB), ("models", models_dir)):
        if " " in folder:
            print(f"FAIL the {name} folder has a space in its path ({folder}); llama-swap command lines cannot hold it. "
                  f"Move it to a path without spaces.")
            return 1
    with open(os.path.join(LAB, "config.template.yaml"), encoding="utf-8") as handle:
        text = handle.read().replace("{{LAB}}", LAB).replace("{{MODELS}}", models_dir)
    lines = text.split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith("models:"))
    head, body = lines[:start + 1], lines[start + 1:]

    blocks, current = [], []          # each block: the comment/blank lines above an entry, then the entry
    for line in body:
        if re.match(r'^  "[^"]+":\s*$', line) and any(re.match(r'^  "[^"]+":\s*$', item) for item in current):
            blocks.append(current)
            current = []
        current.append(line)
    blocks.append(current)
    # comment and blank lines at the end of a block belong to the entry that follows it
    for index in range(len(blocks) - 1):
        tail = []
        while blocks[index] and (not blocks[index][-1].strip() or blocks[index][-1].lstrip().startswith("#")):
            tail.insert(0, blocks[index].pop())
        blocks[index + 1][:0] = tail

    small = vram is not None and vram < 30
    kept, dropped = [], []
    for block in blocks:
        name = next((re.match(r'^  "([^"]+)":', line).group(1) for line in block if re.match(r'^  "[^"]+":', line)), None)
        if name is None:
            continue
        files = re.findall(r"(?:^|\s)(?:-m|--mmproj|--lora)\s+(\S+)", "\n".join(block))
        absent = [f for f in files if not os.path.exists(f)]
        if absent:
            dropped.append((name, "not installed"))
            continue
        if small and not name.startswith("swarm-"):
            if name.endswith(("-bigctx", "-maxctx")):
                dropped.append((name, "needs a 32 GB card"))
                continue
            block = [re.sub(r"(^|\s)-c \d+", rf"\g<1>-c {SMALL_CTX}", line) for line in block]
        kept.append((name, block))
    if not kept:
        print("No chat model files were found in", models_dir, "- nothing to serve. Run setup\\fetch_models.py first.")
        return 1

    out_path = os.path.join(LAB, "config.yaml")
    new_text = "\n".join(head + [line for _, block in kept for line in block]).rstrip("\n") + "\n"
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as handle:
            old_text = handle.read()
        if old_text == new_text:
            print("config.yaml is already up to date:", ", ".join(name for name, _ in kept))
            return 0
        backup = out_path + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
        os.replace(out_path, backup)
        print("the previous config.yaml was saved as", os.path.basename(backup))
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(new_text)
    print(f"wrote {out_path}")
    print("  serving:", ", ".join(name for name, _ in kept))
    for name, why in dropped:
        print(f"  left out: {name} ({why})")
    if vram is None:
        print("  GPU memory could not be read (nvidia-smi); the 32 GB context windows were written as they are.")
    elif small:
        print(f"  This card has {vram:.0f} GB: chat windows were written as {SMALL_CTX} tokens. Qwen 4 35B needs about "
              f"25 GB for itself, so on a card below that it will run partly in system RAM and slowly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
