#!/bin/bash
# Run as root inside noca-target (stdin). Read-only: why did NOCA's host setup drop the SSH session?
d=/opt/noca/services/0.0.1
echo "== staged files =="; ls -la "$d" | head -40
echo "== noca-host-setup.sh ($(wc -l < "$d/noca-host-setup.sh") lines) =="; cat "$d/noca-host-setup.sh"
echo "== sshd journal, last 40 =="; journalctl -u ssh --no-pager -n 40 2>/dev/null | cut -c1-220
echo "== ssh active? =="; systemctl is-active ssh; ss -ltnH | awk '{print $4}' | grep 2222
echo "== recent apt/dpkg activity =="; tail -n 15 /var/log/apt/history.log 2>/dev/null
echo "== setup logs =="; ls -la "$d"/logs 2>/dev/null; for f in "$d"/logs/*setup* "$d"/*.log; do [ -f "$f" ] && { echo "--- $f"; tail -n 40 "$f"; }; done 2>/dev/null
echo "== memory =="; free -m | head -2
echo "== kernel oom =="; dmesg 2>/dev/null | grep -iE 'oom|killed process' | tail -5
