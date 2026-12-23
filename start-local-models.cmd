@echo off
rem Starts the local model endpoint (llama-swap) on this PC only: http://127.0.0.1:9292
rem Leave this window open while you use the models. Press Ctrl+C in it to stop.
rem The chat models it serves are the ones in config.yaml, written by setup\render_config.py.

title Local models (llama-swap) - 127.0.0.1:9292
cd /d "%~dp0"
if not exist "%~dp0config.yaml" (
  echo config.yaml is missing. Run setup\install.ps1 in this folder first.
  pause
  exit /b 1
)
echo Local model endpoint: http://127.0.0.1:9292/v1
echo Status page:          http://127.0.0.1:9292/ui/
echo.
"%~dp0llama-swap\llama-swap.exe" -config "%~dp0config.yaml" -listen 127.0.0.1:9292
