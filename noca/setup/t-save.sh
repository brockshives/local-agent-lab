#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
# Saves a task's status, events and result under noca\runs\<task-id>\ and prints a one-line summary.
#   t-save.sh <task-id> [label]
id="${1:?task id}"; label="${2:-}"
N=$NOCA_DIR/setup/n.sh
SB="${NOCA_SANDBOX:-local-cua}"   # which sandbox: local-cua = the Linux sandbox desktop, real-pc = this Windows PC
out="$NOCA_DIR/runs/$id"; mkdir -p "$out"
bash $N task status "$SB" --task-id "$id" > "$out/status.json" 2>&1
bash $N task events "$SB" --task-id "$id" --limit 1000 -o json > "$out/events.json" 2>"$out/events.err" \
  || bash $N task events "$SB" --task-id "$id" --limit 1000 > "$out/events.json" 2>&1
bash $N task result "$SB" --task-id "$id" > "$out/result.txt" 2>&1
[ -n "$label" ] && printf '%s\n' "$label" > "$out/model.txt"
state="$(jq -r '.state' "$out/status.json" 2>/dev/null)"; st="$(jq -r '.status' "$out/status.json" 2>/dev/null)"
used="$(jq -r '.used_requests' "$out/status.json" 2>/dev/null)"
echo "saved $out : state=$state/$st model_requests=$used events_bytes=$(stat -c %s "$out/events.json")"
