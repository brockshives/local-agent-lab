#!/bin/bash
# Run as the noca user inside noca-operator. Read-only: why is the sandbox stuck in provisioning?
export DOCKER_HOST=unix:///var/run/docker.sock
echo "== containers =="; docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}' | cut -c1-150
echo "== images =="; docker images --format 'table {{.Repository}}:{{.Tag}}\t{{.ID}}\t{{.Size}}' | head
for c in $(docker ps -a --format '{{.Names}}'); do
  echo "== logs: $c (last 40) =="; docker logs --tail 40 "$c" 2>&1 | cut -c1-300
done
echo "== gateway user service =="; systemctl --user list-units --no-legend --no-pager | grep -iE 'noca|openshell' | cut -c1-150
u="$(systemctl --user list-units --no-legend --no-pager | grep -iE 'openshell|noca.*gateway' | awk '{print $1}' | head -1)"
[ -n "$u" ] && { echo "== $u journal (last 60) =="; journalctl --user -u "$u" --no-pager -n 60 | cut -c1-400; }
echo "== disk =="; df -h / | tail -1
echo "== ~/.noca logs =="; ls -la ~/.noca/*.log ~/.noca/logs 2>/dev/null | head -20
