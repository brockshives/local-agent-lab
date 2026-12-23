# Puts the local-model shortcuts on the Desktop: real shortcuts with icons, short names and hover text.
#   powershell -ExecutionPolicy Bypass -File launchers\make-shortcuts.ps1 [-ShortcutDir <folder>] [-MainOnly]
# The batch files they start are in launchers\bat (written by make_launchers.py). A shortcut is made only for
# a launcher that exists, so only installed models get one. -MainOnly makes just "AI Models".
# Safe to run again: it rewrites the shortcuts.
param([string]$ShortcutDir, [switch]$MainOnly)
$ErrorActionPreference = 'Stop'
$desk  = if ($ShortcutDir) { $ShortcutDir } else { [Environment]::GetFolderPath('Desktop') }
$bat   = Join-Path $PSScriptRoot 'bat'
$icons = Join-Path $PSScriptRoot 'icons'
$lab   = Split-Path -Parent $PSScriptRoot
New-Item -ItemType Directory -Force $desk | Out-Null

$think = 'Thinks for a few seconds, then answers. Best answers. Plain chat: the model can touch nothing.'
$fast  = 'FAST: answers instantly without thinking, so it is less careful. Plain chat: the model can touch nothing.'
$items = @(
    @{ name = 'AI Models';               target = 'AI Models - Main.cmd';                        icon = 'main';                    tip = 'Main launcher: pick any model and switch on thinking, computer control, file access and approvals from one window.' }
    @{ name = 'Qwen 4';                  target = 'Chat - Qwen 4 (stock).bat';                   icon = 'qwen4';                   tip = "Qwen 4, stock. Best all-rounder. $think" }
    @{ name = 'Qwen 4 FAST';             target = 'Chat (fast) - Qwen 4 (stock).bat';            icon = 'qwen4-fast';              tip = "Qwen 4, stock. $fast" }
    @{ name = 'Qwen 4 Uncensored';       target = 'Chat - Qwen 4 Uncensored.bat';                icon = 'qwen4-uncensored';        tip = "Qwen 4 with refusals removed. $think" }
    @{ name = 'Qwen 4 Uncensored FAST';  target = 'Chat (fast) - Qwen 4 Uncensored.bat';         icon = 'qwen4-uncensored-fast';   tip = "Qwen 4 with refusals removed. $fast" }
    @{ name = 'Inkling';                 target = 'Chat - Inkling 2 Mini (stock).bat';           icon = 'inkling';                 tip = "Inkling 2 Mini, stock. Built for coding and tools. $think" }
    @{ name = 'Inkling FAST';            target = 'Chat (fast) - Inkling 2 Mini (stock).bat';    icon = 'inkling-fast';            tip = "Inkling 2 Mini, stock. $fast" }
    @{ name = 'Inkling Uncensored';      target = 'Chat - Inkling 2 Mini Uncensored.bat';        icon = 'inkling-uncensored';      tip = "Inkling 2 Mini with refusals removed. $think" }
    @{ name = 'Inkling Uncensored FAST'; target = 'Chat (fast) - Inkling 2 Mini Uncensored.bat'; icon = 'inkling-uncensored-fast'; tip = "Inkling 2 Mini with refusals removed. $fast" }
    @{ name = 'Gemma Uncensored';        target = 'Chat - Gemma 4 Heretic.bat';                  icon = 'gemma-uncensored';        tip = "Gemma 4 Heretic: the least filtered, text only, slowest. $think" }
    @{ name = 'Gemma Uncensored FAST';   target = 'Chat (fast) - Gemma 4 Heretic.bat';           icon = 'gemma-uncensored-fast';   tip = "Gemma 4 Heretic: the least filtered, text only. $fast" }
)
$shell = New-Object -ComObject WScript.Shell
foreach ($i in $items) {
    if ($MainOnly -and $i.name -ne 'AI Models') { continue }
    $t = Join-Path $bat $i.target
    if (-not (Test-Path $t)) { continue }     # that model is not installed
    $lnk = $shell.CreateShortcut((Join-Path $desk ($i.name + '.lnk')))
    if ($i.name -eq 'AI Models') {
        # The main launcher is a window (noca\menu\launcher-gui.ps1). The terminal version is bat\AI Models - Main.cmd.
        $gui = Join-Path $lab 'noca\menu\launcher-gui.ps1'
        $lnk.TargetPath = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
        $lnk.Arguments = '-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $gui + '"'
        $lnk.WorkingDirectory = Split-Path -Parent $gui
        $lnk.WindowStyle = 7
    } else {
        $lnk.TargetPath = $t
        $lnk.WorkingDirectory = $bat
    }
    $lnk.IconLocation = (Join-Path $icons ($i.icon + '.ico')) + ',0'
    $lnk.Description = $i.tip
    $lnk.Save()
    "shortcut: $($i.name)  ->  $($i.target)"
}
