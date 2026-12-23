#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
# Waits until a task stops running (finished, failed, or waiting for an answer/approval), printing each change.
#   t-wait.sh <task-id> [timeout-seconds]
id="${1:?task id}"; limit="${2:-900}"
N=$NOCA_DIR/setup/n.sh
start=$SECONDS; last=""
while :; do
  js="$(bash $N task status local-cua --task-id "$id" 2>/dev/null)"
  state="$(jq -r '.state // "unknown"' <<<"$js" 2>/dev/null)"
  infl="$(jq -r '(.checkpoint.in_flight // []) | join(",")' <<<"$js" 2>/dev/null)"
  used="$(jq -r '.used_requests // 0' <<<"$js" 2>/dev/null)"
  pend="$(jq -r '[(.requests // [])[] | select((.status // .state // "pending") | test("pending|open|waiting"; "i"))] | length' <<<"$js" 2>/dev/null)"
  line="state=$state step=${infl:--} model_requests=$used pending_requests=${pend:-0}"
  if [ "$line" != "$last" ]; then printf '[%4ss] %s\n' "$((SECONDS-start))" "$line"; last="$line"; fi
  case "$state" in running|planning|queued|starting|pending) ;; *) break ;; esac
  [ $((SECONDS-start)) -ge "$limit" ] && { echo "TIMEOUT after ${limit}s (task still $state)"; exit 2; }
  sleep 5
done
echo "final state: $state after $((SECONDS-start))s"
jq '{state, status, requests, final}' <<<"$js"
