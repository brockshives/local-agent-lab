#!/bin/bash
# Run as root inside the noca-operator distro. Safe to run again.
# Installs operator prerequisites: user, systemd config, Docker engine, cosign v3.1.3, lsof, git, curl.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
OPUSER=noca
COSIGN_VERSION=v3.1.3

echo "== user =="
if ! id "$OPUSER" >/dev/null 2>&1; then
  useradd -m -s /bin/bash "$OPUSER"
  echo "created $OPUSER (no password, no sudo; admin work is done with: wsl -d noca-operator -u root)"
else
  echo "$OPUSER exists"
fi

echo "== /etc/wsl.conf =="
cat > /etc/wsl.conf <<EOF
[boot]
systemd=true

[user]
default=$OPUSER
EOF
cat /etc/wsl.conf

echo "== packages =="
apt-get update -qq
apt-get install -y -qq ca-certificates curl tar git lsof coreutils docker.io dbus-user-session uidmap jq >/dev/null
usermod -aG docker "$OPUSER"
systemctl enable --now docker >/dev/null 2>&1 || true
loginctl enable-linger "$OPUSER"

echo "== cosign $COSIGN_VERSION =="
if /usr/local/bin/cosign version 2>/dev/null | grep -q "GitVersion:.*${COSIGN_VERSION}"; then
  echo "cosign $COSIGN_VERSION already installed"
else
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  base="https://github.com/sigstore/cosign/releases/download/${COSIGN_VERSION}"
  curl -fsSL "$base/cosign-linux-amd64" -o "$tmp/cosign-linux-amd64"
  curl -fsSL "$base/cosign_checksums.txt" -o "$tmp/cosign_checksums.txt"
  ( cd "$tmp" && grep ' cosign-linux-amd64$' cosign_checksums.txt | sha256sum -c - )
  install -m 0755 "$tmp/cosign-linux-amd64" /usr/local/bin/cosign
fi

echo "== versions =="
docker --version
/usr/local/bin/cosign version 2>&1 | grep -E 'GitVersion|Platform'
lsof -v 2>&1 | grep -m1 revision || true
git --version
