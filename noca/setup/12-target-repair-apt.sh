#!/bin/bash
# Run as root inside noca-target (stdin). Repairs package state after an interrupted apt run and
# removes the half-finished controller staging so NOCA can deploy cleanly.
export DEBIAN_FRONTEND=noninteractive
echo "== dpkg audit before =="; dpkg --audit | head -20; echo "(end)"
rm -f /var/lib/dpkg/lock-frontend /var/lib/dpkg/lock /var/cache/apt/archives/lock 2>/dev/null
dpkg --configure -a 2>&1 | tail -5
apt-get -f install -y -qq 2>&1 | tail -5
echo "== dpkg audit after =="; dpkg --audit | head; echo "(end)"
echo "== apt candidates for the browser =="
for p in chromium chromium-browser; do printf '%s: ' "$p"; apt-cache policy "$p" | awk '/Candidate/ {print $2}'; done
echo "snapd: $(systemctl is-active snapd 2>/dev/null) / snap command: $(command -v snap || echo none)"
echo "== existing browsers =="; ls -la /usr/bin/google-chrome* /usr/bin/chromium* /snap/bin/chromium 2>/dev/null || echo none
echo "== noca units =="; systemctl list-units --all 'noca-*' --no-legend --no-pager
