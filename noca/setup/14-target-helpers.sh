#!/bin/bash
# Run as root inside noca-target (stdin). Installs small helper commands used by the Windows launcher,
# because this distro cannot read scripts from D:\ (no Windows drives are mounted in it).
set -euo pipefail
cat > /usr/local/sbin/noca-target-up <<'EOF'
#!/bin/bash
# Starts the desktop (VNC + viewer), sshd and the NOCA controller unit if they are not running; prints their state.
units="ssh noca-vnc noca-novnc"
ctl="$(ls /etc/systemd/system/noca-services-*.service 2>/dev/null | xargs -r -n1 basename | head -1)"
[ -n "$ctl" ] && units="$units $ctl"
for u in $units; do
  systemctl is-active --quiet "$u" || systemctl start "$u" || true
  printf '%s=%s ' "${u%.service}" "$(systemctl is-active "$u")"
done
echo
EOF
cat > /usr/local/sbin/noca-target-sudo <<'EOF'
#!/bin/bash
# noca-target-sudo on|off|status : the agent user's passwordless sudo.
# "on" is only for installing or updating the NOCA controllers. Leave it "off" whenever a model runs:
# root in this distro can mount the Windows drives, the plain agent user cannot.
f=/etc/sudoers.d/90-noca-provision
case "${1:-status}" in
  on)  echo 'agent ALL=(ALL) NOPASSWD:ALL' > "$f"; chmod 440 "$f" ;;
  off) rm -f "$f" ;;
esac
if [ -f "$f" ]; then echo "agent sudo: ON (provisioning mode)"; else echo "agent sudo: off"; fi
EOF
cat > /usr/local/sbin/noca-vnc-password <<'EOF'
#!/bin/bash
cat /root/vnc-password
EOF
chmod 755 /usr/local/sbin/noca-target-up /usr/local/sbin/noca-target-sudo
chmod 700 /usr/local/sbin/noca-vnc-password
/usr/local/sbin/noca-target-up
/usr/local/sbin/noca-target-sudo status
