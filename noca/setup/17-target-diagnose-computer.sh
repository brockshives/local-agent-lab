#!/bin/bash
# Run as root inside noca-target (stdin). Read-only: why is the computer controller not "ready"?
stage=/opt/noca/services/0.0.1
echo "== computer_controller.log, everything before the health polling =="
grep -v 'GET /health' "$stage/logs/computer_controller.log" | cut -c1-400 | head -60
echo "== readiness body (with token) =="
tok="$(cat /root/.noca-diag-token 2>/dev/null)"
curl -sk -m 5 https://127.0.0.1:8000/health/ready | head -c 600; echo
curl -sk -m 5 https://127.0.0.1:8000/health | head -c 600; echo
echo "== AT-SPI in the desktop session =="
ls -la /run/user/1000/ 2>/dev/null | head -20
ls -la /run/user/1000/at-spi 2>/dev/null
pgrep -a -u agent 'at-spi|dbus-daemon' | cut -c1-200
echo "== session bus address the desktop uses =="
p="$(pgrep -u agent xfce4-session | head -1)"; tr '\0' '\n' < /proc/$p/environ | grep -E '^(DBUS_SESSION_BUS_ADDRESS|XDG_RUNTIME_DIR|DISPLAY|XDG_SESSION_TYPE|AT_SPI|NO_AT_BRIDGE|GTK_MODULES)='
echo "== controller process environment =="
c="$(pgrep -u agent -f computer_controller | head -1)"; tr '\0' '\n' < /proc/$c/environ | grep -E '^(DBUS_SESSION_BUS_ADDRESS|XDG_RUNTIME_DIR|DISPLAY|XAUTHORITY|XDG_SESSION_TYPE)='
