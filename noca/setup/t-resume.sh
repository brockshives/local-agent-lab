#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
# Continues an already-started task through the same approve/resume loop as t-run.sh, without starting a new one.
#   t-resume.sh <task-id> <mode> [label] [time-limit-seconds]
id="${1:?task id}"; mode="${2:-ask}"; label="${3:-}"; limit="${4:-900}"
N=$NOCA_DIR/setup/n.sh
out="$NOCA_DIR/runs/$id"; mkdir -p "$out"; touch "$out/approvals.jsonl"
# Reuse t-run.sh's loop by sourcing it with the start step disabled.
sed -e '/^bash \$N task start local-cua --task-id "\$id" --query/d' -e '/^: > "\$out\/approvals.jsonl"$/d' \
    $NOCA_DIR/setup/t-run.sh > /tmp/t-run-resume.$$.sh
qf="$out/query.txt"; [ -f "$qf" ] || { bash $N task status local-cua --task-id "$id" | jq -r '.original_query' > "$qf"; }
bash /tmp/t-run-resume.$$.sh "$id" "$qf" "$mode" "$label" "$limit"; rc=$?
rm -f /tmp/t-run-resume.$$.sh; exit $rc
