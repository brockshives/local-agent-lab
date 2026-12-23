#!/bin/bash
# Run as root inside noca-target (stdin). Read-only look at why the VNC desktop did not start.
echo "== unit status =="; systemctl status noca-vnc.service --no-pager -n 25 2>&1 | tail -n 32
echo "== hostname =="; hostname
echo "== ~agent/.vnc =="; ls -la /home/agent/.vnc/
echo "== last log =="; for f in /home/agent/.vnc/*.log; do echo "--- $f"; tail -n 30 "$f"; done 2>/dev/null
echo "== X processes =="; pgrep -a -u agent 'Xtigervnc|Xvnc|xfce4-session|vncserver' || echo none
echo "== sockets =="; ls -la /tmp/.X11-unix/ 2>/dev/null
