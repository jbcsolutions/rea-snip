<#
.SYNOPSIS
  Ultra-easy 1-step installer, builder, and launcher for REA-Snip on Windows 10/11.
.DESCRIPTION
  1. Checks Python 3.10+ (offers winget hint if absent).
  2. Sets up a small local .venv and installs Pillow + NumPy + OpenCV-headless (or uses existing Python with -SkipVenv).
  3. Compiles REA-Snip.exe (~75 KB native binary) with Windows' built-in .NET 4.8 compiler (no SDK required).
  4. Adds a clean Start Menu shortcut (optional Explorer right-click menu & silent Windows Startup).
  5. Launches REA-Snip into the system tray (opens 1-click Setup window automatically on first run).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\install.ps1
  powershell -ExecutionPolicy Bypass -File .\install.ps1 -AddContextMenu -StartWithWindows
#>
param(
    [switch]$AddContextMenu,
    [switch]$StartWithWindows,
    [switch]$OpenSetup,
    [switch]$SkipVenv,
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Exe  = Join-Path $Root "REA-Snip.exe"
$Req  = Join-Path $Root "requirements.txt"

Write-Host "=== REA-Snip Setup ===" -ForegroundColor Cyan

# 1. Verify Python 3 is installed
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) { $pyCmd = Get-Command py -ErrorAction SilentlyContinue }
if (-not $pyCmd) {
    Write-Host "Python 3.10+ was not found on PATH." -ForegroundColor Red
    Write-Host "Install it in one command, then re-run setup.bat:" -ForegroundColor Yellow
    Write-Host "  winget install Python.Python.3.12" -ForegroundColor White
    exit 1
}

# 2. Prepare lightweight isolated .venv (skipped if -SkipVenv or system Python already has pillow+numpy)
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
$activePy = $pyCmd.Source
if (-not $SkipVenv) {
    $sysHasDeps = $false
    try {
        & $activePy -c "import PIL, numpy" 2>$null
        if ($LASTEXITCODE -eq 0) { $sysHasDeps = $true }
    } catch { }

    if (Test-Path $venvPy) {
        $activePy = $venvPy
        Write-Host "Using local .venv Python." -ForegroundColor Gray
    } elseif (-not $sysHasDeps) {
        Write-Host "Creating isolated .venv and installing lightweight image packages..." -ForegroundColor Cyan
        & $activePy -m venv (Join-Path $Root ".venv")
        & $venvPy -m pip install --upgrade pip --quiet
        & $venvPy -m pip install -r $Req --quiet
        $activePy = $venvPy
        Write-Host "Python packages ready." -ForegroundColor Green
    } else {
        Write-Host "System Python already has required packages (Pillow + NumPy)." -ForegroundColor Gray
    }
}

# 3. Compile native 75 KB executable if missing or source changed
$Src = Join-Path $Root "src\ReaSnip.cs"
if (-not (Test-Path $Exe) -or ((Get-Item $Src).LastWriteTime -gt (Get-Item $Exe).LastWriteTime)) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "build.ps1")
}

# 4. Verify engine health
$testOut = & $activePy (Join-Path $Root "engine\rea_snip_engine.py") test 2>&1
Write-Host "Engine check: $testOut" -ForegroundColor Gray

# 5. Create clean Start Menu shortcut
try {
    $startDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
    $lnkPath  = Join-Path $startDir "REA-Snip.lnk"
    $ws = New-Object -ComObject WScript.Shell
    $sc = $ws.CreateShortcut($lnkPath)
    $sc.TargetPath = $Exe
    $sc.WorkingDirectory = $Root
    $sc.Description = "REA-Snip — Lightweight Universal Screen, File & Browser Extractor"
    $sc.Save()
    Write-Host "Start Menu shortcut ready: $lnkPath" -ForegroundColor Green
} catch {
    Write-Host "Shortcut note: $_" -ForegroundColor Yellow
}

# 6. Optional Explorer right-click menu on any local file (current user only, no Admin needed)
if ($AddContextMenu) {
    $regBase = "HKCU:\Software\Classes\*\shell\REASnip"
    New-Item -Path "$regBase\command" -Force | Out-Null
    Set-ItemProperty -Path $regBase -Name "(Default)" -Value "Extract with REA-Snip"
    Set-ItemProperty -Path $regBase -Name "Icon" -Value $Exe
    Set-ItemProperty -Path "$regBase\command" -Name "(Default)" -Value "`"$Exe`" --file `"%1`""
    Write-Host "Added Explorer right-click menu: Extract with REA-Snip" -ForegroundColor Green
}

# 7. Optional silent Windows startup (0% idle CPU, 0 idle network bytes)
if ($StartWithWindows) {
    Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "REASnip" -Value "`"$Exe`""
    Write-Host "Enabled silent Windows startup." -ForegroundColor Green
}

if (-not $NoLaunch) {
    Get-Process -Name "REA-Snip" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 200
    if ($OpenSetup) {
        Start-Process -FilePath $Exe -ArgumentList @("--setup") -WorkingDirectory $Root
    } else {
        Start-Process -FilePath $Exe -WorkingDirectory $Root
    }
    Write-Host "REA-Snip is running in your system tray. Press Ctrl+Alt+S (or click the tray icon) to snip!" -ForegroundColor Green
}
