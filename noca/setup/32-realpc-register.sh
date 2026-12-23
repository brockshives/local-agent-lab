#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
WINUSER="${WINUSER:?set WINUSER to your Windows user name, for example: env WINUSER=alex bash this-script}"
# Run as noca inside noca-operator. Registers this Windows PC as the NOCA target "my-pc" through the temporary
# SSH service (throwaway password, read from the file the service created; it is never printed).
# Needs: ssh_bridge.py running on Windows, 30-realpc-alias.sh on, the sandbox target's controllers stopped.
N=$NOCA_DIR/setup/n.sh
pw=$NOCA_DIR/realpc/ssh-password.txt
[ -s "$pw" ] || { echo "no throwaway password file; start ssh_bridge.py first"; exit 1; }
tr -d '\r\n' < "$pw" | bash $N vm add --kind byovm --os windows --name my-pc --host 10.213.2.1 --port 2022 \
  --user "$WINUSER" --password-stdin --service-tag v0.0.1 2>&1 | grep -v -E 'Downloaded NOCA services package:|Uploaded NOCA services archive:'
echo "vm add exit: ${PIPESTATUS[1]}"
bash $N vm list
