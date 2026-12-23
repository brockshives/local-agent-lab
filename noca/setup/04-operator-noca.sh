#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
# Run as the noca user inside noca-operator. Safe to run again.
# Installs the NOCA CLI from the v0.0.1 release with the release installer (checksum verified by the installer).
# The installer is downloaded to a file and compared with the copy in the tagged source before it runs; nothing is piped to sh.
set -euo pipefail
NOCA_TAG=v0.0.1
REPO_COPY=$NOCA_DIR/repo/scripts/install.sh
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT

curl -fsSL "https://github.com/NVIDIA/NOCA/releases/download/${NOCA_TAG}/install.sh" -o "$tmp/install.sh"
curl -fsSL "https://github.com/NVIDIA/NOCA/releases/download/${NOCA_TAG}/checksums.txt" -o "$tmp/checksums.txt"
echo "== release checksums.txt =="; cat "$tmp/checksums.txt"
echo "== installer vs tagged source (CR stripped) =="
if diff <(tr -d '\r' < "$tmp/install.sh") <(tr -d '\r' < "$REPO_COPY") >/dev/null; then
  echo "release install.sh is identical to scripts/install.sh at $NOCA_TAG"
else
  echo "release install.sh DIFFERS from the tagged source; not running it" >&2
  diff <(tr -d '\r' < "$tmp/install.sh") <(tr -d '\r' < "$REPO_COPY") | head -40 >&2
  exit 1
fi

echo "== install =="
NOCA_INSTALL_VERSION="${NOCA_TAG#v}" sh "$tmp/install.sh"
grep -q 'NOCA env' "$HOME/.profile" 2>/dev/null || cat >> "$HOME/.profile" <<'EOF'

# NOCA env
export PATH="$HOME/.local/bin:$PATH"
export DOCKER_HOST="unix:///var/run/docker.sock"
EOF
export PATH="$HOME/.local/bin:$PATH"
echo "== noca version =="
noca version
sha256sum "$HOME/.local/bin/noca"
