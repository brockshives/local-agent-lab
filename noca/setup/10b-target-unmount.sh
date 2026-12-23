#!/bin/bash
# Run as root inside noca-target (stdin). Removes any hand-made Windows drive mount and proves none remain.
for m in $(mount | awk '$5 ~ /^(9p|drvfs)$/ && $1 ~ /:/ {print $3}'); do
  echo "unmounting $m"; umount "$m" 2>/dev/null || umount -l "$m"
done
umount -l /mnt/ctest 2>/dev/null; rmdir /mnt/ctest 2>/dev/null
echo "Windows drive mounts now: $(mount | grep -cE '^[A-Za-z]:' || true)"
mount | grep -E '9p|drvfs' | awk '{print $1, $3, $5}'
ls /mnt
