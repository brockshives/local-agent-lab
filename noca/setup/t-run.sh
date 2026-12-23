#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
# Runs one NOCA task from start to finish: start, wait, handle approval requests, resume, save evidence.
#   t-run.sh <task-id> <query-file> <mode> [label] [time-limit-seconds]
# mode:
#   ask       show each tool request and ask on the keyboard: y = approve, n = deny, a = approve all for this run
#   review    approve browser and desktop tool requests automatically, log every one, STOP on a terminal
#             request so a person looks at it (used for the test matrix)
#   preapprove  start the task with --approve-tools (NOCA asks nothing; every tool call runs)
# Everything is saved under noca\runs\<task-id>\ (status.json, events.json, result.txt, approvals.jsonl, run.log).
id="${1:?task id}"; qf="${2:?query file}"; mode="${3:-ask}"; label="${4:-}"; limit="${5:-900}"
N=$NOCA_DIR/setup/n.sh
out="$NOCA_DIR/runs/$id"; mkdir -p "$out"
log() { printf '%s\n' "$*" | tee -a "$out/run.log"; }
status() { bash $N task status local-cua --task-id "$id" 2>/dev/null; }

: > "$out/approvals.jsonl"
[ -n "$label" ] && printf '%s\n' "$label" > "$out/model.txt"
cp "$qf" "$out/query.txt" 2>/dev/null
query="$(tr -d '\r' < "$qf")"
extra=(); [ "$mode" = preapprove ] && extra=(--approve-tools)
t0=$SECONDS; approved=0; denied=0; approve_all=0; last=""
log "task $id | model: ${label:-?} | approvals: $mode"
log "query: $query"
bash $N task start local-cua --task-id "$id" --query "$query" "${extra[@]}" 2>&1 | tee -a "$out/run.log"

while :; do
  js="$(status)"
  state="$(jq -r '.state // "unknown"' <<<"$js" 2>/dev/null)"
  step="$(jq -r '(.checkpoint.in_flight // []) | join(",")' <<<"$js" 2>/dev/null)"
  used="$(jq -r '.used_requests // 0' <<<"$js" 2>/dev/null)"
  line="state=$state step=${step:--} model_requests=$used"
  [ "$line" != "$last" ] && { log "[$(printf '%4s' $((SECONDS-t0)))s] $line"; last="$line"; }

  if [ "$state" = awaiting_feedback ]; then
    while read -r req; do
      [ -z "$req" ] && continue
      rid="$(jq -r '.id' <<<"$req")"
      n="$(jq -r '(.payload.approvals // []) | length' <<<"$req")"
      if [ "$n" = 0 ]; then
        q="$(jq -r '.payload.question // "(no question text)"' <<<"$req")"
        log "  QUESTION from the model: $q"
        if [ "$mode" = ask ]; then read -r -p "  your answer: " ans </dev/tty
        else ans="Continue with the task as written. No further input is available."; fi
        jq -c --arg a "$ans" '{request: .id, question: .payload.question, answer: $a}' <<<"$req" >> "$out/approvals.jsonl"
        bash $N task respond local-cua --task-id "$id" --request-id "$rid" --message "$ans" >>"$out/run.log" 2>&1
        continue
      fi
      summary="$(jq -r '.payload.approvals[] | "    tool=\(.tool) step=\(.step_id) args=\(.args | tostring | .[0:400])"' <<<"$req")"
      log "  APPROVAL REQUEST ($n tool call(s)):"; log "$summary"
      decision=approve
      has_terminal="$(jq -r '[.payload.approvals[] | select(.tool | test("terminal|shell|bash|command_line"; "i"))] | length' <<<"$req")"
      if [ "$mode" = ask ] && [ "$approve_all" = 0 ]; then
        read -r -p "  approve? [y]es / [n]o / [a]ll for this run: " k </dev/tty
        case "$k" in a|A) approve_all=1 ;; y|Y|"") ;; *) decision=deny ;; esac
      elif [ "$mode" = review ] && [ "$has_terminal" != 0 ]; then
        log "  STOPPED: terminal tool requested in review mode. Nothing was approved."
        jq -c '{request: .id, decision: "held-for-review", approvals: .payload.approvals}' <<<"$req" >> "$out/approvals.jsonl"
        bash $NOCA_DIR/setup/t-save.sh "$id" "$label" | tee -a "$out/run.log"
        log "RESULT: held (terminal request) after $((SECONDS-t0))s, approved=$approved denied=$denied"
        exit 3
      fi
      jq -c --arg d "$decision" '{request: .id, decision: $d, approvals: .payload.approvals}' <<<"$req" >> "$out/approvals.jsonl"
      [ "$decision" = approve ] && approved=$((approved+n)) || denied=$((denied+n))
      log "  -> $decision"
      bash $N task respond local-cua --task-id "$id" --request-id "$rid" --decision "$decision" >>"$out/run.log" 2>&1
    done < <(jq -c '(.requests // [])[] | select(.status=="pending")' <<<"$js")
    bash $N task start local-cua --task-id "$id" >>"$out/run.log" 2>&1
    sleep 2; continue
  fi

  case "$state" in running|planning|queued|starting|pending|created|paused) ;; *) break ;; esac
  if [ $((SECONDS-t0)) -ge "$limit" ]; then
    log "TIME LIMIT ${limit}s reached; stopping the task"
    bash $N task stop local-cua --task-id "$id" >>"$out/run.log" 2>&1
    sleep 8; state="timeout($(jq -r '.state' <<<"$(status)"))"; break
  fi
  sleep 4
done

bash $NOCA_DIR/setup/t-save.sh "$id" "$label" >> "$out/run.log" 2>&1
wall=$((SECONDS-t0))
used="$(jq -r '.used_requests // 0' "$out/status.json" 2>/dev/null)"
log "RESULT: state=$state wall=${wall}s model_requests=$used tool_calls_approved=$approved denied=$denied"
log "--- answer ---"
jq -r '.final.conclusion // .final // "no final answer recorded"' "$out/status.json" 2>/dev/null | tee -a "$out/run.log"
printf '{"task":"%s","model":"%s","state":"%s","wall_s":%s,"model_requests":%s,"approved":%s,"denied":%s}\n' \
  "$id" "$label" "$state" "$wall" "${used:-0}" "$approved" "$denied" > "$out/summary.json"
