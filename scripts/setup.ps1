# setup.ps1 - what Install.bat runs. Windows PowerShell 5.1, nothing to install first.
# 1. Dolphin: uses Dolphin\ in this folder, or ..\dolphin\, or downloads the pinned release into Dolphin\ (portable).
# 2. Python: uses an installed Python 3 that really runs, or downloads the official embeddable Python into .cache\python.
# 3. Asks once for the games folder, then runs scripts\dolphin_settings.py install (game add-ons + controllers).
# 4. Starts the controller helper at every login (Startup folder), puts a Dolphin shortcut on the Desktop and
#    starts Dolphin. The helper (scripts\pads.py watch, no window) wakes up only while Dolphin is open.
# Both downloads are checked against the SHA-256 below before use.
# Options, for people and AI agents: -Games <folder> (no folder prompt, no "press A" question), -NoStart, -NoShortcut.
param([string]$Games, [switch]$NoStart, [switch]$NoShortcut)
$ErrorActionPreference = 'Stop'
# PowerShell 7 started from a PowerShell 7 window leaks its module folders into Windows PowerShell 5.1,
# whose built-in commands then fail to load. Keep only folders 5.1 understands.
if ($PSVersionTable.PSVersion.Major -lt 6) {
    $env:PSModulePath = ($env:PSModulePath -split ';' | Where-Object { $_ -and $_ -notmatch '\\PowerShell\\(7|Modules)' -or $_ -match 'WindowsPowerShell' }) -join ';'
}
$ProgressPreference = 'SilentlyContinue'

$DolphinUrl = 'https://dl.dolphin-emu.org/releases/2609b/dolphin-2609b-x64.7z'
$DolphinSha = '926eb7594d885b4fba8fd9807058d90618efab4b3d75d1ef297022ba14925133'
$PythonUrl  = 'https://www.python.org/ftp/python/3.15.3/python-3.15.3-embed-amd64.zip'
$PythonSha  = '7a81e95e5d28752c0a22b3eb6511738ce22749c78d58785bcd41678477b1be50'

$repo  = Split-Path -Parent $PSScriptRoot
$cache = Join-Path $repo '.cache'
$tar   = Join-Path $env:SystemRoot 'System32\tar.exe'
$curl  = Join-Path $env:SystemRoot 'System32\curl.exe'

function Step($text) { Write-Host ''; Write-Host $text -ForegroundColor Cyan }
function Fail($text) { Write-Host ''; Write-Host $text -ForegroundColor Red; exit 1 }

function Get-Sha($path) {
    $f = [IO.File]::OpenRead($path)
    try { -join ([Security.Cryptography.SHA256]::Create().ComputeHash($f) | ForEach-Object { $_.ToString('x2') }) } finally { $f.Close() }
}

function Get-Checked($url, $sha, $out) {
    if ((Test-Path $out) -and ((Get-Sha $out) -eq $sha)) { return }
    New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null
    $show = @(if ($Games) { '-sS' } else { '--progress-bar' })  # keep an array for native-command splatting
    & $curl -L --fail @show -o "$out.part" $url
    if ($LASTEXITCODE -ne 0) { Fail "Download failed. Check your internet connection, then double-click Install.bat again." }
    if ((Get-Sha "$out.part") -ne $sha) {
        Remove-Item "$out.part"
        Fail "The download from $url was not the expected file, so it was not used. Try again later."
    }
    Move-Item -Force "$out.part" $out
}

# 1. Dolphin
$dol = Join-Path $repo 'Dolphin'
$beside = Join-Path (Split-Path $repo) 'dolphin'
# A portable Dolphin already beside this folder is reused. A normal install is left alone (its saves live in Documents).
if (-not (Test-Path (Join-Path $dol 'Dolphin.exe')) -and (Test-Path (Join-Path $beside 'portable.txt'))) { $dol = $beside }
if (-not (Test-Path (Join-Path $dol 'Dolphin.exe'))) {
    Step 'Downloading Dolphin (20 MB)...'
    $archive = Join-Path $cache 'dolphin-2609b-x64.7z'
    Get-Checked $DolphinUrl $DolphinSha $archive
    $unpack = Join-Path $cache 'dolphin-unpack'
    if (Test-Path $unpack) { Remove-Item -Recurse -Force $unpack }
    New-Item -ItemType Directory $unpack | Out-Null
    & $tar -xf $archive -C $unpack
    if ($LASTEXITCODE -ne 0) { Fail 'Could not unpack Dolphin. Windows 10 (version 1803) or newer is needed.' }
    New-Item -ItemType Directory -Force $dol | Out-Null  # may already hold User\ (saves) from an earlier copy
    Copy-Item -Recurse -Force (Join-Path $unpack 'Dolphin-x64\*') $dol
    Remove-Item -Recurse -Force $unpack
}
$portable = Join-Path $dol 'portable.txt'
if (-not (Test-Path $portable)) { New-Item -ItemType File $portable | Out-Null }  # keeps settings and saves in this folder
Write-Host "Dolphin: $dol"

if (Get-Process Dolphin -ErrorAction SilentlyContinue) { Fail 'Close Dolphin, then double-click Install.bat again.' }

# 2. Python
$py = $null
foreach ($try in @(@('py', '-3'), @('python'))) {
    if (Get-Command $try[0] -ErrorAction SilentlyContinue) {
        $pre = @($try | Select-Object -Skip 1)
        # The Microsoft Store stand-in and an empty py launcher fail here. They write to the error stream,
        # which 'Stop' would turn into a crash, so this one check runs with 'Continue'.
        $ErrorActionPreference = 'Continue'
        try { & $try[0] $pre -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>$null; $ok = $LASTEXITCODE -eq 0 } catch { $ok = $false }
        $ErrorActionPreference = 'Stop'
        if ($ok) { $py = $try; break }
    }
}
if (-not $py) {
    $embedded = Join-Path $cache 'python\python.exe'
    if (-not (Test-Path $embedded)) {
        Step 'Downloading Python for this folder only (13 MB)...'
        $zip = Join-Path $cache 'python-embed.zip'
        Get-Checked $PythonUrl $PythonSha $zip
        New-Item -ItemType Directory -Force (Split-Path $embedded) | Out-Null
        & $tar -xf $zip -C (Split-Path $embedded)
        if ($LASTEXITCODE -ne 0) { Fail 'Could not unpack Python.' }
    }
    $py = @($embedded)
}

# 3. Games folder (asked once) and the install itself
$installArgs = @('-B', (Join-Path $repo 'scripts\dolphin_settings.py'), '--dol', $dol, 'install')
$ini = Join-Path $dol 'User\Config\Dolphin.ini'
$hasGames = (Test-Path $ini) -and (Select-String -Path $ini -Pattern '^\s*ISOPath0\s*=' -Quiet)
if ($Games) {
    $Games = $Games.TrimEnd('\')  # a trailing \ would escape the closing quote on the way to Python
    if ($Games -match '^[A-Za-z]:$') { $Games += '\.' }
    if (-not (Test-Path $Games -PathType Container)) { Fail "No folder at $Games" }
    $installArgs += @('--games', $Games, '--no-ask')  # -Games means a script or agent runs this: nobody is there to press A
} elseif (-not $hasGames) {
    Step 'Enter the folder where your Wii and GameCube games are (or press Enter to skip).'
    while ($true) {
        $folder = (Read-Host 'Games folder').Trim().Trim('"')
        if (-not $folder) { break }
        if (Test-Path -LiteralPath $folder -PathType Container) {
            $folder = (Get-Item -LiteralPath $folder).FullName.TrimEnd('\')
            if ($folder -match '^[A-Za-z]:$') { $folder += '\.' }
            $installArgs += @('--games', $folder)
            break
        }
        Write-Host "No folder at $folder. Try again or press Enter to skip."
    }
}
Step 'Setting up controllers and game add-ons...'
& $py[0] @($py | Select-Object -Skip 1) $installArgs
if ($LASTEXITCODE -ne 0) { Fail 'Something went wrong: read the message above.' }

# 4. The controller helper, started at every login, and a plain Dolphin shortcut
# The helper (scripts\pads.py watch) sleeps until Dolphin opens, however it is opened, and while Dolphin runs it
# gives each controller that connects the next free player. It needs a windowless Python: the py launcher's pyw.exe
# keeps working after a Python upgrade; otherwise the pythonw.exe beside the Python used above. Its path is read as
# UTF-8 so that folder names with accents survive.
$pyw, $pre = $null, ''
$pywLauncher = Get-Command pyw -ErrorAction SilentlyContinue
if ($py[0] -eq 'py' -and $pywLauncher) {
    $pyw, $pre = $pywLauncher.Source, '-3 '
} elseif ($py[0] -like '*\python.exe') {
    $pyw = Join-Path (Split-Path $py[0]) 'pythonw.exe'
} else {
    $enc, $env:PYTHONIOENCODING = [Console]::OutputEncoding, 'utf-8'
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    $exe = & $py[0] @($py | Select-Object -Skip 1) -c 'import sys; print(sys.executable)'
    [Console]::OutputEncoding, $env:PYTHONIOENCODING = $enc, $null
    if ($exe) { $pyw = Join-Path (Split-Path $exe) 'pythonw.exe' }
}
$shell = New-Object -ComObject WScript.Shell
$helperArgs = '{0}"{1}" --dol "{2}" watch' -f $pre, (Join-Path $repo 'scripts\pads.py'), $dol
$startup = Join-Path ([Environment]::GetFolderPath('Startup')) 'Dolphin controller helper.lnk'
if ($pyw -and (Test-Path $pyw)) {
    $s = $shell.CreateShortcut($startup)
    $s.TargetPath = $pyw
    $s.Arguments = $helperArgs
    $s.WorkingDirectory = $repo
    $s.Description = 'Gives every controller a player in Dolphin, even mid-game. Sleeps while Dolphin is closed.'
    $s.IconLocation = (Join-Path $dol 'Dolphin.exe') + ',0'
    $s.Save()
    # Start it now too; a helper that is already running stays the only one.
    Start-Process -FilePath $pyw -ArgumentList $helperArgs -WorkingDirectory $repo
} else {
    Write-Host 'Note: no pythonw.exe found, so controllers that connect mid-game cannot get a player. Install Python from python.org, then double-click Install.bat again.'
}
if (-not $NoShortcut) {
    # Opening Dolphin any way works; this is only so it is easy to find.
    $s = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Dolphin.lnk'))
    $s.TargetPath = Join-Path $dol 'Dolphin.exe'
    $s.Arguments = ''
    $s.WorkingDirectory = $dol
    $s.Description = 'Opens Dolphin'
    $s.IconLocation = (Join-Path $dol 'Dolphin.exe') + ',0'
    $s.Save()
}
if ($NoStart) { Step 'Done.' } else { Step 'Done. Dolphin is starting: double-click a game to play.' }
Write-Host 'From now on, just open Dolphin. Controllers get players by themselves, even ones you plug in mid-game.'
if (-not $NoStart) { Start-Process (Join-Path $dol 'Dolphin.exe') -WorkingDirectory $dol }
