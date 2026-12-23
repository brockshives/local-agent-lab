#!/bin/bash
# Run as root inside noca-operator. Safe to run again.
# An sshd on 127.0.0.1:2201 whose only job is to accept one reverse port-forward from Windows:
#   WSL 127.0.0.1:19292  ->  Windows 127.0.0.1:9292 (llama-swap)
# The Windows key can do nothing else: no shell, no other forwards (see the authorized_keys options).
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
PUB="${1:?path to the Windows public key}"
apt-get install -y -qq openssh-server >/dev/null
cat > /etc/ssh/sshd_config.d/00-noca-tunnel.conf <<'EOF'
Port 2201
ListenAddress 127.0.0.1
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
AllowUsers noca
AllowTcpForwarding remote
GatewayPorts no
X11Forwarding no
EOF
systemctl disable --now ssh.socket >/dev/null 2>&1 || true
systemctl daemon-reload
install -d -m 700 -o noca -g noca /home/noca/.ssh
key="$(tr -d '\r' < "$PUB")"
printf 'restrict,port-forwarding,permitlisten="127.0.0.1:19292" %s\n' "$key" > /home/noca/.ssh/authorized_keys
chown noca:noca /home/noca/.ssh/authorized_keys; chmod 600 /home/noca/.ssh/authorized_keys
mkdir -p /run/sshd
sshd -t
systemctl enable ssh >/dev/null 2>&1
systemctl restart ssh
systemctl is-active ssh
ss -ltnp | grep -E ':2201\b'
