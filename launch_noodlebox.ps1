$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$PyList = @(
    (Join-Path $Root 'python_embeded\pythonw.exe'),
    (Join-Path $Root '.venv\Scripts\pythonw.exe'),
    (Join-Path $Root 'venv\Scripts\pythonw.exe'),
    (Get-Command pythonw.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source),
    (Get-Command python.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
)
$Candidates = @($PyList | Where-Object { $_ -and (Test-Path -LiteralPath $_) })

if ($Candidates.Count -eq 0) {
    Write-Host 'No Python runtime found. Please install Python 3.10+ and run: pip install -r requirements.txt' -ForegroundColor Red
    exit 1
}

$Py = [string]$Candidates[0]
$AppPy = Join-Path $Root 'app_window.py'
Start-Process -FilePath $Py -ArgumentList "`"$AppPy`"" -WorkingDirectory $Root
