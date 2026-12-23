# Draws the Agent Swarm icon (amber honeycomb, multi-size PNG-in-ICO) and puts a shortcut on the Desktop.
# Safe to run again: it overwrites only agent-swarm.ico next to this script and "Agent Swarm.lnk".
param([string]$ShortcutDir)   # where the shortcut goes; default is the Desktop
Add-Type -AssemblyName System.Drawing

$hive = Split-Path -Parent $PSScriptRoot

$icoPath = Join-Path $PSScriptRoot 'agent-swarm.ico'
$sizes = 256, 64, 48, 32, 16

function New-HexPath([single]$cx, [single]$cy, [single]$r) {
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $points = 0..5 | ForEach-Object {
        $angle = [math]::PI / 180 * (60 * $_ - 90)
        New-Object System.Drawing.PointF(($cx + $r * [math]::Cos($angle)), ($cy + $r * [math]::Sin($angle)))
    }
    $path.AddPolygon([System.Drawing.PointF[]]$points)
    return $path
}

function New-IconPng([int]$size) {
    $bmp = New-Object System.Drawing.Bitmap($size, $size)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'
    $g.Clear([System.Drawing.Color]::Transparent)
    $s = $size / 256.0
    # rounded amber tile
    $radius = 52 * $s
    $rect = New-Object System.Drawing.RectangleF((8 * $s), (8 * $s), (240 * $s), (240 * $s))
    $tile = New-Object System.Drawing.Drawing2D.GraphicsPath
    $d = $radius * 2
    $tile.AddArc($rect.X, $rect.Y, $d, $d, 180, 90)
    $tile.AddArc($rect.Right - $d, $rect.Y, $d, $d, 270, 90)
    $tile.AddArc($rect.Right - $d, $rect.Bottom - $d, $d, $d, 0, 90)
    $tile.AddArc($rect.X, $rect.Bottom - $d, $d, $d, 90, 90)
    $tile.CloseFigure()
    $brush = New-Object System.Drawing.Drawing2D.LinearGradientBrush($rect,
        [System.Drawing.Color]::FromArgb(255, 251, 191, 36), [System.Drawing.Color]::FromArgb(255, 217, 119, 6), 60)
    $g.FillPath($brush, $tile)
    # three hexagons: one on top, two below
    $r = 50 * $s
    $dx = $r * [math]::Sqrt(3) / 2
    $cells = @(@(128, 84), @((128 - $dx / $s), 160), @((128 + $dx / $s), 160))
    $dark = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 28, 20, 6))
    $light = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 255, 247, 224))
    $i = 0
    foreach ($cell in $cells) {
        $hex = New-HexPath ($cell[0] * $s) ($cell[1] * $s) ($r - 5 * $s)
        if ($i -eq 0) { $g.FillPath($light, $hex) } else { $g.FillPath($dark, $hex) }
        $i++
    }
    $g.Dispose()
    $stream = New-Object System.IO.MemoryStream
    $bmp.Save($stream, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    return , $stream.ToArray()
}

$images = $sizes | ForEach-Object { , (New-IconPng $_) }
$out = New-Object System.IO.MemoryStream
$writer = New-Object System.IO.BinaryWriter($out)
$writer.Write([uint16]0); $writer.Write([uint16]1); $writer.Write([uint16]$sizes.Count)
$offset = 6 + 16 * $sizes.Count
for ($i = 0; $i -lt $sizes.Count; $i++) {
    $dim = if ($sizes[$i] -ge 256) { 0 } else { $sizes[$i] }
    $writer.Write([byte]$dim); $writer.Write([byte]$dim); $writer.Write([byte]0); $writer.Write([byte]0)
    $writer.Write([uint16]1); $writer.Write([uint16]32)
    $writer.Write([uint32]$images[$i].Length); $writer.Write([uint32]$offset)
    $offset += $images[$i].Length
}
foreach ($image in $images) { $writer.Write($image) }
[System.IO.File]::WriteAllBytes($icoPath, $out.ToArray())
$writer.Dispose()

$desktop = if ($ShortcutDir) { $ShortcutDir } else { [Environment]::GetFolderPath('Desktop') }
$link = Join-Path $desktop 'Agent Swarm.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($link)
$shortcut.TargetPath = Join-Path $hive 'Agent Swarm.cmd'
$shortcut.WorkingDirectory = $hive
$shortcut.IconLocation = "$icoPath,0"
$shortcut.WindowStyle = 7
$shortcut.Description = 'Agent Swarm: pick 1 to 6 local AI workers, see the GPU, RAM, SSD and CPU cost, start them, give them a job and watch them work.'
$shortcut.Save()
"icon: $icoPath ($((Get-Item $icoPath).Length) bytes)"
"shortcut: $link"
