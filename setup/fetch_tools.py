"""Download llama.cpp and llama-swap (official release archives from GitHub), verify them, unpack them.

  python -I setup\\fetch_tools.py --profiles swarm,chat

setup\\tools.lock.json pins each archive: its link, size and SHA-256. An archive is unpacked only when both
match. Archives are kept in <lab>\\_downloads. Safe to run again: a tool already unpacked from the same
archive is skipped. Nothing is installed system-wide and nothing is run.
"""
import hashlib
import json
import os
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.dirname(HERE)
AGENT = "tool-fetch/1.0"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(8 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    args = sys.argv[1:]
    profiles = args[args.index("--profiles") + 1].split(",") if "--profiles" in args else ["swarm", "chat"]
    with open(os.path.join(HERE, "tools.lock.json"), encoding="utf-8") as handle:
        tools = json.load(handle)["tools"]
    downloads = os.path.join(LAB, "_downloads")
    os.makedirs(downloads, exist_ok=True)
    failed = 0
    for tool in tools:
        if tool["profile"] not in profiles:
            continue
        target = os.path.join(LAB, tool["extract_to"])
        marker = os.path.join(target, ".installed-" + tool["sha256"][:16] + ".json")
        label = f"{tool['name']} {tool['version']}"
        if os.path.exists(marker):
            print(f"OK   {label}  already unpacked in {tool['extract_to']}", flush=True)
            continue
        archive = os.path.join(downloads, os.path.basename(tool["url"]))
        if not (os.path.exists(archive) and os.path.getsize(archive) == tool["size"]):
            print(f"GET  {label}  {tool['size'] / 2**20:.0f} MB", flush=True)
            code = subprocess.run(["curl.exe", "-L", "--fail", "--retry", "5", "--retry-delay", "5", "-C", "-", "-sS",
                                   "-A", AGENT, "-o", archive, tool["url"]]).returncode
            got = os.path.getsize(archive) if os.path.exists(archive) else 0
            if code != 0 or got != tool["size"]:
                print(f"FAIL {label}: EXPECTED a complete download of {tool['size']} bytes, SAW {got} bytes and curl "
                      f"exit code {code}. Run this again.", flush=True)
                failed += 1
                continue
        digest = sha256(archive)
        if digest != tool["sha256"]:
            print(f"FAIL {label}: SHA-256 mismatch.\n     EXPECTED {tool['sha256']}\n     SAW      {digest}\n"
                  f"     Delete {archive} and run this again. Nothing was unpacked.", flush=True)
            failed += 1
            continue
        os.makedirs(target, exist_ok=True)
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.namelist():      # refuse an archive that tries to write outside its folder
                full = os.path.abspath(os.path.join(target, member))
                if not full.startswith(os.path.abspath(target) + os.sep) and full != os.path.abspath(target):
                    print(f"FAIL {label}: the archive holds a path outside its folder ({member}). Nothing was unpacked.")
                    return 1
            bundle.extractall(target)
        with open(marker, "w", encoding="utf-8") as handle:
            json.dump({"name": tool["name"], "version": tool["version"], "sha256": tool["sha256"]}, handle)
        print(f"OK   {label}  sha256 matches, unpacked to {tool['extract_to']}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
