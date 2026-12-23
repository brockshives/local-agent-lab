"""After a config change: load each model through llama-swap (127.0.0.1:9292) and check what is really running.

    python -I tuning\\verify.py [model ...]

For each model: the context the server reports, GPU memory, free system RAM, the thinking flags on its command
line, a multi-step question (thinking on, 32,000-token reply cap) and, for models with vision, a 1920x1080
image question. Appends to verify_results.jsonl next to this script.
"""
import base64, json, os, struct, subprocess, sys, time, urllib.request, zlib

BASE = "http://127.0.0.1:9292"
DEFAULT = ["qwen4", "qwen4-uncensored", "inkling", "inkling-uncensored", "gemma-heretic",
           "qwen4-bigctx", "qwen4-uncensored-bigctx", "gemma-heretic-bigctx", "qwen4-maxctx"]
VISION = {"qwen4", "qwen4-uncensored", "inkling", "inkling-uncensored", "qwen4-bigctx", "qwen4-uncensored-bigctx",
          "qwen4-maxctx"}
Q = ("A train leaves Lincoln at 9:40 am travelling east at 62 mph. A second train leaves Omaha, 58 miles east of "
     "Lincoln, at 10:10 am travelling west toward Lincoln at 48 mph on the same line. At what clock time do they "
     "meet, and how many miles from Lincoln? Give the key steps briefly, then the answer.")


def http(path, body=None, timeout=900):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def gpu():
    return int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True).stdout.strip().splitlines()[0])


def free_ram_gb():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
                         capture_output=True, text=True).stdout.strip()
    return round(int(out) / 1048576, 1)


def png_1080p():
    """A 1920x1080 test picture: left half red, right half blue, a white band across the middle."""
    w, h = 1920, 1080
    rows = []
    for y in range(h):
        if 500 <= y < 580:
            row = b"\xff\xff\xff" * w
        else:
            row = b"\xd0\x20\x20" * (w // 2) + b"\x20\x40\xd0" * (w // 2)
        rows.append(b"\x00" + row)
    raw = zlib.compress(b"".join(rows), 6)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


def main():
    models = sys.argv[1:] or DEFAULT
    img = base64.b64encode(png_1080p()).decode()
    for m in models:
        out = {"model": m, "when": time.strftime("%Y-%m-%d %H:%M:%S")}
        try:
            t0 = time.time()
            r = http("/v1/chat/completions", {"model": m, "messages": [{"role": "user", "content": Q}], "max_tokens": 32000})
            out["first_answer_s"] = round(time.time() - t0, 1)
            msg = r["choices"][0]["message"]
            content = (msg.get("content") or "").strip()
            out["thinking_chars"] = len(msg.get("reasoning_content") or "")
            out["answered"] = len(content) > 20
            flat = content.replace(",", "")
            out["correct"] = ("10:24" in flat or "10:25" in flat) and "46.2" in flat
            out["tok_per_s"] = round(r.get("timings", {}).get("predicted_per_second", 0), 1)
            out["finish"] = r["choices"][0].get("finish_reason")
            run = [x for x in http("/running").get("running", []) if x.get("model") == m]
            cmd = run[0]["cmd"] if run else ""
            out["flags"] = " ".join(p for p in cmd.split(" -m ")[0].split()[5:]) + " | " + \
                " ".join(w for w in cmd.split() if w.startswith(("-c", "-ctk", "-ctv", "-ncmoe", "--reasoning-budget")) or w.isdigit() or w == "q8_0")
            out["budget_message_ok"] = '"I have used my thinking budget.' in cmd or "I have used my thinking budget." in cmd
            props = http(f"/upstream/{m}/props")
            out["n_ctx"] = props.get("default_generation_settings", {}).get("n_ctx")
            out["gpu_mib"] = gpu()
            out["free_ram_gb"] = free_ram_gb()
            if m in VISION:
                t1 = time.time()
                r = http("/v1/chat/completions", {"model": m, "max_tokens": 4000, "messages": [{"role": "user", "content": [
                    {"type": "text", "text": "Describe this picture in one sentence: colours and layout."},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img}}]}]})
                out["image_s"] = round(time.time() - t1, 1)
                out["image_prompt_tokens"] = r.get("usage", {}).get("prompt_tokens")
                out["image_answer"] = (r["choices"][0]["message"].get("content") or "").strip()[:200]
                out["gpu_after_image_mib"] = gpu()
        except Exception as e:
            out["error"] = f"{type(e).__name__}: {e}"
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify_results.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(out) + "\n")
        print(json.dumps(out))
    try:
        http("/unload")
    except Exception:
        pass


if __name__ == "__main__":
    main()
