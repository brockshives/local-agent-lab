#!/bin/bash
NOCA_DIR="${NOCA_DIR:-$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)}"; export NOCA_DIR   # the lab's noca folder, wherever the lab was cloned
WINUSER="${WINUSER:?set WINUSER to your Windows user name, for example: env WINUSER=alex bash this-script}"
# Run as noca inside noca-operator. Checks the temporary SSH service the way NOCA will use it.
S="sshpass -f $NOCA_DIR/realpc/ssh-password.txt ssh -p 2022 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR $WINUSER@10.213.2.1"
echo "--- uname -s (must NOT say Linux) ---"; $S 'uname -s'; echo "exit $?"
echo "--- cmd /c ver ---"; $S 'cmd /c ver'; echo "exit $?"
echo "--- whoami / elevated? ---"; $S 'whoami & net session >nul 2>&1 && echo ELEVATED || echo not elevated'
echo "--- encoded PowerShell (temp dir) ---"
enc="$(printf '%s' 'Write-Output ("TEMP=" + [System.IO.Path]::GetTempPath())' | iconv -t UTF-16LE | base64 -w0)"
$S "powershell -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $enc"; echo "exit $?"
echo "--- stdin passes through ---"; printf 'hello-from-stdin' | $S 'more'; echo; echo "exit $?"
echo "--- exit codes pass through ---"; $S 'cmd /c exit 7'; echo "exit $? (expect 7)"
echo "--- SFTP round trip to /C:/Users/$WINUSER/AppData/Local/Temp ---"
head -c 3000000 /dev/urandom > /tmp/sftp-probe.bin; want="$(sha256sum /tmp/sftp-probe.bin | cut -d' ' -f1)"
printf 'mkdir /C:/Users/'"$WINUSER"'/AppData/Local/Temp/noca-probe\nput /tmp/sftp-probe.bin /C:/Users/'"$WINUSER"'/AppData/Local/Temp/noca-probe/probe.bin\nls -l /C:/Users/'"$WINUSER"'/AppData/Local/Temp/noca-probe\nget /C:/Users/'"$WINUSER"'/AppData/Local/Temp/noca-probe/probe.bin /tmp/sftp-probe.back\nrm /C:/Users/'"$WINUSER"'/AppData/Local/Temp/noca-probe/probe.bin\nrmdir /C:/Users/'"$WINUSER"'/AppData/Local/Temp/noca-probe\n' > /tmp/sftp.batch
sshpass -f $NOCA_DIR/realpc/ssh-password.txt sftp -P 2022 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR $WINUSER@10.213.2.1 < /tmp/sftp.batch 2>&1 | tail -n 8
got="$(sha256sum /tmp/sftp-probe.back 2>/dev/null | cut -d' ' -f1)"
[ "$want" = "$got" ] && echo "SFTP: 3 MB file uploaded and downloaded intact" || echo "SFTP: MISMATCH ($want vs $got)"
rm -f /tmp/sftp-probe.bin /tmp/sftp-probe.back /tmp/sftp.batch
