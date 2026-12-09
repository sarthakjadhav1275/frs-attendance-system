# FRS verification: the checks that must pass before you call a change done.
# Usage:  .\verify.ps1
# Exits non-zero if any check fails, so it can gate a commit or a CI job.

$ErrorActionPreference = 'Continue'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    Write-Host "[ERROR] Python venv not found at $python" -ForegroundColor Red
    Write-Host "Run: python -m venv .venv  then  pip install -r requirements.txt"
    exit 1
}

$results = @()

function Invoke-Check {
    param([string]$Name, [scriptblock]$Action)
    Write-Host ""
    Write-Host "=== $Name ===" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -eq 0) {
        $script:results += [pscustomobject]@{ Check = $Name; Result = 'PASS' }
    }
    else {
        $script:results += [pscustomobject]@{ Check = $Name; Result = "FAIL ($LASTEXITCODE)" }
    }
}

Invoke-Check 'Python tests' { & $python -m pytest -q -rs }
Invoke-Check 'TypeScript' { & npx tsc --noEmit }
Invoke-Check 'Web build' { & npm run build --silent }
Invoke-Check 'No external calls' { & $python scripts/check_no_external.py }

Write-Host ""
Write-Host "=== Summary ===" -ForegroundColor Cyan
$results | Format-Table -AutoSize

$failed = @($results | Where-Object { $_.Result -ne 'PASS' })
if ($failed.Count -gt 0) {
    Write-Host "$($failed.Count) check(s) failed." -ForegroundColor Red
    exit 1
}

Write-Host "All checks passed." -ForegroundColor Green
exit 0
