# Switches "My real PC" mode ON: NOCA's three controllers start in your Windows session.
#   powershell -ExecutionPolicy Bypass -File noca\realpc\realpc-on.ps1
# Order: the sandbox desktop's controllers stop (both kinds use ports 8000-8002), the temporary SSH service
# starts just long enough for NOCA to start the Windows controllers, then it stops again.
# The controllers answer only to WSL on this PC (firewall group "NOCA real PC"). Switch off with realpc-off.ps1.
param([switch]$Quiet)
$ErrorActionPreference = 'Continue'
$env:WSL_UTF8 = '1'
$Root = Split-Path -Parent $PSScriptRoot
$N = ('/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')) + '/setup/n.sh'
function Say($m) { if (-not $Quiet) { Write-Host $m } }
function Noca { & wsl.exe -d noca-operator -- bash $N @args }

if (-not (Get-NetFirewallRule -Group 'NOCA real PC' -ErrorAction SilentlyContinue)) {
    Say 'The firewall rules for real PC mode are missing. Run realpc\firewall-setup.ps1 as administrator first.'; exit 1
}
Say 'Stopping the sandbox desktop''s controllers (same ports)...'
& wsl.exe -d noca-target -u root -- bash -c 'systemctl stop noca-services-*.service' 2>&1 | Out-Null
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'bridge.ps1') start | ForEach-Object { Say $_ }
if ($LASTEXITCODE -ne 0) { exit 1 }
$st = (Noca vm services status my-pc 2>&1 | Out-String)
if ($st -notmatch '(?s)computer\s+8000.*true\s+true\s+true\s+true.*browser\s+8001.*true\s+true\s+true\s+true.*terminal\s+8002.*true\s+true\s+true\s+true') {
    Say 'Starting the controllers on Windows...'
    Noca vm services start my-pc 2>&1 | ForEach-Object { Say "  $_" }
    $st = (Noca vm services status my-pc 2>&1 | Out-String)
}
Say ($st.Trim())
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'bridge.ps1') stop | ForEach-Object { Say $_ }
if ($st -notmatch '(?s)computer\s+8000.*true\s+true\s+true\s+true') { Say 'The Windows controllers are not all ready.'; exit 1 }
Say 'Real PC mode is ON.'
