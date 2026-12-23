#!/bin/bash
# Credential backend for NOCA on the operator. Run twice: first as root (installs packages), then as noca.
# Ubuntu 24.04 has systemd 255, whose systemd-creds has no --user mode, so NOCA's "systemd" backend is not
# available to an unprivileged user here. This sets up the other supported backend: a Secret Service
# (gnome-keyring) "login" collection that a user service unlocks at start, because this distro has no
# graphical login to unlock it. The unlock password is a random value in a file only the noca user can read,
# so the keyring is as protected as that user's home directory, no more.
set -euo pipefail
if [ "$(id -u)" = 0 ]; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get install -y -qq gnome-keyring libsecret-tools >/dev/null
  echo "root part done: gnome-keyring $(dpkg-query -W -f='${Version}' gnome-keyring)"
  exit 0
fi

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"
cfg="$HOME/.config/noca-keyring"
install -d -m 700 "$cfg"
if [ ! -s "$cfg/pw" ]; then
  ( umask 077; head -c 32 /dev/urandom | base64 | tr -d '\n' > "$cfg/pw" )
  echo "generated keyring unlock password file (not shown)"
fi
install -d "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/noca-keyring.service" <<'EOF'
[Unit]
Description=Unlocked Secret Service login collection for NOCA (headless operator)

[Service]
Type=simple
ExecStart=/bin/sh -c 'exec /usr/bin/gnome-keyring-daemon --foreground --replace --unlock --components=secrets < %h/.config/noca-keyring/pw'
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
# Keep the stock D-Bus activated instance (which would start locked) out of the way.
systemctl --user mask gnome-keyring-daemon.service gnome-keyring-daemon.socket >/dev/null 2>&1 || true
systemctl --user daemon-reload
systemctl --user enable noca-keyring.service >/dev/null 2>&1
systemctl --user restart noca-keyring.service
sleep 2
systemctl --user is-active noca-keyring.service
echo "== collections =="
busctl --user call org.freedesktop.secrets /org/freedesktop/secrets org.freedesktop.DBus.Properties Get ss org.freedesktop.Secret.Service Collections
echo "== default alias =="
busctl --user call org.freedesktop.secrets /org/freedesktop/secrets org.freedesktop.Secret.Service ReadAlias s default
echo "== login collection locked? =="
busctl --user get-property org.freedesktop.secrets /org/freedesktop/secrets/collection/login org.freedesktop.Secret.Collection Locked
echo "== round trip with secret-tool =="
printf 'probe-value' | secret-tool store --label='noca setup probe' noca-setup probe
secret-tool lookup noca-setup probe; echo
secret-tool clear noca-setup probe
