#!/bin/bash
# Run as root inside noca-target (stdin). Installs /usr/local/sbin/noca-share, used by the main launcher to
# show ONE chosen Windows folder (or drive) inside the sandbox for the length of a task, then remove it again.
# Only root can do this; the agent user the model runs as cannot mount anything.
set -euo pipefail
cat > /usr/local/sbin/noca-share <<'EOF'
#!/bin/bash
# noca-share on <ro|rw>   (the Windows path is read from standard input)
# noca-share off
# noca-share status
mp=/home/agent/shared
case "${1:-status}" in
  on)
    mode="${2:-ro}"
    IFS= read -r win || true
    win="${win%$'\r'}"; win="${win#$'\xEF\xBB\xBF'}"
    [ -n "$win" ] || { echo "error: no path given"; exit 1; }
    mountpoint -q "$mp" && { umount "$mp" 2>/dev/null || umount -l "$mp"; }
    install -d -o agent -g agent -m 755 "$mp"
    opts="uid=$(id -u agent),gid=$(id -g agent),metadata,umask=022"
    [ "$mode" = rw ] || opts="ro,$opts"
    if mount -t drvfs "$win" "$mp" -o "$opts" 2>/tmp/noca-share.err; then
      echo "mounted $win at $mp ($([ "$mode" = rw ] && echo read-write || echo read-only)), $(ls -A "$mp" 2>/dev/null | wc -l) entries"
    else
      echo "error: $(cat /tmp/noca-share.err)"; rmdir "$mp" 2>/dev/null; exit 1
    fi
    ;;
  off)
    if mountpoint -q "$mp"; then umount "$mp" 2>/dev/null || umount -l "$mp"; fi
    rmdir "$mp" 2>/dev/null || true
    echo "nothing shared"
    ;;
  status)
    if mountpoint -q "$mp"; then findmnt -n -o SOURCE,OPTIONS "$mp" | cut -c1-120; else echo "nothing shared"; fi
    ;;
esac
EOF
chmod 755 /usr/local/sbin/noca-share
/usr/local/sbin/noca-share status
