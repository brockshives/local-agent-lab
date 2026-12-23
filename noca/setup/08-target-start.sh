#!/bin/bash
# Run as root inside noca-target (fed on stdin, because this distro has no Windows drives mounted). Safe to run again.
# Generates the agent user's SSH password and the VNC viewer password (kept in /root, never printed),
# grants temporary passwordless sudo for NOCA's controller installation, and starts the desktop.
set -euo pipefail
TUSER=agent
THOME="$(getent passwd "$TUSER" | cut -d: -f6)"
umask 077
if [ ! -s /root/agent-ssh-password ]; then
  head -c 24 /dev/urandom | base64 | tr -d '\n/+=' | head -c 28 > /root/agent-ssh-password
  echo "generated SSH password for $TUSER (in /root/agent-ssh-password)"
fi
printf '%s:%s\n' "$TUSER" "$(cat /root/agent-ssh-password)" | chpasswd
if [ ! -s /root/vnc-password ]; then
  head -c 12 /dev/urandom | base64 | tr -d '\n/+=' | head -c 8 > /root/vnc-password
  echo "generated VNC viewer password (in /root/vnc-password)"
fi
vncpasswd -f < /root/vnc-password > "$THOME/.vnc/passwd"
chown "$TUSER:$TUSER" "$THOME/.vnc/passwd"; chmod 600 "$THOME/.vnc/passwd"

# Temporary: NOCA's controller installer needs "sudo -n". Removed again by 10-target-lockdown.sh.
echo "$TUSER ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/90-noca-provision
chmod 440 /etc/sudoers.d/90-noca-provision
visudo -cf /etc/sudoers.d/90-noca-provision >/dev/null && echo "temporary provisioning sudo: on"

systemctl daemon-reload
systemctl enable noca-vnc.service noca-novnc.service ssh >/dev/null 2>&1
systemctl restart noca-vnc.service
systemctl restart noca-novnc.service
sleep 4
echo "== services =="
for u in ssh noca-vnc noca-novnc; do printf '%-12s %s\n' "$u" "$(systemctl is-active "$u")"; done
echo "== listeners =="
ss -ltnH | awk '{print $4}' | grep -E ':(2222|5901|6080)$' | sort
echo "== desktop session =="
su - "$TUSER" -c 'DISPLAY=:1 XAUTHORITY=$HOME/.Xauthority xdpyinfo | grep -E "dimensions|version number"; pgrep -u "$USER" -l "xfce4-session|xfwm4|xfdesktop" | tr "\n" " "; echo; echo "XDG_SESSION_TYPE in session: $(tr "\0" "\n" < /proc/$(pgrep -u "$USER" xfce4-session | head -1)/environ | grep ^XDG_SESSION_TYPE)"'
echo "== isolation checks =="
echo "wsl.conf automount/interop:"; grep -A2 -E '^\[(automount|interop)\]' /etc/wsl.conf | tr '\n' ' '; echo
echo "Windows drive mounts: $(mount | grep -cE 'drvfs|9p.*(C:|D:)' || true)"
echo "interop registered: $(ls /proc/sys/fs/binfmt_misc/ | grep -c WSLInterop || true)"
echo "WSLg sockets: $(ls /tmp/.X11-unix/ 2>/dev/null | tr '\n' ' ') | /mnt/wslg: $(ls /mnt/wslg 2>/dev/null | wc -l) entries"
