"""Offline speech-to-text for the Agent Swarm panel's Speak button.

Started by the panel (voice\\venv\\Scripts\\python.exe voice\\voice_server.py); listens on 127.0.0.1:9495 only.

  POST /transcribe        body = recorded audio (webm/opus from the browser, or wav); returns {"ok", "text", ...}
  POST /transcribe?fast=1 quicker, slightly less careful pass, used for the live preview while still speaking
  GET  /health

Nothing leaves this PC: the model is loaded from the models folder with Hugging Face's offline mode forced on, and it
runs on the CPU, so it never competes with a swarm for GPU memory. It stops by itself when the panel that
started it is gone.
"""
import ctypes
import io
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ["HF_HUB_OFFLINE"] = "1"          # never ask Hugging Face for anything
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import gc  # noqa: E402

import av  # noqa: E402
import numpy as np  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 9495
TOKEN = os.environ.get("VOICE_TOKEN", "")
PARENT = int(os.environ.get("VOICE_PARENT_PID", "0") or 0)
sys.path.insert(0, os.path.dirname(HERE))   # paths.py is in the hive folder
import paths  # noqa: E402
MODEL_DIR = os.path.join(paths.models_dir(), "Systran__faster-whisper-small.en")
# Words that a general model tends to mis-spell. Given to the model as context, not as text to output.
HINT = ("Claude, Blender, Godot, Shopify, n8n, GitHub, PowerShell, llama.cpp, Inkling, Gemma, Qwen, NOCA, "
        "Three.js, the swarm, the foreman.")

started = time.time()
MODEL = WhisperModel(MODEL_DIR, device="cpu", compute_type="int8", cpu_threads=8, local_files_only=True)
LOAD_S = round(time.time() - started, 1)
LOCK = threading.Lock()


def decode(audio_bytes):
    """A recording in any format PyAV reads (webm/opus from the browser, wav) -> 16 kHz mono float32 samples.
    Done here, not by faster-whisper's own decoder: faster-whisper 1.2.1 passes PyAV an option
    (metadata_errors) that PyAV 19 no longer accepts, so its decoder fails on every file."""
    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
    fifo = av.audio.fifo.AudioFifo()
    pieces = []

    def resample(frame):
        for out in resampler.resample(frame):
            pieces.append(out.to_ndarray().reshape(-1))

    with av.open(io.BytesIO(audio_bytes), mode="r") as container:
        frames = iter(container.decode(audio=0))
        while True:
            try:
                frame = next(frames)
            except StopIteration:
                break
            except av.error.InvalidDataError:      # a damaged packet: skip it, keep the rest
                continue
            frame.pts = None                       # the timestamps of a growing recording are not needed
            fifo.write(frame)
            if fifo.samples >= 500000:
                resample(fifo.read())
        if fifo.samples > 0:
            resample(fifo.read())
        resample(None)                             # flush
    del resampler
    gc.collect()
    if not pieces:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(pieces).astype(np.float32) / 32768.0


def transcribe(audio_bytes, fast):
    began = time.time()
    samples = decode(audio_bytes)
    if samples.size < 1600:      # under a tenth of a second: nothing to hear
        return {"ok": True, "text": "", "audio_s": round(samples.size / 16000, 1), "took_s": round(time.time() - began, 2)}
    with LOCK:      # one at a time; a live preview that arrives while another runs just waits its turn
        segments, info = MODEL.transcribe(
            samples, language="en", beam_size=1 if fast else 5, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 400}, condition_on_previous_text=False,
            initial_prompt=HINT, temperature=0.0)
        text = " ".join(segment.text.strip() for segment in segments).strip()
    return {"ok": True, "text": text, "audio_s": round(info.duration, 1), "took_s": round(time.time() - began, 2)}


class Handler(BaseHTTPRequestHandler):
    server_version = "hive-voice"

    def log_message(self, *_args):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}") and \
            (not TOKEN or self.headers.get("X-Voice-Token") == TOKEN)

    def do_GET(self):
        if self.path == "/health" and self.allowed():
            return self.reply(200, {"ok": True, "model": os.path.basename(MODEL_DIR), "load_s": LOAD_S, "device": "cpu"})
        self.reply(403, {"ok": False, "error": "forbidden"})

    def do_POST(self):
        if not self.path.startswith("/transcribe") or not self.allowed():
            return self.reply(403, {"ok": False, "error": "forbidden"})
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 60_000_000:
            return self.reply(400, {"ok": False, "error": "no audio, or more than 60 MB of it"})
        audio = self.rfile.read(length)
        try:
            self.reply(200, transcribe(audio, "fast=1" in self.path))
        except Exception as exc:      # bad or empty audio must not take the service down
            self.reply(200, {"ok": False, "error": f"could not read that recording: {exc}"[:300]})


def parent_alive():
    if not PARENT:
        return True
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, PARENT)
    if not handle:
        return False
    code = ctypes.c_ulong()
    ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(handle)
    return code.value == 259


def watch_parent(httpd):
    while parent_alive():
        time.sleep(5)
    httpd.shutdown()


def main():
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print("the voice service is already running")
        return 0
    threading.Thread(target=watch_parent, args=(httpd,), daemon=True).start()
    print(f"voice service ready on 127.0.0.1:{PORT} (model loaded in {LOAD_S} s, CPU)", flush=True)
    httpd.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
