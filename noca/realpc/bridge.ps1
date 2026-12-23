# Starts or stops the temporary SSH service used by "My real PC" mode, and sets the matching address alias in
# the operator.   bridge.ps1 start | stop | status
param([Parameter(Mandatory = $true)][ValidateSet('start', 'stop', 'status')][string]$Action)
$ErrorActionPreference = 'Continue'
$env:WSL_UTF8 = '1'
$dir = $PSScriptRoot
$Root = Split-Path -Parent $dir
$NocaWsl = '/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')
function Bridge-Proc { Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*ssh_bridge.py*' } }
switch ($Action) {
    'start' {
        Bridge-Proc | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        $gw = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -like '*WSL*' } | Select-Object -First 1).IPAddress
        if (-not $gw) { Write-Host 'No WSL network adapter found (is WSL running?)'; exit 1 }
        # No output redirection here: a redirected child would inherit this script's pipes and keep any caller waiting.
        Start-Process -FilePath (Join-Path $dir 'venv\Scripts\python.exe') -ArgumentList (Join-Path $dir 'ssh_bridge.py'), '--listen', $gw, '--port', '2022' `
            -WorkingDirectory $dir -WindowStyle Hidden
        $t = 0; do { Start-Sleep -Milliseconds 500; $t++; $l = Get-NetTCPConnection -State Listen -LocalPort 2022 -ErrorAction SilentlyContinue } while (-not $l -and $t -lt 20)
        if (-not $l) { Write-Host 'The temporary SSH service did not start:'; Get-Content (Join-Path $dir 'ssh-bridge.log') -Tail 5; exit 1 }
        Write-Host ("temporary SSH service: listening on {0}:2022" -f $gw)
        & wsl.exe -d noca-operator -u root -- bash "$NocaWsl/setup/30-realpc-alias.sh" on
    }
    'stop' {
        Bridge-Proc | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Write-Host 'temporary SSH service: stopped'
    }
    'status' {
        $l = Get-NetTCPConnection -State Listen -LocalPort 2022 -ErrorAction SilentlyContinue
        Write-Host ('temporary SSH service: ' + $(if ($l) { "listening on $($l.LocalAddress):2022" } else { 'not running' }))
    }
}
