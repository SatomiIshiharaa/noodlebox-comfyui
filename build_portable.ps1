$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Root

$Py = (Get-Command python.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
if (-not $Py) {
    Write-Host 'python.exe not found in PATH. Install Python 3.10+ and pyinstaller first.' -ForegroundColor Red
    exit 1
}

Write-Host '[1/3] Running PyInstaller (NoodleBox.spec)...' -ForegroundColor Cyan
& $Py -m PyInstaller --noconfirm --clean NoodleBox.spec

$OutDir = Join-Path $Root 'dist\NoodleBox'
if (-not (Test-Path -LiteralPath (Join-Path $OutDir 'NoodleBox.exe'))) {
    Write-Host 'Build failed: NoodleBox.exe not found.' -ForegroundColor Red
    exit 1
}

Write-Host '[2/3] Placing portable.flag & NOODLEBOX_AGENT_GUIDE.md next to EXE...' -ForegroundColor Cyan
Set-Content -LiteralPath (Join-Path $OutDir 'portable.flag') -Value 'portable=true' -Encoding UTF8
Copy-Item -LiteralPath (Join-Path $Root 'NOODLEBOX_AGENT_GUIDE.md') -Destination (Join-Path $OutDir 'NOODLEBOX_AGENT_GUIDE.md') -Force
Copy-Item -LiteralPath (Join-Path $Root 'LICENSE') -Destination (Join-Path $OutDir 'LICENSE') -Force

# Never ship runtime data inside release zip
$DataLeak = Join-Path $OutDir 'data'
if (Test-Path -LiteralPath $DataLeak) {
    Remove-Item -LiteralPath $DataLeak -Recurse -Force
}

$ZipPath = Join-Path $Root 'dist\NoodleBox-v0.1.0-win64-portable.zip'
if (Test-Path -LiteralPath $ZipPath) { Remove-Item -LiteralPath $ZipPath -Force }

Write-Host '[3/3] Creating portable ZIP...' -ForegroundColor Cyan
Compress-Archive -Path "$OutDir\*" -DestinationPath $ZipPath -CompressionLevel Optimal
$SizeMB = [Math]::Round((Get-Item -LiteralPath $ZipPath).Length / 1MB, 2)
Write-Host "Done! Portable ZIP: $ZipPath ($SizeMB MB)" -ForegroundColor Green
