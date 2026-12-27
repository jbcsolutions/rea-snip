# Build REA-Snip.exe using Windows' built-in .NET Framework 4.8 compiler (zero external SDK/Electron bloat!)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $Csc)) { throw "csc.exe not found at $Csc" }

$WpfRef = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF"
$OutExe = Join-Path $Root "REA-Snip.exe"
$Src = Join-Path $Root "src\ReaSnip.cs"

$argsList = @(
    "/nologo",
    "/target:winexe",
    "/optimize+",
    "/platform:x64",
    "/out:$OutExe",
    "/r:System.dll",
    "/r:System.Core.dll",
    "/r:System.Drawing.dll",
    "/r:System.Windows.Forms.dll",
    "/r:System.Web.Extensions.dll",
    "/r:Microsoft.CSharp.dll",
    "/r:$WpfRef\UIAutomationClient.dll",
    "/r:$WpfRef\UIAutomationTypes.dll",
    "/r:$WpfRef\WindowsBase.dll",
    $Src
)

Write-Host "Compiling REA-Snip.exe..." -ForegroundColor Cyan
& $Csc @argsList
if ($LASTEXITCODE -ne 0) { throw "Compilation failed with exit code $LASTEXITCODE" }

$sizeKb = [Math]::Round((Get-Item $OutExe).Length / 1KB, 1)
Write-Host "Built $OutExe ($sizeKb KB)" -ForegroundColor Green
