<#
.SYNOPSIS
  Cleanly uninstalls REA-Snip shortcuts and registry entries (keeps your saved captures and notes safe).
#>
$ErrorActionPreference = "SilentlyContinue"
Write-Host "Removing REA-Snip background process and Windows integrations..." -ForegroundColor Cyan

Get-Process -Name "REA-Snip" | Stop-Process -Force
Remove-Item (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\REA-Snip.lnk") -Force
Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "REASnip"
Remove-Item -Path "HKCU:\Software\Classes\*\shell\REASnip" -Recurse -Force

Write-Host "Done. Your saved captures (%LOCALAPPDATA%\REA-Snip) and notes (Documents\REA-Snip-Notes) were kept untouched." -ForegroundColor Green
