@echo off
setlocal
title REA-Snip — Easy Setup
echo.
echo  =============================================
echo   REA-Snip  —  30-Second Windows Setup
echo  =============================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
if errorlevel 1 (
    echo.
    echo  Setup encountered an issue above. Press any key to close.
    pause >nul
    exit /b 1
)
echo.
echo  Done! REA-Snip is running in your system tray.
echo  Press Ctrl+Alt+S (or click the tray icon) anytime to snip.
timeout /t 4 >nul
