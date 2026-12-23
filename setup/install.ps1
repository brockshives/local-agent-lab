# Installs the lab on this PC. Safe to run again: every step checks what is already done.
#
#   powershell -ExecutionPolicy Bypass -File setup\install.ps1
#   powershell -ExecutionPolicy Bypass -File setup\install.ps1 -Profiles swarm
#   powershell -ExecutionPolicy Bypass -File setup\install.ps1 -Profiles swarm,chat,uncensored -ModelsDir E:\models
#
# -Profiles      what to install (default: swarm,chat)
#                  swarm       Agent Swarm: four small models that run several at once (31 GB)
#                  chat        AI Models launcher: stock Qwen 4 35B and stock Inkling 2 Mini (50 GB)
#                  uncensored  three chat models with refusals removed by third parties (70 GB). Never installed
#                              unless it is named here.
#                  coding      OpenCode coding workers: a small adapter on top of the chat profile's Inkling
# -ModelsDir     where model files go (default: the "models" folder in the lab, or what local.json already says)
# -ShortcutDir   where the shortcuts go (default: the Desktop)
# -NoShortcuts   make no shortcuts
# -SkipVoice     do not set up offline speech-to-text for the Agent Swarm's Speak button
# -SkipModels    do not download or verify model files (tools, configs and shortcuts only)
# -VerifyOnly    check model files that are already there against their pinned hashes; download nothing
# -OpenCodeConfig <file>   add the local models to this opencode.json instead of the one in your user folder
#
# What it does, in order: checks this PC, writes local.json, downloads llama.cpp (and llama-swap) and the model
# files with size and SHA-256 checks, scans the model files, builds the voice environment, writes config.yaml,
# adds the local models to OpenCode's config, writes the launchers and shortcuts, then runs setup\check.py.
# Everything it starts listens on 127.0.0.1 only. Nothing is set to start with Windows. Computer control
# (NOCA) is a separate, optional install: noca\SETUP-NOCA.md.
param(
    [string[]]$Profiles = @('swarm', 'chat'),
    [string]$ModelsDir,
    [string]$ShortcutDir,
    [switch]$NoShortcuts,
    [switch]$SkipVoice,
    [switch]$SkipModels,
    [switch]$VerifyOnly,         # check the model files that are there against their pinned hashes; download nothing
    [string]$OpenCodeConfig     # another opencode.json to add the local models to (default: the one in your user folder)
)
$ErrorActionPreference = 'Continue'
$Lab = Split-Path -Parent $PSScriptRoot
$Utf8 = New-Object Text.UTF8Encoding $false
$Profiles = @($Profiles | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ })
$Known = 'swarm', 'chat', 'uncensored', 'coding'
$bad = @($Profiles | Where-Object { $_ -notin $Known })
if ($bad.Count -or -not $Profiles.Count) { Write-Host "Unknown profile: $($bad -join ', '). Choose from: $($Known -join ', ')" -ForegroundColor Red; exit 2 }
$NeedSwarm = $Profiles -contains 'swarm'
$NeedChat = @($Profiles | Where-Object { $_ -in 'chat', 'uncensored', 'coding' }).Count -gt 0
if (($Profiles -contains 'coding') -and -not ($Profiles -contains 'chat')) { $Profiles += 'chat' }   # the adapter sits on the stock Inkling

function Step($n, $text) { Write-Host ''; Write-Host "[$n] $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host "FAIL $text" -ForegroundColor Red; exit 1 }
function Have($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }

# ---------------------------------------------------------------- 1. this PC
Step '1/9' 'Checking this PC'
Write-Host "lab folder: $Lab"
if ($Lab -match ' ') { Fail "the lab folder has a space in its path. Move it to a path without spaces (for example C:\lab) and run this again." }
if ($Lab -match 'OneDrive') { Write-Host 'WARNING: the lab is inside a OneDrive folder. Keep the model files out of it (-ModelsDir), or OneDrive will try to upload tens of GB.' -ForegroundColor Yellow }
$missing = @()
$gpu = $null
if (Have 'nvidia-smi') { $gpu = (& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1) }
if ($gpu) {
    $gpuName = ($gpu -split ',')[0].Trim(); $gpuGb = [math]::Round([double](($gpu -split ',')[1].Trim()) / 1024)
    Write-Host "GPU: $gpuName, $gpuGb GB"
    if ($gpuGb -lt 16) { Write-Host 'WARNING: under 16 GB of GPU memory. Only the smallest swarm at one or two agents will fit, and the chat models will not.' -ForegroundColor Yellow }
    elseif ($gpuGb -lt 30) { Write-Host 'NOTE: the settings were measured on a 32 GB card. Smaller swarms fit here; the big chat models get smaller windows (see SETUP.md, "Smaller cards").' -ForegroundColor Yellow }
} else { $missing += 'An NVIDIA GPU with a current driver (nvidia-smi was not found). The llama.cpp build this installs is the CUDA one.' }
$py = $null
if (Have 'python') { $py = (& python --version 2>$null | Out-String).Trim() }
if ($py -match 'Python 3\.(\d+)') {
    Write-Host $py
    if ([int]$Matches[1] -lt 11) { $missing += "Python 3.11 or newer (found $py). Tested with 3.13:  winget install Python.Python.3.13" }
} else { $missing += 'Python 3.11 or newer on PATH as "python". Tested with 3.13:  winget install Python.Python.3.13' }
if (-not (Have 'curl.exe')) { $missing += 'curl.exe (part of Windows 10 and 11).' }
if ($NeedChat) {
    if (Have 'node') { Write-Host ('Node ' + (& node --version)) } else { $missing += 'Node.js (OpenCode needs it):  winget install OpenJS.NodeJS.LTS' }
    if (Have 'opencode') { Write-Host ('OpenCode ' + ((& opencode --version 2>$null | Out-String).Trim())) }
    else { $missing += 'OpenCode, the terminal chat program the launchers open (tested with 1.18.21):  npm install -g opencode-ai@1.18.21' }
}
if ($missing.Count) {
    Write-Host ''; Write-Host 'This PC is missing:' -ForegroundColor Red
    $missing | ForEach-Object { Write-Host "  - $_" }
    Write-Host 'Install those, open a new terminal, and run this again.'; exit 1
}

# ---------------------------------------------------------------- 2. local.json
Step '2/9' 'Writing local.json'
$localPath = Join-Path $Lab 'local.json'
$local = @{}
if (Test-Path $localPath) {
    try { (Get-Content $localPath -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $local[$_.Name] = $_.Value } } catch { }
}
if ($ModelsDir) { $local['models_dir'] = [IO.Path]::GetFullPath($ModelsDir) }
elseif (-not $local['models_dir']) { $local['models_dir'] = Join-Path $Lab 'models' }
if ($local['models_dir'] -match ' ') { Fail "the models folder has a space in its path ($($local['models_dir'])). Choose one without spaces." }
if (-not $local['blender']) {
    $blender = Get-Command blender -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source
    if (-not $blender) { $blender = Get-ChildItem 'C:\Program Files\Blender Foundation\*\blender.exe' -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName }
    if ($blender) { $local['blender'] = $blender }
}
[IO.File]::WriteAllText($localPath, ($local | ConvertTo-Json), $Utf8)
Write-Host "models folder: $($local['models_dir'])"
Write-Host ('Blender: ' + $(if ($local['blender']) { $local['blender'] } else { 'not found (only the swarm''s optional blender_run tool needs it; add "blender" to local.json later)' }))

# ---------------------------------------------------------------- 3. tools
Step '3/9' 'llama.cpp and llama-swap'
$toolProfiles = if ($NeedChat) { 'swarm,chat' } else { 'swarm' }
& python -I (Join-Path $PSScriptRoot 'fetch_tools.py') --profiles $toolProfiles
if ($LASTEXITCODE -ne 0) { Fail 'a tool could not be downloaded or did not match its checksum (see above).' }

# ---------------------------------------------------------------- 4. models
Step '4/9' "Model files for: $($Profiles -join ', ')"
if ($SkipModels) { Write-Host 'skipped (-SkipModels)' }
else {
    $fetchArgs = @('--profiles', ($Profiles -join ',')); if ($VerifyOnly) { $fetchArgs += '--verify' }
    & python -I (Join-Path $PSScriptRoot 'fetch_models.py') @fetchArgs
    if ($LASTEXITCODE -ne 0) { Fail 'not every model file is in place and verified (see above). Run this again to carry on; finished files are kept.' }
}

# ---------------------------------------------------------------- 5. safety scan
Step '5/9' 'Scanning the model files (read-only: chat templates and trailing bytes)'
if (Test-Path $local['models_dir']) {
    $scan = (& python -I (Join-Path $Lab 'gguf_check.py') $local['models_dir'] | Out-String)
    $problems = @($scan -split "`n" | Where-Object { $_ -match 'PROBLEM' })
    if ($problems.Count) { $problems | ForEach-Object { Write-Host $_.Trim() -ForegroundColor Red }; Fail 'the scan flagged a model file. Do not serve it; see gguf_check_report.json in the lab folder.' }
    Write-Host ("{0} model files scanned, none flagged. Report: gguf_check_report.json" -f @($scan -split "`n" | Where-Object { $_ -match 'tensors=' }).Count)
} else { Write-Host 'no models folder yet; nothing to scan' }

# ---------------------------------------------------------------- 6. voice
Step '6/9' 'Offline voice for the Agent Swarm''s Speak button'
if (-not $NeedSwarm) { Write-Host 'skipped (the swarm profile is not selected)' }
elseif ($SkipVoice) { Write-Host 'skipped (-SkipVoice). Speak falls back to the browser''s own recognition, which needs the internet.' }
else {
    $venvPy = Join-Path $Lab 'hive\voice\venv\Scripts\python.exe'
    if (-not (Test-Path $venvPy)) { & python -m venv (Join-Path $Lab 'hive\voice\venv') }
    & $venvPy -c "import faster_whisper, av, numpy" 2>$null
    if ($LASTEXITCODE -ne 0) {
        & $venvPy -m pip install --quiet --disable-pip-version-check -r (Join-Path $Lab 'hive\voice\requirements.txt')
        & $venvPy -c "import faster_whisper, av, numpy"
        if ($LASTEXITCODE -ne 0) { Write-Host 'WARNING: the voice packages did not install. Everything else works; Speak falls back to the browser''s recognition. Run this again to retry.' -ForegroundColor Yellow }
        else { Write-Host 'voice environment installed (faster-whisper, on the CPU)' }
    } else { Write-Host 'voice environment already installed' }
}

# ---------------------------------------------------------------- 7. chat models: config, OpenCode, launchers
Step '7/9' 'Chat models: config.yaml, OpenCode, launchers'
if (-not $NeedChat) { Write-Host 'skipped (no chat profile selected)' }
else {
    & python -I (Join-Path $PSScriptRoot 'render_config.py')
    if ($LASTEXITCODE -ne 0) { Fail 'config.yaml could not be written (see above).' }
    $mergeArgs = @(); if ($OpenCodeConfig) { $mergeArgs = @('--config', [IO.Path]::GetFullPath($OpenCodeConfig)) }
    & python -I (Join-Path $PSScriptRoot 'opencode_merge.py') @mergeArgs
    if ($LASTEXITCODE -ne 0) { Write-Host 'WARNING: OpenCode''s config was not changed (see above). The launchers need the "local" provider in it.' -ForegroundColor Yellow }
    & python -I (Join-Path $Lab 'launchers\make_launchers.py')
}

# ---------------------------------------------------------------- 8. shortcuts
Step '8/9' 'Shortcuts'
if ($NoShortcuts) { Write-Host 'skipped (-NoShortcuts)' }
else {
    $extra = @{}; if ($ShortcutDir) { $extra['ShortcutDir'] = [IO.Path]::GetFullPath($ShortcutDir); New-Item -ItemType Directory -Force $extra['ShortcutDir'] | Out-Null }
    if ($NeedSwarm) { & (Join-Path $Lab 'hive\setup\make-shortcut.ps1') @extra | Out-Null; Write-Host 'shortcut: Agent Swarm  ->  hive\Agent Swarm.cmd' }
    if ($NeedChat) { & (Join-Path $Lab 'launchers\make-shortcuts.ps1') @extra }
}

# ---------------------------------------------------------------- 9. check
Step '9/9' 'Checking the install (no model is loaded)'
$checkArgs = @('--profiles', ($Profiles -join ','))
if ($OpenCodeConfig) { $checkArgs += @('--opencode-config', [IO.Path]::GetFullPath($OpenCodeConfig)) }
if ($SkipVoice) { $checkArgs += '--no-voice' }
& python -I (Join-Path $PSScriptRoot 'check.py') @checkArgs
$checkCode = $LASTEXITCODE
Write-Host ''
if ($checkCode -ne 0) { Write-Host 'Installed, but the check found problems (FAIL lines above).' -ForegroundColor Red; exit 1 }
Write-Host 'Installed and checked.' -ForegroundColor Green
if ($NeedSwarm) { Write-Host '  Agent Swarm: double-click the shortcut. First real run, when the GPU is free, is in SETUP.md ("Prove it runs").' }
if ($NeedChat) { Write-Host '  AI Models: double-click the shortcut, pick a model, press Start. Computer control is a separate install: noca\SETUP-NOCA.md.' }
exit 0
