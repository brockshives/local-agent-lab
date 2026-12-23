# Switches "My real PC" mode OFF and proves it: stops NOCA's controllers on Windows, their Chromium, the
# temporary SSH service and the address alias, then prints what is still listening. Safe to run when already off.
#   powershell -ExecutionPolicy Bypass -File noca\realpc\realpc-off.ps1
param([switch]$Quiet)
$ErrorActionPreference = 'Continue'
$env:WSL_UTF8 = '1'
function Say($m) { if (-not $Quiet) { Write-Host $m } }
$stage = Join-Path $env:TEMP 'noca-services'
$Root = Split-Path -Parent $PSScriptRoot
$NocaWsl = '/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')

Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -like 'NOCAServices-*' -and $_.State -eq 'Running' } |
    ForEach-Object { Stop-ScheduledTask -TaskName $_.TaskName -ErrorAction SilentlyContinue }
$killed = 0
foreach ($round in 1..3) {
    $procs = Get-CimInstance Win32_Process | Where-Object {
        $_.ExecutablePath -and ($_.ExecutablePath -like "$stage\*" -or $_.ExecutablePath -like 'C:\noca-browsers\*') }
    if (-not $procs) { break }
    foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue; $killed++ }
    Start-Sleep -Milliseconds 700
}
Say "controllers and their Chromium: stopped ($killed process(es) ended)"
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'bridge.ps1') stop | ForEach-Object { Say $_ }
if (((& wsl.exe --list --running --quiet) -join ' ') -match 'noca-operator') {
    Say ((& wsl.exe -d noca-operator -u root -- bash "$NocaWsl/setup/30-realpc-alias.sh" off) -join ' ')
}
$left = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in 2022, 8000, 8001, 8002 -and $_.LocalAddress -notmatch '^(127\.|::1$)' }
$procLeft = Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and ($_.ExecutablePath -like "$stage\*" -or $_.ExecutablePath -like 'C:\noca-browsers\*') }
Say ''
Say 'Check after switching off:'
Say ('  listeners on 2022, 8000, 8001, 8002 (not counting this PC''s own loopback): ' + $(if ($left) { ($left | ForEach-Object { "$($_.LocalAddress):$($_.LocalPort)" }) -join ', ' } else { 'none' }))
Say ('  controller or NOCA Chromium processes: ' + $(if ($procLeft) { ($procLeft | ForEach-Object { $_.Name }) -join ', ' } else { 'none' }))
if ($left -or $procLeft) { exit 1 }
