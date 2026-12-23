#!/bin/bash
# Run as root inside noca-target (stdin). Clears the half-installed chromium-browser stub and installs
# Chromium the way NOCA's own setup does on Ubuntu 24.04 (the snap), showing the real error if it fails.
export DEBIAN_FRONTEND=noninteractive
dpkg --remove --force-remove-reinstreq chromium-browser 2>&1 | tail -2
echo "dpkg audit: $(dpkg --audit | wc -l) lines"
echo "== snapd =="; snap version 2>&1
systemctl is-active snapd snapd.socket 2>&1 | tr '\n' ' '; echo
echo "== snap install chromium =="
timeout 900 snap install chromium 2>&1 | tail -15
echo "snap exit: ${PIPESTATUS[0]}"
snap list 2>&1 | head
ls -la /snap/bin/chromium 2>&1
