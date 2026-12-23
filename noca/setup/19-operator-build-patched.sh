#!/bin/bash
# Run as the noca user inside noca-operator. Safe to run again.
# DEVIATION FROM STOCK (NOCA issue #68): builds the CLI from tag v0.0.1 with one added line in the embedded
# sandbox policy, "- /dev/shm" under filesystem_policy.read_write. The agent writes its controller token to
# /dev/shm/noca-credentials-<uid> (internal/sandboxcfg/credentials.go), and the stock policy forbids it, so
# "noca sandbox link" always fails on a Linux operator. Nothing else is changed.
set -euo pipefail
GO_VERSION=1.26.12
NOCA_TAG=v0.0.1
GOROOT_DIR="$HOME/go-toolchain/go"
SRC="$HOME/src/NOCA"
OUT="$HOME/noca-patched"

if [ "$("$GOROOT_DIR/bin/go" env GOVERSION 2>/dev/null)" != "go$GO_VERSION" ]; then
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  f="go${GO_VERSION}.linux-amd64.tar.gz"
  curl -fsSL "https://go.dev/dl/$f" -o "$tmp/$f"
  want="$(curl -fsSL 'https://go.dev/dl/?mode=json&include=all' | jq -r --arg f "$f" '.[].files[] | select(.filename==$f) | .sha256')"
  got="$(sha256sum "$tmp/$f" | cut -d' ' -f1)"
  echo "go.dev sha256: $want"; echo "downloaded:    $got"
  [ -n "$want" ] && [ "$want" = "$got" ] || { echo "Go archive checksum mismatch" >&2; exit 1; }
  rm -rf "$HOME/go-toolchain"; mkdir -p "$HOME/go-toolchain"
  tar -C "$HOME/go-toolchain" -xzf "$tmp/$f"
fi
export PATH="$GOROOT_DIR/bin:$PATH"
go version

if [ ! -d "$SRC/.git" ]; then
  mkdir -p "$HOME/src"
  git clone --quiet --branch "$NOCA_TAG" --depth 1 https://github.com/NVIDIA/NOCA.git "$SRC"
fi
cd "$SRC"
git checkout --quiet -- internal/sandboxpkg/assets/policy.yaml
echo "source: $(git describe --tags --always) $(git rev-parse HEAD)"
p=internal/sandboxpkg/assets/policy.yaml
grep -q '^    - /dev/shm$' "$p" || sed -i 's|^    - /dev/null$|    - /dev/null\n    - /dev/shm|' "$p"
echo "== the whole change =="; git --no-pager diff --stat; git --no-pager diff -- "$p"
[ "$(git diff --numstat | wc -l)" = 1 ] && [ "$(git diff --numstat | awk '{print $1"/"$2}')" = "1/0" ] || { echo "unexpected diff" >&2; exit 1; }

mkdir -p "$OUT"
go build -o "$OUT/noca" .
git --no-pager diff > "$OUT/issue-68-policy.patch"
echo "== built =="; "$OUT/noca" version; sha256sum "$OUT/noca"
