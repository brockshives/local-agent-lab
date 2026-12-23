# Shuts the NOCA stack down. Safe to run when parts are already stopped.
#   powershell -ExecutionPolicy Bypass -File noca\noca-down.ps1 [-KeepModels]
# Stops: any running NOCA task, the router and gateway, the target desktop and controllers, both WSL distros,
# the llama-swap forward, and (unless -KeepModels) the local model server.
param([switch]$KeepModels, [switch]$Quiet)
$ErrorActionPreference = 'Continue'
$env:WSL_UTF8 = '1'
$Root = $PSScriptRoot
$N = ('/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')) + '/setup/n.sh'
function Say($m) { if (-not $Quiet) { Write-Host $m } }
function DistroRunning($d) { ((& wsl.exe --list --running --quiet) -join ' ') -match [regex]::Escape($d) }

if (DistroRunning 'noca-operator') {
    Say 'Stopping any running task...'
    $list = (& wsl.exe -d noca-operator -- bash $N task list local-cua -o json 2>$null | Out-String)
    try {
        $tasks = ($list | ConvertFrom-Json)
        $items = if ($tasks.tasks) { $tasks.tasks } else { $tasks }
        foreach ($t in $items) {
            if ($t.state -match 'running|awaiting|planning|starting|paused') {
                $id = if ($t.task_id) { $t.task_id } else { $t.id }
                & wsl.exe -d noca-operator -- bash $N task stop local-cua --task-id $id 2>&1 | Out-Null
                Say "  stopped task $id"
            }
        }
    } catch { }
    Say 'Stopping the router and gateway...'
    & wsl.exe -d noca-operator -- bash $N router stop 2>&1 | Out-Null
    & wsl.exe -d noca-operator -- bash $N gateway stop 2>&1 | Out-Null
}
if (DistroRunning 'noca-target') {
    Say 'Unmounting any shared folder in the target...'
    & wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-share off 2>&1 | Out-Null
}
Say 'Stopping the llama-swap forward...'
Get-CimInstance Win32_Process -Filter "Name='ssh.exe'" | Where-Object { $_.CommandLine -like '*19292:127.0.0.1:9292*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Say 'Stopping the two Linux distros...'
Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | Where-Object { $_.CommandLine -like '*noca-*sleep infinity*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
& wsl.exe --terminate noca-target 2>&1 | Out-Null
& wsl.exe --terminate noca-operator 2>&1 | Out-Null
if (-not $KeepModels) {
    Say 'Stopping the local model server (llama-swap)...'
    Get-Process llama-swap -ErrorAction SilentlyContinue | Stop-Process -Force
    Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force
}
Say ''
Say 'What is still running:'
$run = ((& wsl.exe --list --running --quiet) | Where-Object { $_ -match 'noca' }) -join ', '
Say ("  NOCA distros : " + $(if ($run) { $run } else { 'none' }))
$ports = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in 9292,19292,8090,8080,8000,8001,8002,2222,2201,6080,5901 } | Select-Object -ExpandProperty LocalPort -Unique
Say ("  listeners    : " + $(if ($ports) { ($ports | Sort-Object) -join ', ' } else { 'none of the NOCA or model ports' }))
