"""Watch the computer, and files attached to a message: the panel's side of both. No model, no NOCA, no window opened.

    python -I tests\\test_extras.py        (from the hive folder; the real panel, conversation and attachments are not touched)

The user asked: a Watch the computer button that does not ask for the viewer's password, a Copy button, and
attaching a file to a message. Copy is all in the page (tests\\test_extras_ui.mjs). Checked here:
  A. watching: nothing is opened when the tasks run on the real PC or the sandbox is not up; when it is up the
     window is opened for watching only, with the password; an unreadable password still opens it and says so;
  B. an attached file is kept under attachments\\ and nowhere else whatever its name says, two files of one name
     are both kept, a file that is not text is marked, and an empty or oversized file is refused;
  C. the panel takes a file over its own address only with its pass token.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import panel  # noqa: E402

FAILED = []
TEMP = tempfile.mkdtemp(prefix="hive-extras-")
panel.ATTACH = os.path.join(TEMP, "attachments")
panel.log = lambda text: None


def expect(label, ok, saw=""):
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else f"\n       SAW: {str(saw)[:400]}"))
    if not ok:
        FAILED.append(label)


try:
    print("A. Watch the computer")
    opened = []
    r = panel.watch_computer(where="real-pc", up=True, password="Abc12345", opener=opened.append)
    expect("A. tasks on the real PC: nothing is opened, and it says the tasks are on this screen", not r["ok"] and "real PC" in r["error"] and not opened, (r, opened))
    r = panel.watch_computer(where="sandbox", up=False, password="Abc12345", opener=opened.append)
    expect("A. the sandbox is not running: nothing is opened, and it says when it does run", not r["ok"] and "not running" in r["error"] and "Computer use" in r["error"] and not opened, (r, opened))
    r = panel.watch_computer(where="sandbox", up=True, password="Abc12345", opener=opened.append)
    url = opened[0] if opened else ""
    expect("A. the sandbox is up: one window is opened on this PC's own viewer", r["ok"] and len(opened) == 1 and url.startswith("http://127.0.0.1:6080/vnc.html?"), (r, opened))
    expect("A. it is opened for watching only, connects by itself, and carries the password", "view_only=1" in url and "autoconnect=1" in url and url.endswith("&password=Abc12345"), url)
    expect("A. the note says clicks and keys there do nothing", "watching" in r.get("note", "") and "do nothing" in r.get("note", ""), r)
    opened.clear()
    r = panel.watch_computer(where=None if False else "sandbox", up=True, password="", opener=opened.append)
    expect("A. the password cannot be read: the viewer still opens, without one, and the note says how to get it",
           r["ok"] and len(opened) == 1 and "password" not in opened[0] and "noca-vnc-password" in r["note"], (r, opened))

    def broken(url):
        raise OSError("no browser")
    r = panel.watch_computer(where="sandbox", up=True, password="Abc12345", opener=broken)
    expect("A. a window that cannot be opened is reported, not hidden", not r["ok"] and "no browser" in r["error"], r)

    class Done:
        stdout = "Abc12345; rm -rf /\n"
    keep_run = panel.subprocess.run
    panel.subprocess.run = lambda *a, **k: Done()
    expect("A. a password that is not plain letters and digits is not used", panel.viewer_password() == "", panel.viewer_password())
    Done.stdout = "Qw3rtY99\n"
    expect("A. a plain password is read", panel.viewer_password() == "Qw3rtY99", panel.viewer_password())
    panel.subprocess.run = keep_run
    keep_watch, calls = panel.watch_computer, []
    panel.watch_computer = lambda: calls.append(1) or {"ok": True, "note": "x"}
    expect("A. the page's request reaches it", panel.action("watch", {}) == {"ok": True, "note": "x"} and calls == [1], calls)
    panel.watch_computer = keep_watch

    print("B. a file attached to a message")
    batch = "1797960000000"
    r = panel.save_attachment("notes.txt", batch, "Deliver on the 14th.\nTotal: 318.50\n".encode("utf-8"))
    inside = os.path.realpath(r.get("path", "")).startswith(os.path.realpath(panel.ATTACH) + os.sep)
    expect("B. a text file is kept under attachments, whole, and marked as text the agents can read",
           r["ok"] and inside and r["readable"] and r["name"] == "notes.txt" and open(r["path"], "rb").read().startswith(b"Deliver on the 14th."), r)
    expect("B. it reports the folder, which is what the message gives the foreman", r["folder"] == os.path.dirname(r["path"]) and os.path.isdir(r["folder"]), r)
    r2 = panel.save_attachment("notes.txt", batch, b"second")
    expect("B. a second file of the same name in the same message is kept beside the first", r2["ok"] and r2["name"] == "notes (2).txt" and r2["folder"] == r["folder"]
           and open(r["path"], "rb").read().startswith(b"Deliver"), r2)
    r3 = panel.save_attachment("..\\..\\..\\Windows\\evil.txt", batch, b"x")
    expect("B. a name that tries to climb out of the folder is kept by its last part, inside the folder", r3["ok"] and r3["name"] == "evil.txt" and os.path.dirname(r3["path"]) == r["folder"], r3)
    r4 = panel.save_attachment("C:/Users/x/photo.png", batch, b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + bytes(range(256)) * 4)
    expect("B. a picture is kept but marked as not text", r4["ok"] and r4["name"] == "photo.png" and not r4["readable"], r4)
    r5 = panel.save_attachment("CON.txt", batch, b"x")
    expect("B. a name Windows keeps for a device is changed", r5["ok"] and r5["name"] == "_CON.txt", r5)
    r6 = panel.save_attachment('we?ird:na*me<>|".md', batch, "caf\u00e9 ".encode("utf-8") * 4000)
    expect("B. characters Windows does not allow in a name are replaced, and long text with accents is still text",
           r6["ok"] and not set(r6["name"]) & set('?:*<>|"') and r6["name"].endswith(".md") and r6["readable"], r6)
    before = sorted(os.listdir(r["folder"]))
    expect("B. an empty file is refused", not panel.save_attachment("empty.txt", batch, b"")["ok"])
    keep_max, panel.ATTACH_MAX = panel.ATTACH_MAX, 10
    expect("B. a file over the limit is refused", not panel.save_attachment("big.txt", batch, b"01234567890")["ok"])
    panel.ATTACH_MAX = keep_max
    for bad in ("", "abc", "../../x", "1797960000000/../.."):
        expect(f"B. a batch that is not a number is refused ({bad!r})", not panel.save_attachment("a.txt", bad, b"x")["ok"])
    expect("B. none of the refused files left anything behind", sorted(os.listdir(r["folder"])) == before and os.listdir(panel.ATTACH) == [os.path.basename(r["folder"])],
           (os.listdir(panel.ATTACH), sorted(os.listdir(r["folder"]))))

    print("C. over the panel's own address")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), panel.Handler)
    port = httpd.server_address[1]
    panel.HOSTS = {f"127.0.0.1:{port}"}
    panel.Handler.log_message = lambda *a, **k: None
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def post(path, data, token=panel.TOKEN):
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers={"X-Hive-Token": token, "Content-Type": "application/octet-stream"})
        try:
            with urllib.request.urlopen(request, timeout=10) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as exc:
            return exc.code, {}
    code, body = post("/api/attach?name=list%20of%20papers.csv&batch=1797960000001", b"paper,year\nAyr Advertiser,1889\n")
    expect("C. a file sent with the pass token is kept, with its real name", code == 200 and body.get("ok") and body["name"] == "list of papers.csv"
           and open(body["path"], "rb").read() == b"paper,year\nAyr Advertiser,1889\n", (code, body))
    code, body = post("/api/attach?name=x.txt&batch=1797960000002", b"x", token="wrong")
    expect("C. without the pass token it is refused and nothing is kept", code == 403 and not any("1797960000002" in name for name in os.listdir(panel.ATTACH)), (code, body, os.listdir(panel.ATTACH)))
    code, body = post("/api/attach?name=x.txt&batch=nope", b"x")
    expect("C. a bad batch comes back as a plain refusal, not a crash", code == 200 and body.get("ok") is False, (code, body))
    httpd.shutdown()
finally:
    shutil.rmtree(TEMP, ignore_errors=True)
print("\nALL PASS" if not FAILED else f"\n{len(FAILED)} FAILED")
sys.exit(1 if FAILED else 0)
