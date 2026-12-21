# setup.ps1 - what Install.bat runs. Windows PowerShell 5.1, nothing to install first.
# 1. Dolphin: uses Dolphin\ in this folder, or ..\dolphin\, or downloads the pinned release into Dolphin\ (portable).
# 2. Python: uses an installed Python 3 that really runs, or downloads the official embeddable Python into .cache\python.
# 3. Asks once for the games folder, then runs scripts\dolphin_settings.py install (game add-ons + controllers).
# 4. Puts a Dolphin shortcut on the Desktop and starts Dolphin.
# Both downloads are checked against the SHA-256 below before use.
# Options, for people and AI agents: -Games <folder> (no folder window), -NoStart, -NoShortcut.
param([string]$Games, [switch]$NoStart, [switch]$NoShortcut)
$ErrorActionPreference = 'Stop'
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
    & $curl -L --fail --progress-bar -o "$out.part" $url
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
if (-not (Test-Path (Join-Path $dol 'Dolphin.exe')) -and (Test-Path (Join-Path $beside 'Dolphin.exe'))) { $dol = $beside }
if (-not (Test-Path (Join-Path $dol 'Dolphin.exe'))) {
    Step 'Downloading Dolphin (20 MB)...'
    $archive = Join-Path $cache 'dolphin-2609b-x64.7z'
    Get-Checked $DolphinUrl $DolphinSha $archive
    $unpack = Join-Path $cache 'dolphin-unpack'
    if (Test-Path $unpack) { Remove-Item -Recurse -Force $unpack }
    New-Item -ItemType Directory $unpack | Out-Null
    & $tar -xf $archive -C $unpack
    if ($LASTEXITCODE -ne 0) { Fail 'Could not unpack Dolphin. Windows 10 (version 1803) or newer is needed.' }
    Move-Item (Join-Path $unpack 'Dolphin-x64') $dol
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
        & $try[0] $pre -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>$null  # the Microsoft Store stub fails here
        if ($LASTEXITCODE -eq 0) { $py = $try; break }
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
    if (-not (Test-Path $Games -PathType Container)) { Fail "No folder at $Games" }
    $installArgs += @('--games', $Games)
} elseif (-not $hasGames) {
    Step 'Pick the folder where your Wii and GameCube games are. (Cancel to skip: you can add it in Dolphin later.)'
    Add-Type -AssemblyName System.Windows.Forms
    $pick = New-Object System.Windows.Forms.FolderBrowserDialog
    $pick.Description = 'The folder with your Wii and GameCube games'
    $owner = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true }
    if ($pick.ShowDialog($owner) -eq 'OK') { $installArgs += @('--games', $pick.SelectedPath) }
    $owner.Dispose()
}
Step 'Setting up controllers and game add-ons...'
& $py[0] @($py | Select-Object -Skip 1) $installArgs
if ($LASTEXITCODE -ne 0) { Fail 'Something went wrong: read the message above.' }

# 4. Shortcut and start
if (-not $NoShortcut) {
    $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Dolphin.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $s = $shell.CreateShortcut($lnk)
    $s.TargetPath = Join-Path $dol 'Dolphin.exe'
    $s.WorkingDirectory = $dol
    $s.Save()
}
if ($NoStart) { Step 'Done.' } else { Step 'Done. Dolphin is starting: double-click a game to play.' }
if (-not $NoShortcut) { Write-Host 'Next time, open Dolphin from the shortcut on your Desktop.' }
if (-not $NoStart) { Start-Process (Join-Path $dol 'Dolphin.exe') -WorkingDirectory $dol }
