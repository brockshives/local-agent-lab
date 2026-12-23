"""A copy of the panel for the window test of Persistent mode: the real panel code and the real page, on its own
port, with its own conversation and job folders in a temporary place, and scripted "models" (persist_fake.py).
No swarm is started and no graphics memory is used. The user's panel, conversation, jobs and start-up list are not touched.

    python -I tests\\persist_panel.py [seconds each scripted step takes, default 0.7]

Started and stopped by tests\\test_persist_ui.mjs. Listens on 127.0.0.1:9496.
"""
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import panel     # noqa: E402
import persist   # noqa: E402
from persist_fake import FakeOps   # noqa: E402

PORT = 9496
PACE = float(sys.argv[1]) if len(sys.argv) > 1 else 0.7
BASE = tempfile.mkdtemp(prefix="hive-persist-ui-")
ON_TRACK = '{"verdict": "on_track", "why": "Two papers are covered; the Kilmarnock Standard and the Ardrossan Herald are not.", "instruction": "Search the Kilmarnock Standard and the Ardrossan Herald for the same years, then put every finding into one list."}'
OFF_TRACK = '{"verdict": "off_track", "why": "The round listed articles about other families named Hartwell in Ohio.", "instruction": "Keep to Ayrshire: drop the Ohio findings and search the Irvine Times."}'
FINISHED = '{"verdict": "finished", "why": "All five papers are covered and one list holds every finding with its source.", "instruction": ""}'
REPORT = ("Seven articles name the Hartwell family in the Ayrshire papers between 1889 and 1897.\n\n## The findings\n\n"
          "| Date | Paper | What it says |\n|---|---|---|\n| 1889-03-02 | Ayr Advertiser | Marriage notice, John Hartwell and Agnes Kerr |\n"
          "| 1893-04-12 | Ayr Advertiser | Sale of the farm at Dalmilling |\n| 1897-11-20 | Kilmarnock Standard | Obituary of John Hartwell |\n\n"
          "The full list is in `all.md`.\n\n## What was done\n\n- Rounds 1 and 2 searched two papers each.\n- Round 3 searched the Irvine Times and put everything into one list.")
never = threading.Event()
# the first job runs four rounds and ends by itself; the second waits in its first round until it is stopped
SCRIPTS = [{"checks": [ON_TRACK, OFF_TRACK, ON_TRACK, FINISHED], "report": REPORT,
            "runs": [{"response": "Two articles were found in the Ayr Advertiser (1889 and 1893), each with its page."},
                     {"response": "Four more were listed, but three are about a family in Ohio.", "fail": ["find-b"]}, {}, {}]},
           {"runs": [{"hold": never}]}, {"runs": [{"hold": never}]}]


class PanelFake(FakeOps):
    def __init__(self, mission):
        FakeOps.__init__(self, panel.JOBS, SCRIPTS.pop(0) if SCRIPTS else {})
        self.mission, self.pace = mission, PACE
    ended = panel.PanelOps.ended
    history = panel.PanelOps.history

    def log(self, text):
        panel.log("persistent job: " + text)


def fake_status():
    swarm = FakeOps(panel.JOBS).swarm()
    return {"up": True, "lineup": "inkling", "agents": 2, "started": time.time(), "servers": {}, "roles": swarm["roles"], "chat_server_model": None}


panel.PORT = PORT
panel.HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
panel.JOBS = os.path.join(BASE, "jobs")
panel.TURNS_FILE = os.path.join(BASE, "conversation.json")
panel.ARCHIVE = os.path.join(BASE, "conversations")
panel.ATTACH = os.path.join(BASE, "attachments")
persist.ROOT = os.path.join(BASE, "persistent")
persist.RUN_NAME = "AgentSwarmPersistentJobTest"
os.makedirs(panel.JOBS, exist_ok=True)
panel.PanelOps = PanelFake
panel.servers.read_state = lambda: FakeOps(panel.JOBS).swarm()
panel.servers.status = fake_status
real_action = panel.action


def action(name, body):
    if name in ("open-mission", "open-folder", "open"):     # must not open a real Explorer window during the test
        return {"ok": True, "opened": False}
    if name == "watch":                                     # nor a viewer window: the real rules, with nothing real behind them
        return panel.watch_computer(where="sandbox", up=False)
    return real_action(name, body)


def no_script(args):
    """The real start-up and job scripts are never run from this copy. (2026-12-22: in a copy whose page could not
    read the swarm's state, the page took the swarm for off, and its own "sending a message starts it" started a
    real four-agent swarm on the graphics card. Whatever the page asks for, this copy starts nothing.)"""
    panel.log("test panel: not run: " + " ".join(str(arg) for arg in args))
    return 1


panel.action = action
panel.run_script = no_script
print(f"test panel on http://127.0.0.1:{PORT}/  (files in {BASE})", flush=True)
sys.exit(panel.main())
