# The main launcher as a window: pick a model, choose what it may do, press Start.
# It only collects the choices. It saves them to state.json (the same file the terminal menu uses) and starts
# main-menu.ps1 -Go in a terminal window, so both launchers run exactly the same code underneath.
#   powershell -ExecutionPolicy Bypass -File launcher-gui.ps1            open the window
#   powershell -ExecutionPolicy Bypass -File launcher-gui.ps1 -Render x.png   draw it to a picture and exit
param([string]$Render)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase, System.Windows.Forms
$Here      = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root      = Split-Path -Parent $Here     # the lab's noca folder
$Lab       = Split-Path -Parent $Root     # the lab folder
$Icons     = Join-Path $Lab 'launchers\icons'
$StateFile = Join-Path $Here 'state.json'
if ($env:NOCA_GUI_STATE) { $StateFile = $env:NOCA_GUI_STATE }   # used only to draw test pictures with other settings
$Utf8      = New-Object Text.UTF8Encoding $false

$Models = @(
    @{ id = 'qwen4';              label = 'Qwen 4';                 kind = 'stock';      eyes = $true;  icon = 'qwen4';              blurb = 'Best all-rounder. Sees images.' }
    @{ id = 'inkling';            label = 'Inkling 2 Mini';         kind = 'stock';      eyes = $true;  icon = 'inkling';            blurb = 'Coding and tools. Sees images.' }
    @{ id = 'qwen4-uncensored';   label = 'Qwen 4';                 kind = 'uncensored'; eyes = $true;  icon = 'qwen4-uncensored';   blurb = 'Refusals removed. Sees images.' }
    @{ id = 'inkling-uncensored'; label = 'Inkling 2 Mini';         kind = 'uncensored'; eyes = $true;  icon = 'inkling-uncensored'; blurb = 'Refusals removed. Sees images.' }
    @{ id = 'gemma-heretic';      label = 'Gemma 4 Heretic';        kind = 'uncensored'; eyes = $false; icon = 'gemma-uncensored';   blurb = 'Least filtered. Text only, slowest.' }
)
# Only models that are installed are offered: the ones setup\render_config.py wrote into config.yaml.
$ConfigText = if (Test-Path (Join-Path $Lab 'config.yaml')) { Get-Content (Join-Path $Lab 'config.yaml') -Raw } else { '' }
$Models = @($Models | Where-Object { $ConfigText -match ('(?m)^  "' + [regex]::Escape($_.id) + '":') })
if (-not $Models.Count) {
    [void][Windows.MessageBox]::Show('No chat models are installed yet. Run setup\install.ps1 in the lab folder first.', 'AI Models')
    return
}
$S = @{ model = 'qwen4'; thinking = 'on'; control = 'off'; files = 'off'; folder = ''; drive = 'C'; access = 'ro'
        approvals = 'ask'; browser = $true; terminal = $true; desktop = $true; how = 'task'; lastTask = ''; lastSandbox = 'local-cua' }
if (Test-Path $StateFile) {
    try { $saved = Get-Content $StateFile -Raw | ConvertFrom-Json
          foreach ($p in $saved.PSObject.Properties) { if ($S.ContainsKey($p.Name)) { $S[$p.Name] = $p.Value } } } catch { }
}
if (-not ($Models | Where-Object { $_.id -eq $S.model })) { $S.model = $Models[0].id }   # the saved model is not installed here
if ($S.files -eq 'drive') { $S.files = 'folder'; $S.folder = "$($S.drive):\" }

$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Local Models" Width="1040" Height="940" MinWidth="900" MinHeight="640" WindowStartupLocation="CenterScreen"
        Background="#0B1220" Foreground="#E5E7EB" FontFamily="Segoe UI" FontSize="14">
  <Window.Resources>
    <Style x:Key="Step" TargetType="TextBlock">
      <Setter Property="FontSize" Value="17"/><Setter Property="FontWeight" Value="SemiBold"/>
      <Setter Property="Margin" Value="0,13,0,6"/><Setter Property="Foreground" Value="#F8FAFC"/>
    </Style>
    <Style x:Key="Sub" TargetType="TextBlock">
      <Setter Property="Foreground" Value="#94A3B8"/><Setter Property="TextWrapping" Value="Wrap"/><Setter Property="FontSize" Value="12.5"/>
    </Style>
    <Style x:Key="Card" TargetType="RadioButton">
      <Setter Property="Foreground" Value="#E5E7EB"/><Setter Property="Margin" Value="0,0,10,0"/><Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="RadioButton">
            <Border x:Name="bd" Background="#111A2E" BorderBrush="#24304A" BorderThickness="2" CornerRadius="12" Padding="13,10">
              <ContentPresenter/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="bd" Property="BorderBrush" Value="#475A85"/></Trigger>
              <Trigger Property="IsChecked" Value="True">
                <Setter TargetName="bd" Property="BorderBrush" Value="#60A5FA"/><Setter TargetName="bd" Property="Background" Value="#17264A"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="CheckBox">
      <Setter Property="Foreground" Value="#E5E7EB"/><Setter Property="Margin" Value="0,5,22,5"/><Setter Property="VerticalContentAlignment" Value="Center"/>
    </Style>
    <Style x:Key="Plain" TargetType="RadioButton">
      <Setter Property="Foreground" Value="#E5E7EB"/><Setter Property="Margin" Value="0,5,22,5"/><Setter Property="VerticalContentAlignment" Value="Center"/>
    </Style>
    <Style x:Key="Btn" TargetType="Button">
      <Setter Property="Foreground" Value="#E5E7EB"/><Setter Property="Background" Value="#1C2740"/><Setter Property="Padding" Value="14,9"/>
      <Setter Property="Margin" Value="0,0,8,0"/><Setter Property="Cursor" Value="Hand"/><Setter Property="BorderThickness" Value="0"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border x:Name="b" Background="{TemplateBinding Background}" CornerRadius="9" Padding="{TemplateBinding Padding}">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="Opacity" Value="0.85"/></Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
  </Window.Resources>
  <Grid x:Name="RootGrid" Background="#0B1220">
    <Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="*"/><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/></Grid.RowDefinitions>
    <DockPanel Grid.Row="0" Margin="26,18,26,0">
      <TextBlock x:Name="StatusText" DockPanel.Dock="Right" Style="{StaticResource Sub}" VerticalAlignment="Center" TextAlignment="Right"/>
      <TextBlock Text="Local Models" FontSize="26" FontWeight="Bold" Foreground="#F8FAFC"/>
    </DockPanel>
    <ScrollViewer Grid.Row="1" VerticalScrollBarVisibility="Auto" Margin="26,0,16,0">
      <StackPanel Margin="0,0,10,10">
        <TextBlock Style="{StaticResource Step}" Text="1   Pick a model"/>
        <UniformGrid x:Name="ModelGrid" Columns="5"/>

        <TextBlock Style="{StaticResource Step}" Text="2   How should it answer?"/>
        <UniformGrid Columns="2">
          <RadioButton x:Name="ThinkOn" GroupName="think" Style="{StaticResource Card}">
            <StackPanel><TextBlock Text="Think first" FontWeight="SemiBold" FontSize="15"/>
              <TextBlock Style="{StaticResource Sub}" Text="Reasons for a few seconds, then answers. Better answers. Recommended."/></StackPanel>
          </RadioButton>
          <RadioButton x:Name="ThinkFast" GroupName="think" Style="{StaticResource Card}">
            <StackPanel><TextBlock FontWeight="SemiBold" FontSize="15"><Run Text="&#x26A1; " Foreground="#FACC15"/><Run Text="Fast"/></TextBlock>
              <TextBlock Style="{StaticResource Sub}" Text="Answers instantly without thinking. Less careful, more mistakes. Much quicker for computer tasks."/></StackPanel>
          </RadioButton>
        </UniformGrid>

        <TextBlock Style="{StaticResource Step}" Text="3   What may it touch?"/>
        <UniformGrid Columns="3">
          <RadioButton x:Name="CtlOff" GroupName="ctl" Style="{StaticResource Card}">
            <StackPanel><TextBlock Text="Nothing: just chat" FontWeight="SemiBold" FontSize="15"/>
              <TextBlock Style="{StaticResource Sub}" Text="A normal chat. It cannot open, click or change anything."/></StackPanel>
          </RadioButton>
          <RadioButton x:Name="CtlSandbox" GroupName="ctl" Style="{StaticResource Card}">
            <StackPanel><TextBlock Text="A sandbox computer" FontWeight="SemiBold" FontSize="15"/>
              <TextBlock Style="{StaticResource Sub}" Text="Its own separate desktop and web browser. None of your logins, none of your files unless you share a folder."/></StackPanel>
          </RadioButton>
          <RadioButton x:Name="CtlReal" GroupName="ctl" Style="{StaticResource Card}">
            <StackPanel><TextBlock Text="My real PC" FontWeight="SemiBold" FontSize="15" Foreground="#FDE68A"/>
              <TextBlock Style="{StaticResource Sub}" Text="Your real screen, mouse and keyboard, your files and anything you have open."/></StackPanel>
          </RadioButton>
        </UniformGrid>

        <Grid>
          <Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
          <StackPanel x:Name="FilesPanel" Grid.Column="0" Margin="0,0,18,0">
            <TextBlock x:Name="FilesHead" Style="{StaticResource Step}" Text="4   Files  (optional)"/>
            <CheckBox x:Name="FilesOn" Content="Let it see one folder of mine"/>
            <StackPanel x:Name="FolderRow" Margin="24,2,0,0">
              <TextBox x:Name="FolderBox" IsReadOnly="True" Background="#0F1830" Foreground="#E5E7EB" BorderBrush="#24304A" Padding="8,6"/>
              <StackPanel Orientation="Horizontal" Margin="0,6,0,0">
                <Button x:Name="Browse" Style="{StaticResource Btn}" Content="Choose folder..."/>
                <CheckBox x:Name="FilesRw" Content="and let it change files there" Margin="8,5,0,5"/>
              </StackPanel>
            </StackPanel>
            <TextBlock x:Name="FolderHint" Style="{StaticResource Sub}" Margin="24,4,0,0" Text="Read-only unless you tick the box. Pick a drive to share all of it."/>
          </StackPanel>
          <StackPanel x:Name="ControlPanel" Grid.Column="1">
            <TextBlock x:Name="ControlHead" Style="{StaticResource Step}" Text="5   While it works"/>
            <CheckBox x:Name="AskOn" Content="Ask me before each action"/>
            <TextBlock x:Name="AskHint" Style="{StaticResource Sub}" Margin="24,0,0,4" Text="Safer. Turning it off is 2 to 3 times faster."/>
            <WrapPanel x:Name="ToolsRow">
              <TextBlock Text="It may use:" VerticalAlignment="Center" Margin="0,0,12,0" Foreground="#94A3B8"/>
              <CheckBox x:Name="ToolBrowser" Content="Web browser" Margin="0,5,16,5"/>
              <CheckBox x:Name="ToolTerminal" Content="Terminal" Margin="0,5,16,5"/>
              <CheckBox x:Name="ToolDesktop" Content="Mouse and keyboard" Margin="0,5,0,5"/>
            </WrapPanel>
            <StackPanel x:Name="HowRow">
              <RadioButton x:Name="HowTask" GroupName="how" Style="{StaticResource Plain}" Content="One task: I say what to do and watch"/>
              <RadioButton x:Name="HowChat" GroupName="how" Style="{StaticResource Plain}" Content="A chat that uses the computer when I ask"/>
            </StackPanel>
          </StackPanel>
        </Grid>
      </StackPanel>
    </ScrollViewer>
    <StackPanel x:Name="TaskPanel" Grid.Row="2" Margin="26,6,26,0">
      <TextBlock x:Name="TaskHead" Text="Type the job you want it to do" Margin="0,0,0,2" FontWeight="SemiBold" FontSize="17" Foreground="#F8FAFC"/>
      <TextBlock x:Name="TaskExample" Style="{StaticResource Sub}" Margin="0,0,0,6" Text="Plain words, like asking a person. Example: Go to wikipedia.org and tell me the population of Lincoln, Nebraska."/>
      <TextBox x:Name="TaskBox" Height="58" AcceptsReturn="True" TextWrapping="Wrap" VerticalScrollBarVisibility="Auto"
               Background="#0F1830" Foreground="#F8FAFC" BorderBrush="#3B82F6" BorderThickness="2" Padding="9,7" FontSize="14.5"/>
    </StackPanel>
    <Border Grid.Row="3" Margin="26,10,26,0" Background="#101A30" CornerRadius="10" Padding="14,10">
      <StackPanel>
        <TextBlock x:Name="SummaryText" TextWrapping="Wrap" Foreground="#CBD5E1"/>
        <TextBlock x:Name="WarnText" TextWrapping="Wrap" Foreground="#FACC15" Margin="0,4,0,0"/>
      </StackPanel>
    </Border>
    <DockPanel Grid.Row="4" Margin="26,12,26,18">
      <Button x:Name="Start" DockPanel.Dock="Left" Style="{StaticResource Btn}" Background="#22C55E" Foreground="#052E16" FontWeight="Bold" FontSize="17" Padding="34,11" Content="Start"/>
      <StackPanel Orientation="Horizontal" HorizontalAlignment="Right">
        <Button x:Name="BtnWatch" Style="{StaticResource Btn}" Content="Watch the sandbox"/>
        <Button x:Name="BtnStop" Style="{StaticResource Btn}" Content="Stop the task"/>
        <Button x:Name="BtnStatus" Style="{StaticResource Btn}" Content="What is running?"/>
        <Button x:Name="BtnDown" Style="{StaticResource Btn}" Content="Shut everything down"/>
        <Button x:Name="BtnHelp" Style="{StaticResource Btn}" Content="Help" Margin="0"/>
      </StackPanel>
    </DockPanel>
  </Grid>
</Window>
'@
$win = [Windows.Markup.XamlReader]::Parse($xaml)
$ui = @{}
foreach ($n in 'RootGrid','StatusText','ModelGrid','ThinkOn','ThinkFast','CtlOff','CtlSandbox','CtlReal','FilesPanel','FilesOn','FolderRow','Browse',
               'FilesRw','FolderBox','FolderHint','ControlPanel','AskOn','ToolBrowser','ToolTerminal','ToolDesktop','HowRow','HowTask','HowChat',
               'TaskPanel','TaskBox','TaskHead','TaskExample','FilesHead','ControlHead','AskHint','ToolsRow','SummaryText','WarnText','Start','BtnWatch','BtnStop','BtnStatus','BtnDown','BtnHelp') { $ui[$n] = $win.FindName($n) }
try { $win.Icon = [Windows.Media.Imaging.BitmapFrame]::Create([Uri](Join-Path $Icons 'main.ico')) } catch { }

# ----- model cards -----
$cards = @{}
$cardStyle = $win.FindResource('Card'); $subStyle = $win.FindResource('Sub')
foreach ($m in $Models) {
    $rb = New-Object Windows.Controls.RadioButton; $rb.GroupName = 'model'; $rb.Style = $cardStyle; $rb.Tag = $m.id
    $sp = New-Object Windows.Controls.StackPanel
    $img = New-Object Windows.Controls.Image; $img.Width = 52; $img.Height = 52; $img.HorizontalAlignment = 'Left'; $img.Margin = '0,0,0,6'
    try { $dec = New-Object Windows.Media.Imaging.IconBitmapDecoder ([Uri](Join-Path $Icons ($m.icon + '.ico'))), 'None', 'OnLoad'
          $img.Source = ($dec.Frames | Sort-Object PixelWidth -Descending | Select-Object -First 1) } catch { }
    $name = New-Object Windows.Controls.TextBlock; $name.Text = $m.label; $name.FontWeight = 'SemiBold'; $name.FontSize = 15
    $pill = New-Object Windows.Controls.Border; $pill.CornerRadius = 8; $pill.Padding = '8,2'; $pill.Margin = '0,5,0,5'; $pill.HorizontalAlignment = 'Left'
    $pt = New-Object Windows.Controls.TextBlock; $pt.FontSize = 11.5; $pt.FontWeight = 'Bold'
    if ($m.kind -eq 'stock') { $pill.Background = '#14532D'; $pt.Foreground = '#BBF7D0'; $pt.Text = 'STOCK' }
    else { $pill.Background = '#7F1D1D'; $pt.Foreground = '#FECACA'; $pt.Text = 'UNCENSORED' }
    $pill.Child = $pt
    $bl = New-Object Windows.Controls.TextBlock; $bl.Text = $m.blurb; $bl.Style = $subStyle
    [void]$sp.Children.Add($img); [void]$sp.Children.Add($name); [void]$sp.Children.Add($pill); [void]$sp.Children.Add($bl)
    $rb.Content = $sp
    [void]$ui.ModelGrid.Children.Add($rb); $cards[$m.id] = $rb
}

# ----- state <-> controls -----
function Model { $Models | Where-Object { $_.id -eq $S.model } | Select-Object -First 1 }
function Save-State { [IO.File]::WriteAllText($StateFile, ($S | ConvertTo-Json), $Utf8) }
$script:loading = $true
if (-not $cards.ContainsKey($S.model)) { $S.model = 'qwen4' }
$cards[$S.model].IsChecked = $true
$ui.ThinkOn.IsChecked = ($S.thinking -eq 'on'); $ui.ThinkFast.IsChecked = ($S.thinking -ne 'on')
$ui.CtlOff.IsChecked = ($S.control -eq 'off'); $ui.CtlSandbox.IsChecked = ($S.control -eq 'sandbox'); $ui.CtlReal.IsChecked = ($S.control -eq 'realpc')
$ui.FilesOn.IsChecked = ($S.files -ne 'off'); $ui.FilesRw.IsChecked = ($S.access -eq 'rw'); $ui.FolderBox.Text = $S.folder
$ui.AskOn.IsChecked = ($S.approvals -eq 'ask')
$ui.ToolBrowser.IsChecked = [bool]$S.browser; $ui.ToolTerminal.IsChecked = [bool]$S.terminal; $ui.ToolDesktop.IsChecked = [bool]$S.desktop
$ui.HowTask.IsChecked = ($S.how -ne 'chat'); $ui.HowChat.IsChecked = ($S.how -eq 'chat')
$script:loading = $false

function Vis($el, [bool]$on) { $el.Visibility = if ($on) { 'Visible' } else { 'Collapsed' } }
function Update-View {
    if ($script:loading) { return }
    foreach ($id in $cards.Keys) { if ($cards[$id].IsChecked) { $S.model = $id } }
    $S.thinking  = if ($ui.ThinkOn.IsChecked) { 'on' } else { 'fast' }
    $S.control   = if ($ui.CtlSandbox.IsChecked) { 'sandbox' } elseif ($ui.CtlReal.IsChecked) { 'realpc' } else { 'off' }
    $S.folder    = $ui.FolderBox.Text
    $S.files     = if ($ui.FilesOn.IsChecked) { 'folder' } else { 'off' }
    $S.access    = if ($ui.FilesRw.IsChecked) { 'rw' } else { 'ro' }
    $S.approvals = if ($ui.AskOn.IsChecked) { 'ask' } else { 'auto' }
    $S.browser = [bool]$ui.ToolBrowser.IsChecked; $S.terminal = [bool]$ui.ToolTerminal.IsChecked; $S.desktop = [bool]$ui.ToolDesktop.IsChecked
    $S.how = if ($ui.HowChat.IsChecked -and $S.control -eq 'sandbox') { 'chat' } else { 'task' }

    $ctl = $S.control
    Vis $ui.FilesPanel ($ctl -ne 'realpc')
    Vis $ui.FolderRow ($S.files -ne 'off'); Vis $ui.FolderHint ($S.files -ne 'off')
    Vis $ui.ControlPanel $true
    Vis $ui.ToolsRow ($ctl -ne 'off')
    $ui.AskHint.Text = if ($ctl -ne 'off') { 'Safer. Turning it off is 2 to 3 times faster.' }
                       elseif ($S.files -ne 'off' -and $S.access -eq 'rw') { 'In a chat this covers changing files: it asks before each change.' }
                       else { 'A plain chat has no actions, so there is nothing to ask about. It matters once it may change files.' }
    Vis $ui.HowRow ($ctl -eq 'sandbox')
    Vis $ui.TaskPanel ($ctl -ne 'off' -and $S.how -eq 'task')
    $ui.Start.Content = if ($ctl -eq 'off' -or $S.how -eq 'chat') { 'Start chat' } else { 'Start task' }
    # Number the steps by what is showing, and let a lone panel use the full width.
    $filesShown = ($ctl -ne 'realpc'); $controlShown = $true
    $n = 4
    if ($filesShown) { $ui.FilesHead.Text = "$n   Files  (optional)"; $n++ }
    if ($controlShown) { $ui.ControlHead.Text = "$n   While it works"; $n++ }
    $ui.TaskHead.Text = "$n   Type the job you want it to do"
    [Windows.Controls.Grid]::SetColumn($ui.ControlPanel, $(if ($filesShown) { 1 } else { 0 }))
    [Windows.Controls.Grid]::SetColumnSpan($ui.ControlPanel, $(if ($filesShown) { 1 } else { 2 }))
    [Windows.Controls.Grid]::SetColumnSpan($ui.FilesPanel, $(if ($controlShown) { 1 } else { 2 }))
    $ui.TaskExample.Text = if ($ctl -eq 'realpc') { 'Plain words, like asking a person. Example: Open Notepad and write a short poem about Nebraska.' }
                           else { 'Plain words, like asking a person. Example: Go to wikipedia.org and tell me the population of Lincoln, Nebraska.' }

    $m = Model
    $who = "$($m.label)" + $(if ($m.kind -eq 'uncensored') { ' (uncensored)' } else { ' (stock)' })
    $t = "$who will " + $(if ($S.thinking -eq 'on') { 'think first, then answer' } else { 'answer instantly without thinking' }) + '. '
    $files = if ($S.files -eq 'off') { 'It cannot see your files.' }
             elseif (-not $S.folder) { 'No folder chosen yet.' }
             elseif ($S.access -eq 'rw') { "It can read and CHANGE files in $($S.folder)" + $(if ($ctl -eq 'off') { $(if ($S.approvals -eq 'ask') { ', asking you before each change.' } else { ' without asking.' }) } else { '.' }) }
             else { "It can read (not change) files in $($S.folder)." }
    if ($ctl -eq 'off') { $t += 'Plain chat: it cannot open, click or run anything. ' + $files }
    else {
        $tools = @(); if ($S.browser) { $tools += 'a web browser' }; if ($S.terminal) { $tools += 'a terminal' }; if ($S.desktop) { $tools += 'mouse and keyboard' }
        $toolText = if ($tools.Count) { 'It may use ' + ($tools -join ', ') + '.' } else { 'Every tool is switched off, so it can only look.' }
        $ask = if ($S.how -eq 'chat') { $(if ($S.approvals -eq 'ask') { 'You approve each computer task once before it starts.' } else { 'Computer tasks start without asking.' }) }
               elseif ($S.approvals -eq 'ask') { 'It asks you before each action.' } else { 'It acts without asking you.' }
        if ($ctl -eq 'sandbox') { $t += "It works on a separate sandbox computer, not your PC. $toolText $ask $files" }
        else { $t += "It works on YOUR REAL PC: your screen, your files and anything you have open. $toolText $ask" }
        if (-not $m.eyes) { $t += ' Gemma cannot see pictures, so it does the planning and stock Qwen 4 looks at the screen.' }
    }
    $ui.SummaryText.Text = $t
    $warn = ''
    if ($m.kind -eq 'uncensored' -and $ctl -ne 'off' -and ($ctl -eq 'realpc' -or $S.approvals -eq 'auto')) {
        $bits = @(); if ($ctl -eq 'realpc') { $bits += 'control of your real PC' }; if ($S.approvals -eq 'auto') { $bits += 'every action without asking you first' }
        $warn = "Heads up: this model has its refusals removed, and these settings give it " + ($bits -join ' and ') + '. "Stop the task" ends it.'
    } elseif ($ctl -eq 'realpc') { $warn = 'Keep your hands off the mouse and keyboard while it works on your real PC.' }
    $ui.WarnText.Text = $warn; Vis $ui.WarnText ([bool]$warn)
}
$handler = { Update-View }
foreach ($c in @($cards.Values) + $ui.ThinkOn, $ui.ThinkFast, $ui.CtlOff, $ui.CtlSandbox, $ui.CtlReal, $ui.HowTask, $ui.HowChat) { $c.Add_Checked($handler) }
foreach ($c in $ui.FilesOn, $ui.FilesRw, $ui.AskOn, $ui.ToolBrowser, $ui.ToolTerminal, $ui.ToolDesktop) { $c.Add_Checked($handler); $c.Add_Unchecked($handler) }

function Run-Menu([string[]]$more, [switch]$Hidden) {
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $Here 'main-menu.ps1')) + $more
    if ($Hidden) { Start-Process powershell.exe -ArgumentList $a -WindowStyle Hidden } else { Start-Process powershell.exe -ArgumentList $a }
}
function Refresh-Status {
    $t = 'model server: off'
    try { $r = (Invoke-RestMethod http://127.0.0.1:9292/running -TimeoutSec 1).running
          $t = if ($r) { 'loaded now: ' + (($r | ForEach-Object { $_.model }) -join ', ') } else { 'model server: on, nothing loaded' } } catch { }
    $ui.StatusText.Text = $t
}

$ui.Browse.Add_Click({
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog; $dlg.Description = 'Folder the model may see'
    if ($ui.FolderBox.Text -and (Test-Path $ui.FolderBox.Text)) { $dlg.SelectedPath = $ui.FolderBox.Text }
    if ($dlg.ShowDialog() -eq 'OK') { $ui.FolderBox.Text = $dlg.SelectedPath; Update-View }
})
$ui.Start.Add_Click({
    Update-View
    if ($S.control -ne 'realpc' -and $S.files -ne 'off' -and (-not $S.folder -or -not (Test-Path $S.folder))) {
        [void][Windows.MessageBox]::Show('Choose the folder first (or untick "Let it see one folder of mine").', 'Local Models'); return }
    $more = @('-Go')
    if ($S.control -ne 'off' -and $S.how -eq 'task') {
        $task = $ui.TaskBox.Text.Trim()
        if (-not $task) { [void][Windows.MessageBox]::Show('Type the job you want it to do in the big box first.', 'Local Models'); return }
        $tf = Join-Path $Root 'runs\_queries\_from-window.txt'
        New-Item -ItemType Directory -Force (Split-Path $tf) | Out-Null
        [IO.File]::WriteAllText($tf, $task, $Utf8)
        $more += @('-TaskFile', $tf)
    }
    Save-State
    Run-Menu $more
})
$ui.BtnWatch.Add_Click({ Run-Menu @('-Do', 'viewer') -Hidden })
$ui.BtnStop.Add_Click({ Run-Menu @('-Do', 'stop') })
$ui.BtnStatus.Add_Click({ Run-Menu @('-Do', 'status') })
$ui.BtnDown.Add_Click({ if ([Windows.MessageBox]::Show('Stop any running task, the sandbox, and the model server?', 'Local Models', 'YesNo') -eq 'Yes') { Run-Menu @('-Do', 'shutdown') } })
$ui.BtnHelp.Add_Click({ Start-Process notepad.exe (Join-Path $Root 'README.md') })
$win.Add_Closing({ Update-View; Save-State })

$wa = [Windows.SystemParameters]::WorkArea
if ($win.Height -gt $wa.Height - 16) { $win.Height = $wa.Height - 16 }
if ($win.Width -gt $wa.Width - 16) { $win.Width = $wa.Width - 16 }
Update-View
Refresh-Status
if ($Render) {
    $w = 1040; $h = 940
    $ui.RootGrid.Measure((New-Object Windows.Size $w, $h)); $ui.RootGrid.Arrange((New-Object Windows.Rect 0, 0, $w, $h)); $ui.RootGrid.UpdateLayout()
    $rtb = New-Object Windows.Media.Imaging.RenderTargetBitmap $w, $h, 96, 96, ([Windows.Media.PixelFormats]::Pbgra32)
    $rtb.Render($ui.RootGrid)
    $enc = New-Object Windows.Media.Imaging.PngBitmapEncoder; $enc.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($rtb))
    $fs = [IO.File]::Create($Render); $enc.Save($fs); $fs.Close()
    "rendered $Render"
    return
}
$timer = New-Object Windows.Threading.DispatcherTimer; $timer.Interval = [TimeSpan]::FromSeconds(6); $timer.Add_Tick({ Refresh-Status }); $timer.Start()
[void]$win.ShowDialog()
