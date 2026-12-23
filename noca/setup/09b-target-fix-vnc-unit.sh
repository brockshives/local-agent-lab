#!/bin/bash
# Run as root inside noca-target (stdin). One-off: applies the foreground-mode VNC unit that 02-target-base.sh
# now writes (TigerVNC names its PID file after the fully-qualified hostname, which systemd's %H does not match).
set -euo pipefail
u=/etc/systemd/system/noca-vnc.service
sed -i -e 's/^Type=forking$/Type=simple/' -e '/^PIDFile=/d' \
  -e 's|^ExecStart=/usr/bin/vncserver :1 -geometry|ExecStart=/usr/bin/vncserver :1 -fg -geometry|' "$u"
grep -E '^(Type|ExecStart|ExecStop|PIDFile)' "$u"
systemctl stop noca-vnc.service 2>/dev/null || true
pkill -u agent -f Xtigervnc 2>/dev/null || true
sleep 1
systemctl daemon-reload
