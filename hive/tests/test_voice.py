"""Offline speech-to-text: does it hear what was said, how fast, and does it stay private and standing?

  python -I tests\\test_voice.py        (run from the hive folder; starts its own copy of the voice service and stops it)

The recordings in voice\\test-audio were spoken by Windows' built-in voice from the .txt files beside them
(a real person's voice was not available to the test). short.webm is the same sentence in the format the
browser records in. The service is started with Hugging Face offline mode on and loads the model from disk.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

HIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICE = os.path.join(HIVE, "voice")
AUDIO = os.path.join(VOICE, "test-audio")
TOKEN = "test-" + str(os.getpid())
sys.stdout.reconfigure(encoding="utf-8")
failures = []


def expect(label, ok, saw=""):
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + (f"\n       {str(saw)[:400]}" if saw != "" else ""))
    if not ok:
        failures.append(label)


def call(path, data=None, token=TOKEN, host=None):
    headers = {"X-Voice-Token": token}
    if host:
        headers["Host"] = host
    try:
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:9495" + path, data=data, headers=headers),
                                    timeout=300) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as exc:
        return exc.code, {}
    except OSError:
        return 0, {}


words = lambda text: re.sub(r"[^a-z0-9 ]", " ", text.lower().replace("n8n", "n eight n")).split()
if call("/health", token="x")[0] != 0:
    print("Something is already listening on 127.0.0.1:9495 (the panel's voice service?). Close the panel's voice "
          "service or the panel, then run this again.")
    sys.exit(3)
log = open(os.path.join(HIVE, "logs", "voice-test.log"), "w", encoding="utf-8")
server = subprocess.Popen([os.path.join(VOICE, "venv", "Scripts", "python.exe"), os.path.join(VOICE, "voice_server.py")],
                          cwd=VOICE, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                          env={**os.environ, "VOICE_TOKEN": TOKEN, "VOICE_PARENT_PID": str(os.getpid())},
                          creationflags=0x08000000)
try:
    began = time.time()
    while time.time() - began < 90 and call("/health")[0] != 200:
        time.sleep(0.5)
    code, health = call("/health")
    expect("the service starts and loads the model from disk, offline", code == 200 and health.get("device") == "cpu",
           f"ready {time.time() - began:.1f} s after launch; model {health.get('model')}, loaded in {health.get('load_s')} s, on the {health.get('device')}")
    expect("a request without the pass token is refused", call("/health", token="nope")[0] == 403)
    expect("a request with another site's Host header is refused", call("/health", host="evil.example:9495")[0] == 403)

    for name, fast, allowed_missing in (("short.wav", False, 0), ("short.webm", False, 0), ("short.webm", True, 1),
                                        ("long.wav", False, 2), ("long.wav", True, 4)):
        audio = open(os.path.join(AUDIO, name), "rb").read()
        said = open(os.path.join(AUDIO, name.split(".")[0] + ".txt"), encoding="utf-8-sig").read().strip()
        code, got = call("/transcribe" + ("?fast=1" if fast else ""), audio)
        heard = got.get("text", "")
        missing = [w for w in words(said) if w not in words(heard)]
        speed = (got.get("audio_s") or 0) / max(got.get("took_s") or 1, 0.01)
        expect(f"{name} ({'quick preview pass' if fast else 'full pass'}): hears the sentence "
               f"(at most {allowed_missing} of {len(words(said))} words wrong)",
               code == 200 and got.get("ok") and len(missing) <= allowed_missing,
               f"{got.get('audio_s')} s of speech in {got.get('took_s')} s = {speed:.0f} times faster than real time; "
               f"words missed: {missing or 'none'}\n       heard: {heard}")
    code, got = call("/transcribe", b"this is not audio at all")
    expect("something that is not audio gets a plain error, not a crash", code == 200 and got.get("ok") is False, got)
    expect("the service is still up afterwards", call("/health")[0] == 200)
    with open(os.path.join(VOICE, "voice_server.py"), encoding="utf-8") as handle:
        source = handle.read()
    expect("offline mode is forced in the service and the model is loaded from the local folder only",
           'os.environ["HF_HUB_OFFLINE"] = "1"' in source and "local_files_only=True" in source)
finally:
    server.terminate()
    log.close()

print("\nRESULT:", "PASS" if not failures else f"FAIL ({len(failures)} of the checks)")
sys.exit(1 if failures else 0)
