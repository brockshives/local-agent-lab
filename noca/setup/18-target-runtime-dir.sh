#!/bin/bash
# Run as root inside noca-target (stdin). Safe to run again.
# Makes /run/user/<uid> one permanent, logind-managed directory (linger) and starts the desktop after it,
# so the desktop's accessibility socket is visible to the NOCA controllers. Without this, an SSH login
# mounts an empty runtime directory over the one the desktop was started with.
set -euo pipefail
TUSER=agent
TUID="$(id -u "$TUSER")"
ctl="$(ls /etc/systemd/system/noca-services-*.service 2>/dev/null | xargs -r -n1 basename | head -1)"

[ -n "$ctl" ] && systemctl stop "$ctl" || true
systemctl stop noca-novnc.service noca-vnc.service || true
pkill -u "$TUSER" -f Xtigervnc 2>/dev/null || true
loginctl terminate-user "$TUSER" 2>/dev/null || true
sleep 2
rm -f /etc/tmpfiles.d/noca-vnc.conf
mountpoint -q "/run/user/$TUID" || rm -rf "/run/user/$TUID"

loginctl enable-linger "$TUSER"
systemctl start "user@$TUID.service"
u=/etc/systemd/system/noca-vnc.service
sed -i -e '/^ExecStartPre=+\/usr\/bin\/systemd-tmpfiles/d' \
       -e "s|^After=network.target systemd-user-sessions.service\$|After=network.target systemd-user-sessions.service user@$TUID.service\nRequires=user@$TUID.service|" "$u"
grep -E '^(After|Requires|Type|ExecStart)' "$u"
systemctl daemon-reload
systemctl start noca-vnc.service noca-novnc.service
sleep 6
echo "== runtime dir =="; findmnt -n -o TARGET,FSTYPE "/run/user/$TUID" || echo "NOT a mount"
echo "linger: $(loginctl show-user "$TUSER" -p Linger --value)"
echo "== at-spi socket, seen from a fresh login of $TUSER =="
su - "$TUSER" -c 'ls -la /run/user/$(id -u)/at-spi/ 2>&1 | tail -n +2'
[ -n "$ctl" ] && systemctl start "$ctl" && sleep 12
echo "== services =="; /usr/local/sbin/noca-target-up
echo "== computer controller: accessibility warning after restart? =="
grep -c 'accessibility bus' /opt/noca/services/0.0.1/logs/computer_controller.log || true
grep -v 'GET /health' /opt/noca/services/0.0.1/logs/computer_controller.log | tail -n 8 | cut -c1-300
