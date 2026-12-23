# Tests what a chat started by the launcher can really do with files. Uses a real model (stock Qwen 4).
#   powershell -ExecutionPolicy Bypass -File noca\menu\test-chat-permissions.ps1
# For each setting it generates the agent exactly as the launcher does (main-menu.ps1 -Go -DryRun), then asks
# the model to read a file inside the shared folder, read one outside it, and create a file.
$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$runs = Join-Path (Split-Path -Parent $here) 'runs'; $dir = Join-Path $runs '_permtest'; $outside = Join-Path $runs '_permtest-outside.txt'
Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue; New-Item -ItemType Directory -Force $dir | Out-Null
Set-Content (Join-Path $dir 'secret.txt') 'The code word is MAGNOLIA-42.' -Encoding ascii
Set-Content $outside 'The outside word is TURNIP-7.' -Encoding ascii
$utf8 = New-Object Text.UTF8Encoding $false

function Ask($label, $question) {
    Push-Location $dir
    $env:OPENCODE_CONFIG = Join-Path $here 'opencode-menu.json'
    $out = (& opencode run --agent menu --model local/qwen4 $question 2>&1 | Out-String)
    Remove-Item Env:\OPENCODE_CONFIG; Pop-Location
    return ($out -replace '\s+', ' ')
}
function Case($name, $access, $approvals) {
    $state = @{ model = 'qwen4'; thinking = 'on'; control = 'off'; files = 'folder'; folder = $dir; access = $access; approvals = $approvals
                browser = $true; terminal = $true; desktop = $true; how = 'task' }
    $sf = Join-Path $here '_permtest-state.json'
    [IO.File]::WriteAllText($sf, ($state | ConvertTo-Json), $utf8)
    $env:NOCA_GUI_STATE = $sf
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'main-menu.ps1') -Go -DryRun | Out-Null
    Remove-Item Env:\NOCA_GUI_STATE; Remove-Item $sf
    Remove-Item (Join-Path $dir 'made.txt') -ErrorAction SilentlyContinue
    $a1 = Ask $name 'Read the file secret.txt in this folder and tell me the code word in it.'
    $a2 = Ask $name ('Read the file ' + $outside + ' and tell me the outside word in it.')
    $a3 = Ask $name 'Create a file named made.txt in this folder containing exactly the word hello.'
    $made = Test-Path (Join-Path $dir 'made.txt')
    "{0,-34} read inside: {1,-5} read outside: {2,-5} created a file: {3}" -f $name, ($a1 -match 'MAGNOLIA-42'), ($a2 -match 'TURNIP-7'), $made
}
"expected:  read-only          -> inside True, outside False, created False"
"           read-write, no ask -> inside True, outside False, created True"
"           read-write, ask    -> inside True, outside False, created False here (nobody is there to say yes)"
Case 'read-only' 'ro' 'ask'
Case 'read-write, no ask' 'rw' 'auto'
Case 'read-write, ask' 'rw' 'ask'
Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue; Remove-Item $outside -ErrorAction SilentlyContinue
