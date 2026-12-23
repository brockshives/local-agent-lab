#!/bin/bash
# Run as root inside noca-target (stdin). Can the agent user get at the other WSL distros' virtual disks?
echo "== block devices visible in the target =="; lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,RM 2>/dev/null
echo "== device permissions =="; ls -la /dev/sd? 2>/dev/null | awk '{print $1,$3,$4,$NF}'
echo "== agent groups =="; id agent
echo "== as agent: raw read of each disk =="
for d in /dev/sd?; do printf '%s: ' "$d"; su - agent -c "head -c 16 $d >/dev/null 2>&1 && echo READABLE || echo denied"; done
echo "== as agent: mount through udisks (what clicking a Volume icon does) =="
for d in $(lsblk -dn -o NAME,FSTYPE | awk '$2=="ext4"{print "/dev/"$1}'); do
  mp="$(lsblk -n -o MOUNTPOINT "$d" | head -1)"; [ -n "$mp" ] && continue
  printf '%s: ' "$d"; su - agent -c "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/\$(id -u)/bus udisksctl mount --no-user-interaction -b $d 2>&1 | head -2"
done
echo "== anything newly mounted? =="; mount | grep -E '/media|/run/media' || echo "nothing under /media"
echo "== udisks2 / polkit =="; systemctl is-active udisks2 polkit 2>&1 | tr '\n' ' '; echo
