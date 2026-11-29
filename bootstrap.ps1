# Survival Drive – setup bootstrap for Windows (x64).
#
#   irm https://raw.githubusercontent.com/rodrigocava/offline-survival-thumbdrive/main/bootstrap.ps1 | iex
#   (or, from a checkout:  powershell -ExecutionPolicy Bypass -File bootstrap.ps1)
#
# Downloads a private Python (python-build-standalone, checksum-pinned) and the app into
# %LOCALAPPDATA%\survival-drive, then opens the setup wizard at http://localhost:8765/setup.
# Nothing is installed system-wide; delete that folder to remove it all.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest is very slow with the progress bar

# Where the app's source archive comes from when this script isn't run from a checkout.
# Set at release time (see DEPLOY.md); $env:SURVIVAL_APP_URL overrides it.
$AppUrl = if ($env:SURVIVAL_APP_URL) { $env:SURVIVAL_APP_URL } else { 'https://github.com/rodrigocava/offline-survival-thumbdrive/archive/refs/heads/main.tar.gz' }

$PbsTag = '20261124'
$PyVersion = '3.13.18'
$Sha = 'a455077dd29dd8637b3ab6d745fc0a210d3504a0dd6bd31195ce1e11a81ec9ae'
if ([Environment]::Is64BitOperatingSystem -eq $false -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
  throw 'Only 64-bit Windows on Intel/AMD (x64) is supported.'
}

function Say($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }

$Cache = Join-Path $env:LOCALAPPDATA 'survival-drive'
$PyDir = Join-Path $Cache "python-$PyVersion"
$Py = Join-Path $PyDir 'python.exe'
New-Item -ItemType Directory -Force -Path $Cache | Out-Null

# 1. Private Python
if (-not (Test-Path $Py)) {
  Say "Downloading Python $PyVersion (about 25 MB)"
  $name = "cpython-$PyVersion%2B$PbsTag-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
  $archive = Join-Path $Cache 'python.tar.gz'
  Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/python-build-standalone/releases/download/$PbsTag/$name" -OutFile $archive
  if ((Get-FileHash -Algorithm SHA256 $archive).Hash.ToLower() -ne $Sha) {
    Remove-Item $archive -Force
    throw 'The Python download is corrupted (checksum mismatch). Please run this again.'
  }
  $extract = Join-Path $Cache 'python-extract'
  if (Test-Path $extract) { Remove-Item -Recurse -Force $extract }
  New-Item -ItemType Directory -Force -Path $extract | Out-Null
  tar -xzf $archive -C $extract          # tar.exe ships with Windows 10 1803+
  if ($LASTEXITCODE) { throw 'Could not unpack Python.' }
  if (Test-Path $PyDir) { Remove-Item -Recurse -Force $PyDir }
  Move-Item (Join-Path $extract 'python') $PyDir
  Remove-Item -Recurse -Force $extract, $archive
}

# 2. Packages the setup needs (routing build, services directory, cards)
Say 'Installing packages (pyvalhalla, osmium, reportlab, cryptography)'
& $Py -m pip install --quiet --disable-pip-version-check --no-input --upgrade pyvalhalla osmium reportlab cryptography
if ($LASTEXITCODE) { throw 'Installing Python packages failed.' }

# 3. The app: this checkout, or the release archive
$Src = $null
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'app\app.py'))) { $Src = $PSScriptRoot }
else {
  if ($AppUrl.StartsWith('__')) { throw 'No app archive URL configured – run this from a checkout, or set $env:SURVIVAL_APP_URL.' }
  Say 'Downloading the app'
  $zip = Join-Path $Cache 'app.tar.gz'
  Invoke-WebRequest -UseBasicParsing -Uri $AppUrl -OutFile $zip
  $new = Join-Path $Cache 'app-new'
  if (Test-Path $new) { Remove-Item -Recurse -Force $new }
  New-Item -ItemType Directory -Force -Path $new | Out-Null
  tar -xzf $zip -C $new --strip-components 1
  if ($LASTEXITCODE) { throw 'Could not unpack the app.' }
  $Src = Join-Path $Cache 'app'
  if (Test-Path $Src) { Remove-Item -Recurse -Force $Src }
  Move-Item $new $Src
  Remove-Item $zip -Force
}

Say 'Opening the setup page – keep this window open until the drive is ready (Ctrl+C to stop)'
& $Py (Join-Path $Src 'app\app.py') @args
