#!/bin/bash
# Run as root inside noca-operator. Safe to run again.
# Pins Docker's bridge to a fixed range that cannot collide with WSL's NAT subnet (172.16-31.x, changes per boot).
# 10.213.0.1 is then a stable address, local to the WSL VM, that containers use to reach the target's controllers.
set -euo pipefail
want='{
  "bip": "10.213.0.1/24",
  "default-address-pools": [ { "base": "10.214.0.0/16", "size": 24 } ]
}'
if [ "$(cat /etc/docker/daemon.json 2>/dev/null)" != "$want" ]; then
  printf '%s\n' "$want" > /etc/docker/daemon.json
  systemctl restart docker
fi
systemctl is-active docker
cat /etc/docker/daemon.json
ip -4 -br addr show docker0
docker info --format 'OSType={{.OSType}} Server={{.ServerVersion}} Driver={{.Driver}} Cgroup={{.CgroupVersion}}'
