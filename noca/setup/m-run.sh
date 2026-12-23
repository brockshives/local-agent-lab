#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
# Test matrix: points both NOCA routes at the given models, then runs the two standard tasks.
#   m-run.sh <label> <planning-model> <general-model> [run-number]
# Approvals stay on ("review" mode: browser/desktop tool calls are approved and logged one by one,
# a terminal request stops the run for a person to look at). Evidence: noca\runs\<label>-<task>-<n>\
label="${1:?label}"; plan="${2:?planning model}"; gen="${3:?general model}"; n="${4:-2}"
N=$NOCA_DIR/setup/n.sh
S=$NOCA_DIR/setup
echo "=== $label: planning=$plan general=$gen ==="
bash $N router route update noca/planning --model "$plan" --timeout 600
bash $N router route update noca/general --model "$gen" --timeout 600
bash $N router route list
desc="$label (planning=$plan, general=$gen)"
bash $S/t-run.sh "$label-shot-$n" $NOCA_DIR/tasks/screenshot.txt review "$desc" 600
echo "exit code: $?"
bash $S/t-run.sh "$label-web-$n" $NOCA_DIR/tasks/websearch.txt review "$desc" 900
echo "exit code: $?"
