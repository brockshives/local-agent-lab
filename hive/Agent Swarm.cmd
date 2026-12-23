@echo off
rem Agent Swarm: opens the control panel for the local worker swarm (this folder).
rem Starts the panel server if it is not running, then opens it as its own window.
title Agent Swarm panel
cd /d "%~dp0"
powershell -NoProfile -Command "try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', 9494); $c.Close(); exit 0 } catch { exit 1 }"
if %errorlevel%==0 goto open
rem The panel's server runs in the background with no window (pythonw), so there is nothing to close by
rem accident. What it prints goes to logs\panel.log. It stays until you sign out or restart the PC.
start "" pythonw -I panel.py
powershell -NoProfile -Command "for ($i = 0; $i -lt 40; $i++) { try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', 9494); $c.Close(); exit 0 } catch { Start-Sleep -Milliseconds 250 } }; exit 1"
if errorlevel 1 (
  echo The panel did not start. Look at logs\panel.log in this folder, or run:  python -I panel.py   to see why.
  pause
  exit /b 1
)
:open
set "EDGE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if exist "%EDGE%" (
  start "" "%EDGE%" --app=http://127.0.0.1:9494/ --window-size=1480,1000
) else (
  start "" http://127.0.0.1:9494/
)
