#!/bin/bash
# Run as root inside noca-target (stdin). Read-only: are the three NOCA controllers up, and what do their logs say?
stage=/opt/noca/services/0.0.1
unit="$(ls /etc/systemd/system/noca-services-*.service 2>/dev/null | xargs -r -n1 basename | head -1)"
echo "== unit $unit =="; systemctl is-active "$unit"; systemctl show "$unit" -p NRestarts -p ExecMainStatus -p ActiveEnterTimestamp
echo "== listeners 8000-8002, 35427 =="; ss -ltnpH | grep -E ':(8000|8001|8002|35427)\b' | awk '{print $4, $6}'
echo "== processes in the unit =="; systemd-cgls -u "$unit" --no-pager 2>/dev/null | cut -c1-160 | head -20
echo "== unit journal, last 60 =="; journalctl -u "$unit" --no-pager -n 60 2>/dev/null | cut -c1-260
echo "== log files =="; ls -la "$stage/logs" 2>/dev/null
for f in "$stage"/logs/*.log; do [ -f "$f" ] && { echo "--- $f (last 25)"; tail -n 25 "$f" | cut -c1-260; }; done
echo "== health over TLS (no token, expect 401/200, not connection refused) =="
for p in 8000 8001 8002; do printf '%s -> ' $p; curl -sk -m 5 -o /dev/null -w '%{http_code} %{errormsg}\n' "https://127.0.0.1:$p/health"; done
