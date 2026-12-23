#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
# Runs a noca command as the operator user with the right environment.
# Use from Windows:  wsl -d noca-operator -- bash $NOCA_DIR/setup/n.sh <noca arguments>
export PATH="$HOME/.local/bin:$PATH"
export DOCKER_HOST="unix:///var/run/docker.sock"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"
# The source build that carries the issue #68 policy fix, when present, replaces the stock binary.
if [ -x "$HOME/noca-patched/noca" ] && [ -z "${NOCA_USE_STOCK:-}" ]; then
  exec "$HOME/noca-patched/noca" "$@"
fi
exec noca "$@"
