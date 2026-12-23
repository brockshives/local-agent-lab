#!/bin/bash
# Run as root inside the noca-target distro. Safe to run again.
# Builds the isolated desktop the agent controls, following NOCA's own managed-VM recipe
# (internal/vm/desktop.go: Xfce + TigerVNC on :1 + noVNC), with every listener kept off the LAN.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
TUSER=agent
SSH_PORT=2222

echo "== user =="
if ! id "$TUSER" >/dev/null 2>&1; then
  useradd -m -s /bin/bash "$TUSER"
  echo "created $TUSER"
else
  echo "$TUSER exists"
fi
THOME="$(getent passwd "$TUSER" | cut -d: -f6)"
TUID="$(id -u "$TUSER")"

echo "== /etc/wsl.conf (no Windows drives, no Windows executables) =="
cat > /etc/wsl.conf <<EOF
[boot]
systemd=true

[user]
default=$TUSER

[automount]
enabled=false
mountFsTab=false

[interop]
enabled=false
appendWindowsPath=false
EOF
cat /etc/wsl.conf

echo "== packages =="
apt-get update -qq -o Acquire::Retries=3
apt-get install -y -qq xfce4 xfce4-goodies xfce4-terminal dbus-x11 x11-xserver-utils \
  tigervnc-standalone-server tigervnc-tools novnc python3-websockify build-essential curl git \
  imagemagick lsof maim net-tools python3 python3-pip python3-tk python3-venv scrot xauth xdotool \
  xfce4-screenshooter xterm xdg-utils shared-mime-info desktop-file-utils libglib2.0-bin exo-utils \
  epiphany-browser openssh-server sudo at-spi2-core python3-gi gir1.2-atspi-2.0 >/dev/null
echo "packages installed"

echo "== sshd: password auth, port $SSH_PORT =="
cat > /etc/ssh/sshd_config.d/00-noca-target.conf <<EOF
Port $SSH_PORT
PasswordAuthentication yes
PermitRootLogin no
AllowUsers $TUSER
EOF
# Ubuntu 24.04 uses socket activation for ssh; make the socket follow the configured port.
systemctl disable --now ssh.socket >/dev/null 2>&1 || true
rm -f /etc/systemd/system/ssh.service.d/00-socket.conf /etc/systemd/system/ssh.socket.d/addresses.conf 2>/dev/null || true
systemctl daemon-reload
mkdir -p /run/sshd
sshd -t
systemctl enable ssh >/dev/null 2>&1
systemctl restart ssh

echo "== VNC desktop on :1 (localhost only) =="
install -d -o "$TUSER" -g "$TUSER" -m 700 "$THOME/.vnc"
cat > "$THOME/.vnc/xstartup" <<'EOF'
#!/bin/sh
unset SESSION_MANAGER
unset DBUS_SESSION_BUS_ADDRESS
[ -r "$HOME/.Xresources" ] && xrdb "$HOME/.Xresources"
export DISPLAY=:1
export XAUTHORITY="$HOME/.Xauthority"
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export XDG_SESSION_TYPE=x11
export XDG_SESSION_DESKTOP=xfce
export XDG_CURRENT_DESKTOP=XFCE
export DESKTOP_SESSION=xfce
exec dbus-launch --exit-with-session startxfce4
EOF
chown "$TUSER:$TUSER" "$THOME/.vnc/xstartup"; chmod 0755 "$THOME/.vnc/xstartup"
cat > "$THOME/.vnc/config" <<'EOF'
session=xfce4-session
geometry=1920x1080
depth=24
localhost
alwaysshared
EOF
chown "$TUSER:$TUSER" "$THOME/.vnc/config"; chmod 0644 "$THOME/.vnc/config"
# The runtime directory must be the one logind manages (linger keeps it for the whole uptime). NOCA's recipe
# creates /run/user/<uid> by hand instead; an SSH login then mounts an empty directory over it and the
# controllers cannot see the desktop's accessibility socket.
loginctl enable-linger "$TUSER"

cat > /etc/systemd/system/noca-vnc.service <<EOF
[Unit]
Description=TigerVNC desktop on :1 for NOCA (localhost only)
After=network.target systemd-user-sessions.service user@$TUID.service
Requires=user@$TUID.service
[Service]
Type=simple
User=$TUSER
Group=$TUSER
WorkingDirectory=$THOME
Environment=HOME=$THOME
Environment=USER=$TUSER
Environment=DISPLAY=:1
Environment=XAUTHORITY=$THOME/.Xauthority
Environment=XDG_RUNTIME_DIR=/run/user/$TUID
Environment=XDG_SESSION_TYPE=x11
Environment=XDG_CURRENT_DESKTOP=XFCE
Environment=XDG_SESSION_DESKTOP=xfce
Environment=DESKTOP_SESSION=xfce
ExecStartPre=-/usr/bin/vncserver -kill :1
ExecStart=/usr/bin/vncserver :1 -fg -geometry 1920x1080 -depth 24 -localhost yes
ExecStop=/usr/bin/vncserver -kill :1
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
cat > /etc/systemd/system/noca-novnc.service <<'EOF'
[Unit]
Description=noVNC web desktop for NOCA (localhost only)
After=network.target noca-vnc.service
Requires=noca-vnc.service
[Service]
Type=simple
ExecStart=/usr/bin/websockify --web=/usr/share/novnc 127.0.0.1:6080 localhost:5901
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
cat > /etc/profile.d/noca-display.sh <<EOF
export DISPLAY=:1
export XAUTHORITY=$THOME/.Xauthority
export XDG_SESSION_TYPE=x11
export XDG_CURRENT_DESKTOP=XFCE
export XDG_SESSION_DESKTOP=xfce
export DESKTOP_SESSION=xfce
export XDG_RUNTIME_DIR=/run/user/\$(id -u)
EOF
chmod 0644 /etc/profile.d/noca-display.sh

echo "== default browser for the visible desktop =="
su -s /bin/sh "$TUSER" -c "mkdir -p '$THOME/.config'; xdg-mime default org.gnome.Epiphany.desktop x-scheme-handler/http x-scheme-handler/https text/html" || true

echo "== done: set the password with 03-target-password.sh, then start the desktop =="
systemctl daemon-reload
systemctl --version | head -1
