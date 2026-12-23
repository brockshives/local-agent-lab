"""Download the lab's model files from Hugging Face and prove each one is the exact file that was tested.

  python -I setup\\fetch_models.py --profiles swarm,chat      download what is missing, then verify everything
  python -I setup\\fetch_models.py --profiles swarm --verify  verify only, download nothing
  python -I setup\\fetch_models.py --list                     what each profile holds and how big it is

  --models-dir <folder>   where the files go (default: "models_dir" in local.json, else <lab>\\models)
  --only <text>           only files whose name contains this text
  --rehash                hash every file again instead of trusting an earlier check of an unchanged file

setup\\models.lock.json pins every file: the publisher's repository, the exact commit, the size and the
SHA-256. A download goes to "<name>.part" and becomes the real file only when size and hash both match, so
an existing good file is never touched and a broken download is never used. Safe to run again: finished
files are skipped and a partial download carries on where it stopped. No Hugging Face account is needed;
if a publisher ever puts a file behind a login, set the environment variable HF_TOKEN.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(LAB, "hive"))
import paths  # noqa: E402

LOCK = os.path.join(HERE, "models.lock.json")
VERIFIED = os.path.join(HERE, ".verified.json")      # which files were already hashed, so re-runs are quick
AGENT = "model-fetch/1.0"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(16 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def save_verified(cache):
    tmp = VERIFIED + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(cache, handle, indent=1)
    os.replace(tmp, VERIFIED)


def gib(size):
    return f"{size / 2**30:.2f} GiB"


def download(url, part, size):
    """curl with resume, printing progress every 30 seconds. Returns curl's exit code."""
    cmd = ["curl.exe", "-L", "--fail", "--retry", "8", "--retry-delay", "5", "-C", "-", "-sS", "-A", AGENT, "-o", part]
    token = os.environ.get("HF_TOKEN")
    if token:
        cmd += ["-H", f"Authorization: Bearer {token}"]
    proc = subprocess.Popen(cmd + [url])
    started = time.time()
    while True:
        try:
            return proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            have = os.path.getsize(part) if os.path.exists(part) else 0
            print(f"     ... {gib(have)} of {gib(size)} ({100 * have // max(size, 1)}%), "
                  f"{int(time.time() - started)} s", flush=True)


def main():
    args = sys.argv[1:]

    def option(name, default=None):
        if name in args:
            index = args.index(name)
            value = args[index + 1]
            del args[index:index + 2]
            return value
        return default

    models_dir = os.path.abspath(option("--models-dir") or paths.models_dir())
    profiles = [p.strip() for p in (option("--profiles") or "").split(",") if p.strip()]
    only = option("--only")
    verify_only = "--verify" in args
    rehash = "--rehash" in args
    lock = load_json(LOCK, None)
    if not lock:
        print(f"FAIL cannot read {LOCK}")
        return 1

    if "--list" in args:
        for name, about in lock["profiles"].items():
            rows = [row for row in lock["files"] if row["profile"] == name]
            print(f"{name}: {len(rows)} files, {gib(sum(row['size'] for row in rows))}. {about}")
            for row in rows:
                print(f"    {gib(row['size']):>10}  {row['dest']}")
        return 0

    unknown = [p for p in profiles if p not in lock["profiles"]]
    if unknown or not profiles:
        print(f"Give --profiles with one or more of: {', '.join(lock['profiles'])}"
              + (f"  (unknown: {', '.join(unknown)})" if unknown else ""))
        return 2
    wanted = [row for row in lock["files"] if row["profile"] in profiles and (not only or only.lower() in row["dest"].lower())]
    print(f"models folder: {models_dir}")
    print(f"profiles: {', '.join(profiles)}  ({len(wanted)} files, {gib(sum(row['size'] for row in wanted))})", flush=True)

    def dest_of(row):
        return os.path.join(models_dir, row["dest"].replace("/", os.sep))

    missing = [row for row in wanted if not (os.path.exists(dest_of(row)) and os.path.getsize(dest_of(row)) == row["size"])]
    if missing and not verify_only:
        need = sum(row["size"] - (os.path.getsize(dest_of(row) + ".part") if os.path.exists(dest_of(row) + ".part") else 0)
                   for row in missing)
        os.makedirs(models_dir, exist_ok=True)
        free = shutil.disk_usage(models_dir).free
        print(f"to download: {len(missing)} files, {gib(need)}; free on that drive: {gib(free)}", flush=True)
        if free < need + 2 * 2**30:
            print(f"FAIL not enough disk space: EXPECTED at least {gib(need + 2 * 2**30)} free, SAW {gib(free)}. "
                  f"Free some space or pass --models-dir with a folder on a bigger drive.")
            return 1

    cache = load_json(VERIFIED, {})
    failed = 0
    for row in wanted:
        dest = dest_of(row)
        label = row["dest"]
        have = os.path.getsize(dest) if os.path.exists(dest) else -1
        if have != row["size"]:
            if have >= 0:
                print(f"FAIL {label}: EXPECTED {row['size']} bytes, SAW {have}. A file with that name is already there "
                      f"and is not the pinned one; move it away and run this again.", flush=True)
                failed += 1
                continue
            if verify_only:
                print(f"FAIL {label}: EXPECTED the file to be there, SAW nothing (run without --verify to download it)", flush=True)
                failed += 1
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            part = dest + ".part"
            url = f"https://huggingface.co/{row['repo']}/resolve/{row['commit']}/{row['path']}"
            print(f"GET  {label}  {gib(row['size'])}", flush=True)
            code = download(url, part, row["size"])
            got = os.path.getsize(part) if os.path.exists(part) else 0
            if code != 0 or got != row["size"]:
                print(f"FAIL {label}: EXPECTED a complete download of {row['size']} bytes, SAW {got} bytes and curl "
                      f"exit code {code}. Run this again to carry on from where it stopped.", flush=True)
                failed += 1
                continue
            digest = sha256(part)
            if digest != row["sha256"]:
                os.replace(part, dest + ".bad")
                print(f"FAIL {label}: SHA-256 mismatch after download.\n     EXPECTED {row['sha256']}\n     SAW      {digest}\n"
                      f"     Kept as {os.path.basename(dest)}.bad; it is not used. Delete it and run this again.", flush=True)
                failed += 1
                continue
            os.replace(part, dest)
            cache[dest] = {"size": row["size"], "mtime": os.path.getmtime(dest), "sha256": digest}
            save_verified(cache)
            print(f"OK   {label}  downloaded, sha256 matches", flush=True)
            continue
        seen = cache.get(dest)
        if not rehash and seen and seen.get("size") == row["size"] and seen.get("mtime") == os.path.getmtime(dest) \
                and seen.get("sha256") == row["sha256"]:
            print(f"OK   {label}  unchanged since it was last verified", flush=True)
            continue
        digest = sha256(dest)
        if digest != row["sha256"]:
            print(f"FAIL {label}: SHA-256 mismatch.\n     EXPECTED {row['sha256']}\n     SAW      {digest}", flush=True)
            failed += 1
            continue
        cache[dest] = {"size": row["size"], "mtime": os.path.getmtime(dest), "sha256": digest}
        save_verified(cache)
        print(f"OK   {label}  sha256 matches", flush=True)
    print(f"done: {len(wanted) - failed} of {len(wanted)} files verified, {failed} failed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
