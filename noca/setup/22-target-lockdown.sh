#!/bin/bash
# Run as root inside noca-target (stdin). Safe to run again. Run after every controller install or update.
# Puts the target into the state a model is allowed to run in:
#   - the agent user has no sudo (root here can mount the Windows drives; the plain user cannot)
#   - udisks2 is off, so the other WSL distros' virtual disks cannot be mounted from the desktop
#   - root has no password and cannot log in over SSH
set -euo pipefail
/usr/local/sbin/noca-target-sudo off
systemctl disable --now udisks2.service >/dev/null 2>&1 || true
systemctl mask udisks2.service >/dev/null 2>&1 || true
echo "udisks2: $(systemctl is-enabled udisks2 2>/dev/null) / $(systemctl is-active udisks2 2>/dev/null)"
echo "agent sudo -n: $(su - agent -c 'sudo -n true 2>&1 | head -1' || true)"
echo "agent groups: $(id -nG agent)"
echo "root password: $(passwd -S root | awk '{print $2}') (L = locked)"
echo "Windows drive mounts: $(mount | grep -cE '^[A-Za-z]:' || true)"
echo "interop: $(ls /proc/sys/fs/binfmt_misc/ | grep -c WSLInterop || true)"
