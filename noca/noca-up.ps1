# Brings the whole NOCA stack up on this PC. Safe to run again: every step checks first.
#   powershell -ExecutionPolicy Bypass -File noca\noca-up.ps1
# What it starts (all on this PC only):
#   1. llama-swap on 127.0.0.1:9292 (if not already running)
#   2. a hidden keep-alive process for each WSL distro (WSL stops a distro when nothing is attached to it)
#   3. the SSH reverse forward that lets the operator reach llama-swap (WSL 127.0.0.1:19292)
#   4. the NOCA gateway and router in the operator distro
#   5. the target desktop (VNC + viewer) and the NOCA controllers in the target distro
param([switch]$Quiet, [switch]$SkipTarget)   # -SkipTarget: do not start the sandbox desktop's controllers (used by real PC mode)
$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'
$Root   = $PSScriptRoot                  # the lab's noca folder
$Lab    = Split-Path -Parent $Root       # the lab folder
$N      = ('/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')) + '/setup/n.sh'
$SshKey = Join-Path $env:USERPROFILE '.ssh\noca_tunnel_ed25519'
$Known  = Join-Path $env:USERPROFILE '.ssh\noca_known_hosts'

function Say($msg) { if (-not $Quiet) { Write-Host $msg } }
function Noca { & wsl.exe -d noca-operator -- bash $N @args }

function Test-Port($port) {
    $c = New-Object Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', $port); $true } catch { $false } finally { $c.Close() }
}

function Start-KeepAlive($distro) {
    $running = Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" |
        Where-Object { $_.CommandLine -like "*-d $distro*sleep infinity*" }
    if ($running) { Say "  keep-alive for $distro already running"; return }
    Start-Process -FilePath wsl.exe -ArgumentList "-d $distro -u root -- sleep infinity" -WindowStyle Hidden
    Say "  keep-alive for $distro started"
}

Say '[1/5] llama-swap'
if (Test-Port 9292) { Say '  already listening on 127.0.0.1:9292' }
else {
    Start-Process -FilePath (Join-Path $Lab 'llama-swap\llama-swap.exe') `
        -ArgumentList '-config',(Join-Path $Lab 'config.yaml'),'-listen','127.0.0.1:9292' `
        -WorkingDirectory $Lab -WindowStyle Minimized
    $t = 0; while (-not (Test-Port 9292) -and $t -lt 20) { Start-Sleep -Milliseconds 500; $t++ }
    if (Test-Port 9292) { Say '  started' } else { throw 'llama-swap did not start on 127.0.0.1:9292' }
}

Say '[2/5] WSL distros'
Start-KeepAlive 'noca-operator'
Start-KeepAlive 'noca-target'
# Wait until both have finished booting.
foreach ($d in 'noca-operator','noca-target') {
    $t = 0
    do { $state = (& wsl.exe -d $d -u root -- systemctl is-system-running 2>$null); Start-Sleep -Seconds 1; $t++ }
    while ($state -notmatch 'running|degraded' -and $t -lt 60)
    Say "  $d : $state"
}

Say '[3/5] llama-swap forward into WSL'
$probe = & wsl.exe -d noca-operator -- curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:19292/v1/models
if ($probe -eq '200') { Say '  forward already up' }
else {
    Get-CimInstance Win32_Process -Filter "Name='ssh.exe'" |
        Where-Object { $_.CommandLine -like '*19292:127.0.0.1:9292*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    $sshArgs = @('-N','-T','-p','2201','-i',$SshKey,'-o','IdentitiesOnly=yes','-o','BatchMode=yes',
        '-o','ExitOnForwardFailure=yes','-o','ServerAliveInterval=30','-o','StrictHostKeyChecking=accept-new',
        '-o',"UserKnownHostsFile=$Known",'-R','127.0.0.1:19292:127.0.0.1:9292','noca@127.0.0.1')
    Start-Process -FilePath "$env:WINDIR\System32\OpenSSH\ssh.exe" -ArgumentList $sshArgs -WindowStyle Hidden `
        -RedirectStandardError (Join-Path $Root 'tunnel.err.log')
    $t = 0
    do { Start-Sleep -Seconds 1; $t++
         $probe = & wsl.exe -d noca-operator -- curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:19292/v1/models
    } while ($probe -ne '200' -and $t -lt 20)
    if ($probe -eq '200') { Say '  forward started' } else { throw "llama-swap forward failed (see $Root\tunnel.err.log)" }
}

Say '[4/5] NOCA gateway and router'
$gw = (Noca gateway status 2>&1 | Out-String)
if ($gw -notmatch 'Status:\s+connected') { Noca gateway start | Out-Null; $gw = (Noca gateway status 2>&1 | Out-String) }
Say ('  gateway: ' + ($(if ($gw -match 'Status:\s+(\S+)') { $Matches[1] } else { 'unknown' })))
$rt = (Noca router status 2>&1 | Out-String)
if ($rt -notmatch 'Status:\s+running') { Noca router start | Out-Null; $rt = (Noca router status 2>&1 | Out-String) }
Say ('  router: ' + ($(if ($rt -match 'Status:\s+(\S+)') { $Matches[1] } else { 'unknown' })))

if ($SkipTarget) { Say '[5/5] sandbox desktop: skipped (real PC mode)'; Say 'Stack is up.'; exit 0 }
Say '[5/5] target desktop and controllers'
# The sandbox's controllers and real PC mode's controllers use the same ports; make sure real PC mode is off.
if (Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like (Join-Path $env:TEMP 'noca-services\*') }) {
    Say '  real PC mode was still on; switching it off first'
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'realpc\realpc-off.ps1') -Quiet
}
$svc = (& wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-target-up) 2>&1
Say "  $svc"
$sudo = (& wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-target-sudo status) 2>&1
Say "  $sudo"
$vms = (Noca vm list 2>&1 | Out-String)
if ($vms -match 'wsl-desktop') {
    # The controllers are started by systemd inside the target (noca-target-up above). NOCA's own "services start"
    # needs sudo there, which is off on purpose, so just wait for them to report ready.
    $ready = '(?s)computer\s+8000.*true\s+true\s+true\s+true.*browser\s+8001.*true\s+true\s+true\s+true.*terminal\s+8002.*true\s+true\s+true\s+true'
    $t = 0
    do { $st = (Noca vm services status wsl-desktop 2>$null | Out-String); if ($st -match $ready) { break }; Start-Sleep -Seconds 3; $t++ } while ($t -lt 20)
    Say ($st.Trim() -replace '(?m)^', '  ')
} else { Say '  target not registered with NOCA yet' }
if ($vms -match 'wsl-desktop' -and $st -notmatch $ready) { Say 'The sandbox controllers did not become ready.'; exit 1 }
Say 'Stack is up.'
