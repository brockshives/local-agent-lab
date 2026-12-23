#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
# Starts a new NOCA task. The query is read from a file so quoting never gets mangled on the way from Windows.
#   t-start.sh <task-id> <query-file> [--approve-tools]
set -euo pipefail
id="${1:?task id}"; qf="${2:?query file}"; shift 2
query="$(tr -d '\r' < "$qf")"
exec bash $NOCA_DIR/setup/n.sh task start local-cua --task-id "$id" --query "$query" "$@"
