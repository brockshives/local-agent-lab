# One-time, needs administrator (you will see a Windows prompt). Safe to run again.
# Adds two Windows Firewall rules for the four ports "My real PC" mode uses:
#   2022  the temporary SSH service (ssh_bridge.py)      8000 desktop   8001 browser   8002 terminal controllers
# Rule 1 lets those ports be reached from this PC's WSL virtual network (172.16.0.0/12) only.
# Rule 2 blocks them from every other address. A block rule outranks any allow rule, including "Tailscale-In",
#        so they stay closed to the home network and the tailnet even though the controllers listen on all addresses.
# Nothing is installed and no other port is touched. To undo: firewall-setup.ps1 -Remove
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$log = Join-Path $PSScriptRoot 'firewall-setup.log'
function Out($m) { $m | Tee-Object -FilePath $log -Append }
"=== $(Get-Date -Format s) firewall-setup $(if ($Remove) { 'REMOVE' } else { 'ADD' }) ===" | Set-Content $log
try {
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $admin) { throw 'not running as administrator' }
    $group = 'NOCA real PC'
    Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    if (-not $Remove) {
        $ports = 2022, 8000, 8001, 8002
        New-NetFirewallRule -DisplayName 'NOCA real PC - allow from WSL on this PC only' -Group $group -Direction Inbound `
            -Action Allow -Protocol TCP -LocalPort $ports -RemoteAddress '172.16.0.0/12' -Profile Any | Out-Null
        New-NetFirewallRule -DisplayName 'NOCA real PC - block everything else' -Group $group -Direction Inbound `
            -Action Block -Protocol TCP -LocalPort $ports -Profile Any `
            -RemoteAddress @('0.0.0.0-126.255.255.255', '128.0.0.0-172.15.255.255', '172.32.0.0-255.255.255.255', '::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff') | Out-Null
    }
    Out 'Rules now in group "NOCA real PC":'
    $rules = Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue
    if (-not $rules) { Out '  (none)' }
    foreach ($r in $rules) {
        $p = $r | Get-NetFirewallPortFilter; $a = $r | Get-NetFirewallAddressFilter
        Out ("  {0} | {1} {2} | TCP {3} | from {4} | profile {5} | enabled {6}" -f $r.DisplayName, $r.Direction, $r.Action, ($p.LocalPort -join ','), ($a.RemoteAddress -join ', '), $r.Profile, $r.Enabled)
    }
    Out 'RESULT: ok'
} catch {
    Out "RESULT: FAILED - $($_.Exception.Message)"
}
