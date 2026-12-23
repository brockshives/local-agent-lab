#!/bin/bash
# Read-only look at a WSL distro: systemd, users, network mode, reachability.
echo "--- wsl.conf ---"; cat /etc/wsl.conf 2>/dev/null
echo "--- pid1 ---"; ps -p 1 -o comm=
echo "--- os ---"; . /etc/os-release; echo "$PRETTY_NAME"; uname -r
echo "--- systemd ---"; systemctl --version | head -1
echo "--- users (uid >= 1000) ---"; getent passwd | awk -F: '$3>=1000 && $3<65000 {print $1}'
echo "--- net ---"; ip -4 -br addr
echo "--- Windows 127.0.0.1:9292 (llama-swap) ---"
curl -s -o /dev/null -m 5 -w '%{http_code} %{errormsg}\n' http://127.0.0.1:9292/v1/models
echo "--- internet ---"
curl -s -o /dev/null -m 15 -w '%{http_code}\n' https://github.com
echo "--- mounts of Windows drives ---"; mount | grep -E 'drvfs|9p' | awk '{print $1, $3}'
echo "--- interop ---"; ls /proc/sys/fs/binfmt_misc/ 2>/dev/null
