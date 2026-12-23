# Main launcher for the local models: one screen, every switch visible, Enter to go.
# Started by the Desktop file "AI Models - Main.cmd". Settings are remembered in state.json next to this file.
# Details and what each switch exposes: noca\README.md in the lab folder
param([switch]$ShowOnce, [switch]$Go, [string]$TaskFile, [string]$Do, [switch]$DryRun)
# -ShowOnce: print the menu once and exit.  -Go: launch with the saved settings and exit (used by the window
# launcher, which passes the task text in -TaskFile).  -Do viewer|stop|status|shutdown: one action, then exit.
$ErrorActionPreference = 'Continue'
$env:WSL_UTF8 = '1'
$Here      = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root      = Split-Path -Parent $Here     # the lab's noca folder
$Lab       = Split-Path -Parent $Root     # the lab folder: config.yaml, llama-swap, launchers ...
$NocaWsl   = '/mnt/' + $Root.Substring(0, 1).ToLower() + ($Root.Substring(2) -replace '\\', '/')   # the noca folder as WSL sees it
$StateFile = Join-Path $Here 'state.json'
if ($env:NOCA_GUI_STATE) { $StateFile = $env:NOCA_GUI_STATE }   # tests only: use other settings without touching the saved ones
$N         = "$NocaWsl/setup/n.sh"
$Utf8      = New-Object Text.UTF8Encoding $false

$Models = @(
    @{ id = 'qwen4';              label = 'Qwen 4';                    kind = 'stock';      eyes = $true;  fast = 'qwen'    },
    @{ id = 'inkling';            label = 'Inkling 2 Mini';            kind = 'stock';      eyes = $true;  fast = 'inkling' },
    @{ id = 'qwen4-uncensored';   label = 'Qwen 4 Uncensored';         kind = 'uncensored'; eyes = $true;  fast = 'qwen'    },
    @{ id = 'inkling-uncensored'; label = 'Inkling 2 Mini Uncensored'; kind = 'uncensored'; eyes = $true;  fast = 'inkling' },
    @{ id = 'gemma-heretic';      label = 'Gemma 4 Heretic';           kind = 'uncensored'; eyes = $false; fast = 'plain'   }
)

# Only models that are installed are offered: the ones setup\render_config.py wrote into config.yaml.
$ConfigText = if (Test-Path (Join-Path $Lab 'config.yaml')) { Get-Content (Join-Path $Lab 'config.yaml') -Raw } else { '' }
$Models = @($Models | Where-Object { $ConfigText -match ('(?m)^  "' + [regex]::Escape($_.id) + '":') })
if (-not $Models.Count) { Write-Host 'No chat models are installed yet. Run setup\install.ps1 in the lab folder first.' -ForegroundColor Yellow; return }

# ---------- state ----------
$S = @{ model = 'qwen4'; thinking = 'on'; control = 'off'; files = 'off'; folder = ''; drive = 'C'; access = 'ro'
        approvals = 'ask'; browser = $true; terminal = $true; desktop = $true; how = 'task'; lastTask = ''; lastSandbox = 'local-cua' }
if (Test-Path $StateFile) {
    try { $saved = Get-Content $StateFile -Raw | ConvertFrom-Json
          foreach ($p in $saved.PSObject.Properties) { if ($S.ContainsKey($p.Name)) { $S[$p.Name] = $p.Value } } } catch { }
}
if (-not ($Models | Where-Object { $_.id -eq $S.model })) { $S.model = $Models[0].id }   # the saved model is not installed here
function Save-State { [IO.File]::WriteAllText($StateFile, ($S | ConvertTo-Json), $Utf8) }
function Model { $Models | Where-Object { $_.id -eq $S.model } | Select-Object -First 1 }

# ---------- helpers ----------
function Test-Port($port) {
    $c = New-Object Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', $port); $true } catch { $false } finally { $c.Close() }
}
function Noca { & wsl.exe -d noca-operator -- bash $N @args }
function Stack-Up {
    [bool](Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | Where-Object { $_.CommandLine -like '*noca-operator*sleep infinity*' })
}
function Noca-Installed {
    $d = ((& wsl.exe --list --quiet 2>$null) -join ' ')
    if ($d -match 'noca-operator' -and $d -match 'noca-target') { return $true }
    Write-Host 'Computer control is not set up on this PC yet: it needs the two NOCA Linux distros.' -ForegroundColor Yellow
    Write-Host 'See noca\SETUP-NOCA.md in the lab folder, or ask Claude Code to follow it. Plain chat works without it.'
    Pause-Menu; return $false
}
function Loaded-Model {
    if (-not (Test-Port 9292)) { return 'model server not running' }
    try { $r = (Invoke-RestMethod http://127.0.0.1:9292/running -TimeoutSec 3).running
          if ($r) { ($r | ForEach-Object { $_.model }) -join ', ' } else { 'model server running, nothing loaded' } }
    catch { 'model server running' }
}
function Pause-Menu { Write-Host ''; Write-Host 'Press any key to go back to the menu...' -ForegroundColor DarkGray; [void][Console]::ReadKey($true) }
function Ensure-Models {
    if (Test-Port 9292) { return $true }
    Write-Host 'Starting the local model server...'
    Start-Process -FilePath (Join-Path $Lab 'llama-swap\llama-swap.exe') -ArgumentList '-config',(Join-Path $Lab 'config.yaml'),'-listen','127.0.0.1:9292' -WorkingDirectory $Lab -WindowStyle Minimized
    $t = 0; while (-not (Test-Port 9292) -and $t -lt 30) { Start-Sleep -Milliseconds 500; $t++ }
    Test-Port 9292
}
function Files-Text {
    switch ($S.files) {
        'off'    { 'OFF' }
        'folder' { if ($S.folder) { "folder  $($S.folder)" } else { 'folder  (none picked yet: press P)' } }
        'drive'  { "whole drive  $($S.drive):\" }
    }
}
function Shared-Path {
    switch ($S.files) { 'folder' { $S.folder } 'drive' { "$($S.drive):\" } default { '' } }
}

# ---------- screen ----------
function Draw {
    if (-not $ShowOnce) { Clear-Host }
    $m = Model
    $on = 'Green'; $warn = 'Yellow'; $dim = 'DarkGray'
    Write-Host ' LOCAL MODELS - MAIN' -ForegroundColor Cyan
    Write-Host (' Right now: ' + (Loaded-Model) + '  |  computer-control stack: ' + $(if (Stack-Up) { 'UP' } else { 'off' }) +
                $(if ($S.lastTask) { "  |  last task: $($S.lastTask)" } else { '' })) -ForegroundColor $dim
    Write-Host ' ----------------------------------------------------------------------------------------------'
    Write-Host (' MODEL  (press 1-' + $Models.Count + ')')
    $i = 1
    foreach ($x in $Models) {
        $mark = if ($x.id -eq $S.model) { '>>' } else { '  ' }
        $what = if ($x.eyes) { 'reads images and screens' } else { 'text only: with computer control it plans, stock Qwen 4 reads the screen' }
        $line = ' {0} {1}  {2,-27} {3,-11} {4}' -f $mark, $i, $x.label, $x.kind, $what
        if ($x.id -eq $S.model) { Write-Host $line -ForegroundColor $on } else { Write-Host $line }
        $i++
    }
    Write-Host ''
    Write-Host (' [T] Thinking          : ' + $(if ($S.thinking -eq 'on') { 'ON   (reasons first, better answers)' } else { 'FAST (instant, less careful)' }))
    $ctl = switch ($S.control) {
        'off'     { 'OFF      plain chat, the model can touch nothing' }
        'sandbox' { 'SANDBOX  its own separate Linux desktop and browser (none of your logins)' }
        'realpc'  { 'MY REAL PC  your Windows desktop, your browser, your logins' }
    }
    Write-Host (' [C] Computer control  : ' + $ctl) -ForegroundColor $(if ($S.control -eq 'realpc') { $warn } else { 'Gray' })
    Write-Host (' [F] Read my drives    : ' + (Files-Text) + $(if ($S.files -ne 'off') { '      [P] pick   [W] ' + $(if ($S.access -eq 'ro') { 'read-only' } else { 'READ-WRITE' }) } else { '' })) `
        -ForegroundColor $(if ($S.files -ne 'off' -and $S.access -eq 'rw') { $warn } else { 'Gray' })
    Write-Host (' [A] Approvals         : ' + $(if ($S.approvals -eq 'ask') { 'ASK each time (every action; in a chat, every file change)' } else { 'PRE-APPROVE (it acts without asking)' })) `
        -ForegroundColor $(if ($S.approvals -eq 'auto') { $warn } else { 'Gray' })
    if ($S.control -ne 'off') {
        Write-Host (' [H] Start as          : ' + $(if ($S.how -eq 'task') { 'ONE TASK  type what to do, watch every step' } else { 'CHAT      talk to the model; it uses the computer when you tell it to' }))
        Write-Host (' Tools it may use      : [B] browser ' + $(if ($S.browser) { 'ON ' } else { 'off' }) +
                    '   [K] terminal ' + $(if ($S.terminal) { 'ON ' } else { 'off' }) +
                    '   [D] desktop mouse/keyboard ' + $(if ($S.desktop) { 'ON ' } else { 'off' }))
    }
    Write-Host ''
    if ($m.kind -eq 'uncensored' -and $S.control -ne 'off' -and ($S.control -eq 'realpc' -or $S.approvals -eq 'auto')) {
        $what = @()
        if ($S.control -eq 'realpc') { $what += 'control of your real PC and logged-in browser' }
        if ($S.approvals -eq 'auto') { $what += 'every action without asking you first' }
        Write-Host (" Heads up: $($m.label) has its refusals removed, and these settings give it " + ($what -join ' and ') + '. [S] stops a task.') -ForegroundColor $warn
        Write-Host ''
    }
    Write-Host ' [Enter] GO     [V] watch the sandbox desktop     [S] stop the current task     [X] shut everything down'
    Write-Host ' [I] what is running     [R] open the README     [Q] quit' -ForegroundColor $dim
}

# ---------- chat (computer control off) ----------
function Start-Chat {
    $m = Model
    if (-not (Ensure-Models)) { Write-Host 'The model server did not start. Run start-local-models.cmd in the lab folder to see why.' -ForegroundColor Red; Pause-Menu; return }
    $agent = [ordered]@{
        description = 'Chat started from the main launcher'
        mode        = 'primary'
    }
    $shared = Shared-Path
    if ($S.files -eq 'folder' -and -not $S.folder) { Write-Host 'No folder picked yet. Press P on the menu first.' -ForegroundColor Yellow; Pause-Menu; return }
    if ($shared -and -not (Test-Path $shared)) { Write-Host "That folder does not exist: $shared" -ForegroundColor Red; Pause-Menu; return }
    if ($shared) {
        $rw = ($S.access -eq 'rw')
        $agent.prompt = "You are a helpful assistant. You can look at the files in the current folder ($shared) with your file tools" +
            $(if ($rw) { ', and you may create or change files there when asked.' } else { '. You cannot change, create or delete anything.' }) +
            ' You have no shell and no web access. Nothing outside this folder is available to you.'
        $tools = [ordered]@{ '*' = $false; read = $true; grep = $true; glob = $true; list = $true }
        if ($rw) { $tools.edit = $true; $tools.write = $true; $tools.patch = $true }
        $agent.tools = $tools
        # Approvals in a chat: with 'ask', OpenCode asks before each file change; otherwise it changes files freely.
        $agent.permission = [ordered]@{ edit = $(if (-not $rw) { 'deny' } elseif ($S.approvals -eq 'ask') { 'ask' } else { 'allow' }); bash = 'deny'; webfetch = 'deny'; external_directory = 'deny' }
        $cwd = $shared
    } else {
        $agent.prompt = 'You are a helpful assistant in a plain chat. You have no tools and no files here, so never say you will check, search or open anything. Answer directly from your own knowledge in plain text.'
        $agent.tools = [ordered]@{ '*' = $false }
        $agent.permission = [ordered]@{ edit = 'deny'; bash = 'deny'; webfetch = 'deny'; external_directory = 'deny' }
        $cwd = Join-Path $Lab 'chat-sandbox'; New-Item -ItemType Directory -Force $cwd | Out-Null
    }
    if ($S.thinking -ne 'on') {
        switch ($m.fast) {
            'qwen'    { $agent.temperature = 0.7; $agent.top_p = 0.8; $agent.presence_penalty = 1.5
                        $agent.chat_template_kwargs = @{ enable_thinking = $false } }
            'inkling' { $agent.chat_template_kwargs = @{ reasoning_effort = 'none' } }
            default   { $agent.chat_template_kwargs = @{ enable_thinking = $false } }
        }
    }
    $cfg = [ordered]@{ '$schema' = 'https://opencode.ai/config.json'; agent = [ordered]@{ menu = $agent } }
    $cfgPath = Join-Path $Here 'opencode-menu.json'
    [IO.File]::WriteAllText($cfgPath, ($cfg | ConvertTo-Json -Depth 8), $Utf8)
    if ($DryRun) { Write-Host "DRYRUN config=$cfgPath cwd=$cwd model=local/$($m.id) agent=menu"; return }
    Clear-Host
    Write-Host "Opening $($m.label)  |  thinking: $($S.thinking)  |  files: $(Files-Text)$(if ($shared) { ' (' + $(if ($S.access -eq 'ro') { 'read-only' } else { 'read-write' }) + ')' })"
    Write-Host 'The first answer takes 10 to 30 seconds while the model loads. Close OpenCode (Ctrl+C twice or /exit) to come back to the menu.'
    $env:OPENCODE_CONFIG = $cfgPath
    Push-Location $cwd
    try { & opencode --model "local/$($m.id)" --agent menu } finally { Pop-Location; Remove-Item Env:\OPENCODE_CONFIG -ErrorAction SilentlyContinue }
}

# ---------- computer control: sandbox ----------
function Open-Viewer {
    if (-not (Noca-Installed)) { return }
    if (-not (Test-Port 6080)) {
        Write-Host 'The sandbox desktop is not running yet. Starting the computer-control stack...'
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'noca-up.ps1')
    }
    $pw = (& wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-vnc-password | Out-String).Trim()
    Start-Process "http://127.0.0.1:6080/vnc.html?autoconnect=1&resize=scale&view_only=1&password=$pw"
}
function Start-Sandbox-Task {
    if (-not (Noca-Installed)) { return }
    $m = Model
    if ($S.files -eq 'folder' -and -not $S.folder) { Write-Host 'No folder picked yet. Press P on the menu first.' -ForegroundColor Yellow; Pause-Menu; return }
    $shared = Shared-Path
    if ($shared -and -not (Test-Path $shared)) { Write-Host "That folder does not exist: $shared" -ForegroundColor Red; Pause-Menu; return }
    Clear-Host
    Write-Host "Computer control in the SANDBOX with $($m.label)" -ForegroundColor Cyan
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'noca-up.ps1')
    if ($LASTEXITCODE -ne 0) { Write-Host 'The computer-control stack did not come up. See the messages above.' -ForegroundColor Red; Pause-Menu; return }

    $suffix = if ($S.thinking -eq 'on') { '' } else { '-fast' }
    if ($m.eyes) { $plan = $m.id + $suffix; $gen = $m.id + $suffix }
    else         { $plan = $m.id + $suffix; $gen = 'qwen4' + $suffix }
    Noca router route update noca/planning --model $plan --timeout 600 | Out-Null
    Noca router route update noca/general --model $gen --timeout 600 | Out-Null
    Write-Host "Model that plans: $plan    Model that looks at the screen and acts: $gen"

    $shareNote = ''
    if ($shared) {
        $r = ($shared | & wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-share on $S.access | Out-String).Trim()
        Write-Host "Shared folder: $r"
        if ($r -notmatch '^mounted') { Write-Host 'The folder could not be shared. Not starting.' -ForegroundColor Red; Pause-Menu; return }
        $shareNote = "`n`nFiles the user shared with you are on the target in the folder /home/agent/shared (" +
            $(if ($S.access -eq 'ro') { 'read-only: you cannot change them' } else { 'you may change them' }) + ').'
    } else {
        & wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-share off | Out-Null
    }

    Write-Host ''
    Write-Host 'What should it do? Type the task and press Enter (empty line cancels):' -ForegroundColor Cyan
    $task = if ($TaskFile -and (Test-Path $TaskFile)) { (Get-Content $TaskFile -Raw) } else { Read-Host ' ' }
    if ($TaskFile) { Write-Host $task }
    if (-not $task.Trim()) { & wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-share off | Out-Null; return }
    $id = ($m.id + '-' + (Get-Date -Format 'MMdd-HHmmss'))
    $qf = Join-Path $Root "runs\_queries\$id.txt"
    New-Item -ItemType Directory -Force (Split-Path $qf) | Out-Null
    [IO.File]::WriteAllText($qf, $task.Trim() + $shareNote, $Utf8)
    $S.lastTask = $id; $S.lastSandbox = 'local-cua'; Save-State

    $deny = @()
    if (-not $S.browser)  { $deny += 'browser_use' }
    if (-not $S.terminal) { $deny += 'terminal_use' }
    if (-not $S.desktop)  { $deny += 'computer_use' }
    $mode = if ($S.approvals -eq 'ask') { 'ask' } else { 'auto' }
    Open-Viewer
    Write-Host ''
    $envArgs = @("DENY_PROFILES=$($deny -join ',')", 'NOCA_NATIVE_PREAPPROVE=1')
    & wsl.exe -d noca-operator -- env @envArgs bash "$NocaWsl/setup/task-run.sh" $id "$NocaWsl/runs/_queries/$id.txt" $mode "$plan+$gen" 3600
    if ($shared) { & wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-share off | Out-Null; Write-Host 'Shared folder removed from the sandbox again.' }
    Pause-Menu
}

function Start-Sandbox-Chat {
    if (-not (Noca-Installed)) { return }
    $m = Model
    if ($S.files -eq 'folder' -and -not $S.folder) { Write-Host 'No folder picked yet. Press P on the menu first.' -ForegroundColor Yellow; Pause-Menu; return }
    $shared = Shared-Path
    if ($shared -and -not (Test-Path $shared)) { Write-Host "That folder does not exist: $shared" -ForegroundColor Red; Pause-Menu; return }
    Clear-Host
    Write-Host "Chat with $($m.label), with the SANDBOX computer available to it" -ForegroundColor Cyan
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'noca-up.ps1')
    if ($LASTEXITCODE -ne 0) { Write-Host 'The computer-control stack did not come up. See the messages above.' -ForegroundColor Red; Pause-Menu; return }
    $suffix = if ($S.thinking -eq 'on') { '' } else { '-fast' }
    $plan = $m.id + $suffix
    $gen  = if ($m.eyes) { $m.id + $suffix } else { 'qwen4' + $suffix }
    Noca router route update noca/planning --model $plan --timeout 600 | Out-Null
    Noca router route update noca/general --model $gen --timeout 600 | Out-Null
    if ($shared) {
        $r = ($shared | & wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-share on $S.access | Out-String).Trim()
        Write-Host "Shared folder: $r"
    } else { & wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-share off | Out-Null }

    $perm = [ordered]@{ edit = 'deny'; bash = 'deny'; webfetch = 'deny'; external_directory = 'deny' }
    if ($S.approvals -eq 'ask') { $perm['computer_use_computer'] = 'ask' } else { $perm['computer_use_computer'] = 'allow' }
    $agent = [ordered]@{
        description = 'Chat with the sandbox computer available, started from the main launcher'
        mode        = 'primary'
        prompt      = 'You are a helpful assistant in a chat. You have exactly one tool, use_computer: it hands a task to a ' +
                      'computer-use agent that controls a separate sandbox desktop with a web browser. Call it only when the ' +
                      'user asks you to do something on the computer or to look something up on the web. Give it complete, ' +
                      'self-contained instructions, because it sees nothing of this conversation, then tell the user what it ' +
                      'reported. For everything else, just answer.'
        tools       = [ordered]@{ '*' = $false; 'computer_*' = $true }
        permission  = $perm
    }
    $cfg = [ordered]@{
        '$schema' = 'https://opencode.ai/config.json'
        mcp   = [ordered]@{ computer = [ordered]@{ type = 'local'; command = @('node', (Join-Path $Root 'mcp\computer.mjs')); enabled = $true; timeout = 1900000 } }
        agent = [ordered]@{ menu = $agent }
    }
    if ($suffix) {
        $cfg.provider = [ordered]@{ local = [ordered]@{ models = [ordered]@{ ($m.id + $suffix) = [ordered]@{ name = "$($m.label) (fast)"; limit = [ordered]@{ context = 81920; output = 32000 } } } } }
    }
    $cfgPath = Join-Path $Here 'opencode-menu.json'
    [IO.File]::WriteAllText($cfgPath, ($cfg | ConvertTo-Json -Depth 8), $Utf8)
    if ($DryRun) { Write-Host "DRYRUN config=$cfgPath model=local/$($m.id)$suffix agent=menu"; return }
    Open-Viewer
    Write-Host ''
    Write-Host 'Ask it things as usual. When you want it to use the computer, say so ("use the browser to ...").'
    Write-Host $(if ($S.approvals -eq 'ask') { 'OpenCode will ask you once before each computer task starts. The actions inside a task are not asked one by one in chat mode.' } else { 'Computer tasks start without asking.' })
    $env:OPENCODE_CONFIG = $cfgPath
    $cwd = Join-Path $Lab 'chat-sandbox'; New-Item -ItemType Directory -Force $cwd | Out-Null
    Push-Location $cwd
    try { & opencode --model "local/$($m.id)$suffix" --agent menu } finally { Pop-Location; Remove-Item Env:\OPENCODE_CONFIG -ErrorAction SilentlyContinue }
    if ($shared) { & wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-share off | Out-Null }
}

function Start-RealPc-Task {
    if (-not (Noca-Installed)) { return }
    $m = Model
    Clear-Host
    if (-not (Test-Path (Join-Path $Root 'realpc\ready.json'))) {
        Write-Host 'MY REAL PC mode is not set up on this PC. See "My real PC mode" in noca\README.md.' -ForegroundColor Yellow
        Pause-Menu; return
    }
    Write-Host "Computer control on YOUR REAL PC with $($m.label)" -ForegroundColor Yellow
    Write-Host 'It works your actual Windows desktop. The browser tool uses NOCA''s own Chromium (none of your logins);'
    Write-Host 'the desktop tool moves your real mouse and keyboard, so it can use anything you have open, logged in or not;'
    Write-Host 'the terminal tool is PowerShell as you. The "Read my drives" switch does not apply here: turn Terminal and'
    Write-Host 'Desktop off if you do not want it near your files. Keep your hands off the mouse while it works.'
    Write-Host ''
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'noca-up.ps1') -SkipTarget
    if ($LASTEXITCODE -ne 0) { Write-Host 'The computer-control stack did not come up.' -ForegroundColor Red; Pause-Menu; return }
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'realpc\realpc-on.ps1')
    if ($LASTEXITCODE -ne 0) { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'realpc\realpc-off.ps1'); Pause-Menu; return }
    $suffix = if ($S.thinking -eq 'on') { '' } else { '-fast' }
    $plan = $m.id + $suffix
    $gen  = if ($m.eyes) { $m.id + $suffix } else { 'qwen4' + $suffix }
    Noca router route update noca/planning --model $plan --timeout 600 | Out-Null
    Noca router route update noca/general --model $gen --timeout 600 | Out-Null
    Write-Host "Model that plans: $plan    Model that looks at the screen and acts: $gen"
    Write-Host ''
    Write-Host 'What should it do on your PC? Type the task and press Enter (empty line cancels):' -ForegroundColor Cyan
    $task = if ($TaskFile -and (Test-Path $TaskFile)) { (Get-Content $TaskFile -Raw) } else { Read-Host ' ' }
    if ($TaskFile) { Write-Host $task }
    if ($task.Trim()) {
        $id = ('realpc-' + $m.id + '-' + (Get-Date -Format 'MMdd-HHmmss'))
        $qf = Join-Path $Root "runs\_queries\$id.txt"
        New-Item -ItemType Directory -Force (Split-Path $qf) | Out-Null
        [IO.File]::WriteAllText($qf, $task.Trim(), $Utf8)
        $S.lastTask = $id; $S.lastSandbox = 'real-pc'; Save-State
        $deny = @()
        if (-not $S.browser)  { $deny += 'browser_use' }
        if (-not $S.terminal) { $deny += 'terminal_use' }
        if (-not $S.desktop)  { $deny += 'computer_use' }
        $mode = if ($S.approvals -eq 'ask') { 'ask' } else { 'auto' }
        $envArgs = @('NOCA_SANDBOX=real-pc', "DENY_PROFILES=$($deny -join ',')", 'NOCA_NATIVE_PREAPPROVE=1')
        & wsl.exe -d noca-operator -- env @envArgs bash "$NocaWsl/setup/task-run.sh" $id "$NocaWsl/runs/_queries/$id.txt" $mode "$plan+$gen" 3600
    }
    Write-Host ''
    Write-Host 'Switching MY REAL PC mode off again...' -ForegroundColor Yellow
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'realpc\realpc-off.ps1')
    Pause-Menu
}

function Stop-Task {
    Clear-Host
    if (-not (Stack-Up)) { Write-Host 'The computer-control stack is not running, so there is no task to stop.'; Pause-Menu; return }
    if (-not $S.lastTask) { Write-Host 'No task has been started from this menu yet.'; Pause-Menu; return }
    Write-Host "Stopping task $($S.lastTask)..."
    Noca task stop $S.lastSandbox --task-id $S.lastTask
    Start-Sleep -Seconds 4
    $st = (Noca task status $S.lastSandbox --task-id $S.lastTask | Out-String)
    if ($st -match '"state":\s*"([^"]+)"') { Write-Host "Task state now: $($Matches[1])" }
    Pause-Menu
}

function Show-Running {
    Clear-Host
    Write-Host 'WHAT IS RUNNING' -ForegroundColor Cyan
    Write-Host ('Model server (127.0.0.1:9292): ' + (Loaded-Model))
    $d = ((& wsl.exe --list --running --quiet) | Where-Object { $_ -match 'noca' }) -join ', '
    Write-Host ('Linux distros running        : ' + $(if ($d) { $d } else { 'none' }))
    if (Stack-Up) {
        Write-Host ''; Noca router status
        Write-Host ''; Noca vm services status wsl-desktop
        Write-Host ''; Write-Host ('Agent sudo in the sandbox: ' + ((& wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-target-sudo status) -join ' '))
        Write-Host ('Shared folder in sandbox : ' + ((& wsl.exe -d noca-target -u root -- /usr/local/sbin/noca-share status) -join ' '))
        if ($S.lastTask) { $st = (Noca task status $S.lastSandbox --task-id $S.lastTask | Out-String); if ($st -match '"state":\s*"([^"]+)"') { Write-Host "Last task $($S.lastTask): $($Matches[1])" } }
    }
    $rp = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in 22,8000,8001,8002 -and $_.LocalAddress -notmatch '^(127\.|::1)' }
    Write-Host ('Real-PC mode listeners   : ' + $(if ($rp) { ($rp | ForEach-Object { "$($_.LocalAddress):$($_.LocalPort)" }) -join ', ' } else { 'none (off)' }))
    Pause-Menu
}

function Pick-Folder {
    Add-Type -AssemblyName System.Windows.Forms
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = 'Folder the model may read'
    if ($S.folder -and (Test-Path $S.folder)) { $dlg.SelectedPath = $S.folder }
    if ($dlg.ShowDialog() -eq 'OK') { $S.folder = $dlg.SelectedPath; $S.files = 'folder' }
}

# ---------- main loop ----------
if ($Do) {
    switch ($Do) {
        'viewer'   { Open-Viewer }
        'stop'     { Stop-Task }
        'status'   { Show-Running }
        'shutdown' { Clear-Host; & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'noca-down.ps1'); Pause-Menu }
    }
    return
}
if ($Go) {
    switch ($S.control) {
        'off'     { Start-Chat }
        'sandbox' { if ($S.how -eq 'chat') { Start-Sandbox-Chat } else { Start-Sandbox-Task } }
        'realpc'  { Start-RealPc-Task }
    }
    return
}
while ($true) {
    Draw
    if ($ShowOnce) { return }
    $k = [Console]::ReadKey($true)
    $c = $k.KeyChar.ToString().ToUpper()
    if ($k.Key -eq 'Enter') {
        Save-State
        switch ($S.control) {
            'off'     { Start-Chat }
            'sandbox' { if ($S.how -eq 'chat') { Start-Sandbox-Chat } else { Start-Sandbox-Task } }
            'realpc'  { if ($S.how -eq 'chat') { Clear-Host; Write-Host 'Chat mode works with the sandbox only for now; starting MY REAL PC as one task.'; Start-Sleep -Seconds 2 }; Start-RealPc-Task }
        }
        continue
    }
    switch ($c) {
        { $_ -in '1','2','3','4','5' } { if ([int]$_ -le $Models.Count) { $S.model = $Models[[int]$_ - 1].id } }
        'T' { $S.thinking = if ($S.thinking -eq 'on') { 'fast' } else { 'on' } }
        'C' { $S.control = switch ($S.control) { 'off' { 'sandbox' } 'sandbox' { 'realpc' } default { 'off' } } }
        'F' { $S.files = switch ($S.files) { 'off' { 'folder' } 'folder' { 'drive' } default { 'off' } } }
        'P' { if ($S.files -eq 'drive') { $d = Read-Host 'Drive letter'; if ($d -match '^[A-Za-z]') { $S.drive = $d.Substring(0,1).ToUpper() } } else { Pick-Folder } }
        'W' { $S.access = if ($S.access -eq 'ro') { 'rw' } else { 'ro' } }
        'A' { $S.approvals = if ($S.approvals -eq 'ask') { 'auto' } else { 'ask' } }
        'H' { $S.how = if ($S.how -eq 'task') { 'chat' } else { 'task' } }
        'B' { $S.browser = -not $S.browser }
        'K' { $S.terminal = -not $S.terminal }
        'D' { $S.desktop = -not $S.desktop }
        'V' { Open-Viewer }
        'S' { Stop-Task }
        'I' { Show-Running }
        'R' { Start-Process notepad.exe (Join-Path $Root 'README.md') }
        'X' { Clear-Host; $a = Read-Host 'Shut down the computer-control stack. Also stop the model server? [y/N]'
              if ($a -match '^[yY]') { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'noca-down.ps1') }
              else { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'noca-down.ps1') -KeepModels }
              Pause-Menu }
        'Q' { Save-State; return }
    }
    Save-State
}
