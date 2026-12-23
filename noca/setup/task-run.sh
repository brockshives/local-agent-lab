#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
# Runs one NOCA task for the main launcher: start, show progress, handle approvals, save evidence, print the answer.
#   task-run.sh <task-id> <query-file> <ask|auto> [label] [time-limit-seconds]
#     ask   each tool request is shown; keys: y approve, n deny, a approve everything else in this run, s stop the task
#     auto  tool requests are approved without asking ("pre-approve"), still logged one by one
# Environment:
#   DENY_PROFILES   comma list of tool groups that are switched OFF for this run: browser_use, terminal_use, computer_use
#                   A request for a switched-off group is denied automatically in both modes.
#   NOCA_NATIVE_PREAPPROVE=1   with mode auto and nothing switched off, let NOCA itself pre-approve (--approve-tools).
# Evidence: noca\runs\<task-id>\  (status.json, events.json, result.txt, approvals.jsonl, run.log, summary.json)
id="${1:?task id}"; qf="${2:?query file}"; mode="${3:-ask}"; label="${4:-}"; limit="${5:-3600}"
N=$NOCA_DIR/setup/n.sh
SB="${NOCA_SANDBOX:-local-cua}"   # which sandbox: local-cua = the Linux sandbox desktop, real-pc = this Windows PC
out="$NOCA_DIR/runs/$id"; mkdir -p "$out"
deny_list=",${DENY_PROFILES:-},"
log() { printf '%s\n' "$*" | tee -a "$out/run.log"; }
status() { bash $N task status "$SB" --task-id "$id" 2>/dev/null; }

: > "$out/approvals.jsonl"
[ -n "$label" ] && printf '%s\n' "$label" > "$out/model.txt"
query="$(tr -d '\r' < "$qf" | sed '1s/^\xEF\xBB\xBF//')"
printf '%s\n' "$query" > "$out/query.txt"
extra=()
[ "$mode" = auto ] && [ "${NOCA_NATIVE_PREAPPROVE:-0}" = 1 ] && [ -z "${DENY_PROFILES:-}" ] && extra=(--approve-tools)
t0=$SECONDS; approved=0; denied=0; approve_all=0; last=""; stopped=0
[ "$mode" = auto ] && approve_all=1
log "Task $id"
log "Model: ${label:-?}"
log "Approvals: $([ "$mode" = auto ] && echo 'pre-approved (every allowed tool call runs without asking)' || echo 'ask each time')"
[ -n "${DENY_PROFILES:-}" ] && log "Switched off for this run: ${DENY_PROFILES}"
log "Task: $query"
log ""
bash $N task start "$SB" --task-id "$id" --query "$query" "${extra[@]}" 2>&1 | tee -a "$out/run.log"

while :; do
  js="$(status)"
  state="$(jq -r '.state // "unknown"' <<<"$js" 2>/dev/null)"
  step="$(jq -r '(.checkpoint.in_flight // []) | join(",")' <<<"$js" 2>/dev/null)"
  used="$(jq -r '.used_requests // 0' <<<"$js" 2>/dev/null)"
  line="$state | step: ${step:--} | model calls: $used"
  [ "$line" != "$last" ] && { log "[$(printf '%4s' $((SECONDS-t0)))s] $line"; last="$line"; }

  if [ "$state" = awaiting_feedback ]; then
    while read -r req; do
      [ -z "$req" ] && continue
      rid="$(jq -r '.id' <<<"$req")"
      n="$(jq -r '(.payload.approvals // []) | length' <<<"$req")"
      if [ "$n" = 0 ]; then
        q="$(jq -r '.payload.question // "(no question text)"' <<<"$req")"
        log "  The model asks: $q"
        if [ "$mode" = ask ]; then read -r -p "  Your answer: " ans </dev/tty
        else ans="Continue with the task as written. No further input is available."; log "  (answered automatically: $ans)"; fi
        jq -c --arg a "$ans" '{request: .id, question: .payload.question, answer: $a}' <<<"$req" >> "$out/approvals.jsonl"
        bash $N task respond "$SB" --task-id "$id" --request-id "$rid" --message "$ans" >>"$out/run.log" 2>&1
        continue
      fi
      log "  The model wants to use $n tool call(s):"
      log "$(jq -r '.payload.approvals[] | "    \(.tool)  \(.args | tostring | .[0:500])"' <<<"$req")"
      decision=approve
      off="$(jq -r --arg d "$deny_list" '[.payload.approvals[] | (.profile // "") as $p | select($p != "" and ($d | contains("," + $p + ",")))] | length' <<<"$req" 2>/dev/null)"
      [ -n "$off" ] || { off=1; log "  (could not read this request; refusing it to be safe)"; }
      if [ "$off" != 0 ]; then
        decision=deny
        log "  -> denied automatically: that tool is switched off for this run"
      elif [ "$approve_all" = 0 ]; then
        read -r -p "  Approve? [y] yes  [n] no  [a] yes to everything else in this run  [s] stop the task: " k </dev/tty
        case "$k" in
          a|A) approve_all=1 ;;
          s|S) decision=deny; stopped=1 ;;
          y|Y|"") ;;
          *) decision=deny ;;
        esac
        log "  -> $decision"
      else
        log "  -> approved"
      fi
      jq -c --arg d "$decision" '{request: .id, decision: $d, approvals: .payload.approvals}' <<<"$req" >> "$out/approvals.jsonl"
      [ "$decision" = approve ] && approved=$((approved+n)) || denied=$((denied+n))
      bash $N task respond "$SB" --task-id "$id" --request-id "$rid" --decision "$decision" >>"$out/run.log" 2>&1
    done < <(jq -c '(.requests // [])[] | select(.status=="pending")' <<<"$js")
    if [ "$stopped" = 1 ]; then
      log "Stopping the task at your request..."
      bash $N task stop "$SB" --task-id "$id" >>"$out/run.log" 2>&1
      sleep 5; state="stopped by you"; break
    fi
    bash $N task start "$SB" --task-id "$id" >>"$out/run.log" 2>&1
    sleep 1; continue
  fi

  case "$state" in running|planning|queued|starting|pending|created|paused) ;; *) break ;; esac
  if [ $((SECONDS-t0)) -ge "$limit" ]; then
    log "Time limit of ${limit}s reached; stopping the task."
    bash $N task stop "$SB" --task-id "$id" >>"$out/run.log" 2>&1
    sleep 8; state="stopped at the time limit"; break
  fi
  sleep 1
done

bash $NOCA_DIR/setup/t-save.sh "$id" "$label" >> "$out/run.log" 2>&1
wall=$((SECONDS-t0))
used="$(jq -r '.used_requests // 0' "$out/status.json" 2>/dev/null)"
log ""
log "Finished: $state | ${wall}s | model calls: $used | tool calls approved: $approved, denied: $denied"
log "----- answer -----"
jq -r 'if .final == null then "No final answer was recorded." else (.final.conclusion // (.final | tostring)) end' "$out/status.json" 2>/dev/null | tee -a "$out/run.log"
log "------------------"
log "Saved in noca/runs/$id in the lab folder"
printf '{"task":"%s","model":"%s","state":"%s","wall_s":%s,"model_requests":%s,"approved":%s,"denied":%s}\n' \
  "$id" "$label" "$state" "$wall" "${used:-0}" "$approved" "$denied" > "$out/summary.json"
