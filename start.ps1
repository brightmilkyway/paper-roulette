param([int]$Port = 0, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonCommand = Get-Command python -ErrorAction Stop

# The port is a setting like the others, so the reader does not have to
# edit this script to change it. The parameter still wins, so
# `start.ps1 -Port 3292` keeps working.
if ($Port -eq 0) {
  $Port = & $pythonCommand.Source -c "import sys; sys.path.insert(0, r'$PSScriptRoot'); from paper_roulette import settings; print(settings.value_of('app.port') or 3291)" 2>$null
  if (-not $Port) { $Port = 3291 }
  $Port = [int]$Port
}
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'runtime-data'))) { New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot 'runtime-data') | Out-Null }
$env:TEMP = Join-Path $PSScriptRoot 'runtime-data'
$env:TMP = $env:TEMP
$connection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($connection) {
    try {
        $existing = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/bootstrap" -TimeoutSec 3
        if ($existing.session -eq 'Paper Roulette') {
            Write-Host "Paper Roulette is already running at http://127.0.0.1:$Port"
            if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$Port" }
            exit 0
        }
    } catch { }
    throw "Port $Port is in use by another application. Run ./start.ps1 -Port 3292."
}
& $pythonCommand.Source -c "import fastapi,uvicorn,httpx,yaml" 
if ($LASTEXITCODE -ne 0) { throw 'Python dependencies are missing. See README.md.' }
Write-Host "Paper Roulette: http://127.0.0.1:$Port"
Write-Host 'Close this window or press Ctrl+C to stop.'
if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$Port" }
& $pythonCommand.Source -m uvicorn paper_roulette.app:app --host 127.0.0.1 --port $Port
