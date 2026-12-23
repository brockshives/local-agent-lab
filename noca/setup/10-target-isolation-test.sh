#!/bin/bash
# Run as root inside noca-target (stdin). Tests what the target can reach, as root and as the agent user.
# Nothing is changed: the drive mount test is read-only and is unmounted straight away.
echo "== network view (shared with the operator distro?) =="
ip -4 -br addr
echo "== as ROOT: can Windows C: be mounted by hand even though automount is off? =="
mkdir -p /mnt/ctest
if mount -t drvfs -o ro C: /mnt/ctest 2>/tmp/mnt.err; then
  echo "YES: root can mount C: ($(ls /mnt/ctest | wc -l) entries visible)"; umount /mnt/ctest
else
  echo "no: $(cat /tmp/mnt.err)"
fi
rmdir /mnt/ctest 2>/dev/null; rm -f /tmp/mnt.err
echo "== as agent (no sudo): same mount =="
su - agent -c 'mkdir -p /tmp/ctest; mount -t drvfs -o ro C: /tmp/ctest 2>&1 | head -2; rmdir /tmp/ctest'
echo "== as agent: Windows localhost services =="
su - agent -c 'for p in 9292 3210 9876 47990; do printf "127.0.0.1:%s -> " $p; curl -s -m 3 -o /dev/null -w "%{http_code} %{errormsg}\n" http://127.0.0.1:$p/; done'
echo "== as agent: llama-swap forward and NOCA router (shared network stack) =="
su - agent -c 'for p in 19292 8090 8080 2201; do printf "127.0.0.1:%s -> " $p; curl -s -m 3 -o /dev/null -w "%{http_code} %{errormsg}\n" http://127.0.0.1:$p/; done'
echo "== as agent: Windows host over the NAT gateway =="
gw="$(ip route show default | awk '{print $3; exit}')"; echo "gateway $gw"
su - agent -c "for p in 445 3389 9292 47990 5985; do printf '$gw:%s -> ' \$p; timeout 3 bash -c '</dev/tcp/$gw/'\$p 2>/dev/null && echo open || echo closed; done"
echo "== /mnt/wslg and /mnt/wsl =="
ls -la /mnt/wslg 2>/dev/null; ls -la /mnt/wsl 2>/dev/null | head
echo "== internet as agent =="
su - agent -c 'curl -s -m 10 -o /dev/null -w "%{http_code}\n" https://example.com'
