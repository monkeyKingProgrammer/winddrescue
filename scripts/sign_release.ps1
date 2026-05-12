$ErrorActionPreference = "Stop"

param(
    [string]$PfxPath,
    [string]$PfxPassword,
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)

$signtool = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin" -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending |
    Select-Object -First 1 -ExpandProperty FullName

if (-not $signtool) {
    throw "signtool.exe not found. Install the Windows SDK first."
}

if (-not $PfxPath) {
    throw "Provide -PfxPath to a code-signing certificate."
}

$targets = @(
    ".\dist\winddrescue.exe",
    ".\dist\winddrescue-ui.exe",
    ".\release\winddrescue-installer.exe"
) | Where-Object { Test-Path $_ }

if (-not $targets) {
    throw "No signable targets found. Build the release first."
}

foreach ($target in $targets) {
    & $signtool sign /fd SHA256 /f $PfxPath /p $PfxPassword /tr $TimestampUrl /td SHA256 $target
}

Write-Host "Signed targets:"
$targets | ForEach-Object { Write-Host " - $_" }
