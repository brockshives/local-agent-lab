#!/bin/bash
# Unit test for the "tool switched off" filter used by task-run.sh. Prints PASS/FAIL per case.
filter='[.payload.approvals[] | (.profile // "") as $p | select($p != "" and ($d | contains("," + $p + ",")))] | length'
old='[.payload.approvals[] | select(($d | contains("," + (.profile // "") + ",")) and ((.profile // "") != ""))] | length'
req() { printf '{"payload":{"approvals":[{"tool":"%s","profile":"%s","args":{}}]}}' "$1" "$2"; }
check() { # name, deny list, tool, profile, expected count
  got="$(req "$3" "$4" | jq -r --arg d ",$2," "$filter")"
  was="$(req "$3" "$4" | jq -r --arg d ",$2," "$old" 2>&1)"
  [ "$got" = "$5" ] && r=PASS || r=FAIL
  echo "$r  $1: denied=$got (expected $5; old filter gave: $was)"
}
check "browser allowed when terminal+desktop off" "terminal_use,computer_use" browser browser_use 0
check "terminal denied when terminal+desktop off" "terminal_use,computer_use" task_command terminal_use 1
check "desktop denied when terminal+desktop off"  "terminal_use,computer_use" computer_action computer_use 1
check "nothing denied when nothing is off"        ""                          browser browser_use 0
check "browser denied when only browser off"      "browser_use"               browser browser_use 1
check "no-profile call never auto-denied"         "browser_use,terminal_use"  something "" 0
