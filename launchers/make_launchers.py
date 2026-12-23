"""Writes the chat launchers (batch files) into launchers\\bat. Safe to run again.

  python -I launchers\\make_launchers.py

"Chat - <model>.bat"        thinking ON  (OpenCode agent chat-think)
"Chat (fast) - <model>.bat" thinking OFF
"AI Models - Main.cmd"      the terminal version of the AI Models window

One pair per chat model that is in <lab>\\config.yaml, so only installed models get a launcher. The batch
files find the lab folder from their own location, so the lab can be moved without rewriting them.
launchers\\make-shortcuts.ps1 puts shortcuts to them on the Desktop.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.dirname(HERE)
BAT = os.path.join(HERE, "bat")
MODELS = [  # file label, window title, model id, fast agent
    ("Qwen 4 (stock)", "Qwen 4", "qwen4", "chat-fast-qwen"),
    ("Qwen 4 Uncensored", "Qwen 4 Uncensored", "qwen4-uncensored", "chat-fast-qwen"),
    ("Inkling 2 Mini (stock)", "Inkling 2 Mini", "inkling", "chat-inkling"),
    ("Inkling 2 Mini Uncensored", "Inkling 2 Mini Uncensored", "inkling-uncensored", "chat-inkling"),
    ("Gemma 4 Heretic", "Gemma 4 Heretic", "gemma-heretic", "chat"),
]
TEMPLATE = """@echo off
title {title} - local chat{suffix}
rem Opens OpenCode on the local model "{model}" in plain chat mode (no tools, no file access).
rem {mode_line}
rem Starts the local model server first if it is not already running.
rem Written by launchers\\make_launchers.py; the lab folder is two levels above this file.

curl -s -m 2 http://127.0.0.1:9292/v1/models >nul 2>&1
if not errorlevel 1 goto ready

echo Starting the local model server in a minimized window...
start "Local models (llama-swap)" /min cmd /c "%~dp0..\\..\\start-local-models.cmd"
set tries=0
:wait
timeout /t 2 /nobreak >nul
set /a tries+=1
curl -s -m 2 http://127.0.0.1:9292/v1/models >nul 2>&1
if not errorlevel 1 goto ready
if %tries% lss 30 goto wait
echo The model server did not start. Run start-local-models.cmd in the lab folder by hand to see why.
pause
exit /b 1

:ready
cd /d "%~dp0..\\..\\chat-sandbox"
echo Opening {title}{suffix}. The first answer takes 10 to 30 seconds while the model loads.
echo {echo_line}
echo Only one model fits on the GPU at a time, so chat in one window at a time.
call opencode --model local/{model} --agent {agent}
"""
MAIN = """@echo off
title Local models - main launcher
rem One screen for all the local models: pick the model, flip the switches, press Enter.
rem   thinking on/fast, computer control off/sandbox/real PC, read my drives, approvals, tools.
rem This is the terminal version of the AI Models window. Details: noca\\README.md in the lab folder.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\\..\\noca\\menu\\main-menu.ps1"
"""

try:
    with open(os.path.join(LAB, "config.yaml"), encoding="utf-8") as handle:
        served = set(re.findall(r'(?m)^  "([^"]+)":', handle.read()))
except OSError:
    served = set()
os.makedirs(BAT, exist_ok=True)
os.makedirs(os.path.join(LAB, "chat-sandbox"), exist_ok=True)
with open(os.path.join(BAT, "AI Models - Main.cmd"), "w", newline="\r\n") as f:
    f.write(MAIN)
print("wrote AI Models - Main.cmd")
for label, title, model, fast_agent in MODELS:
    think = os.path.join(BAT, f"Chat - {label}.bat")
    fast = os.path.join(BAT, f"Chat (fast) - {label}.bat")
    if model not in served:
        for stale in (think, fast):
            if os.path.exists(stale):
                os.remove(stale)
        print("not installed, no launcher:", model)
        continue
    with open(think, "w", newline="\r\n") as f:
        f.write(TEMPLATE.format(title=title, suffix="", model=model, agent="chat-think",
                                mode_line="Thinking is ON: the model reasons first, then answers. For instant replies use the \"Chat (fast)\" launcher.",
                                echo_line="Thinking is on: you will see it reason for a few seconds before it answers."))
    with open(fast, "w", newline="\r\n") as f:
        f.write(TEMPLATE.format(title=title, suffix=" (fast)", model=model, agent=fast_agent,
                                mode_line="Thinking is OFF: instant replies, less careful. For better answers use the plain \"Chat\" launcher.",
                                echo_line="Fast mode: thinking is off, so answers are instant but less careful."))
    print("wrote", os.path.basename(think), "and", os.path.basename(fast))
