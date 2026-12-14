param(
    [Parameter(Mandatory=$true)][ValidateSet('verify','live','preview','benchmark')][string]$Mode,
    [switch]$DevDatabase,
    [string]$EnglishAudio
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Backend virtual environment missing.' }
if (!$DevDatabase) { throw 'Use -DevDatabase to confirm local development testing.' }
function Check-Exit([string]$message) { if ($LASTEXITCODE -ne 0) { throw $message } }
Push-Location $root
try {
    switch ($Mode) {
        'verify' {
            & (Join-Path $root 'phase28.ps1') verify -DevDatabase
            Check-Exit 'Regression failed'
            Write-Host 'Phase 2.9 regression completed. Live checks still required.'
        }
        'live' {
            if (!$EnglishAudio) { $EnglishAudio = Join-Path $root 'job_ai_engine\samples\english.m4a' }
            $EnglishAudio = (Resolve-Path -LiteralPath $EnglishAudio).Path
            & (Join-Path $root 'phase28.ps1') smoke -DevDatabase -EnglishAudio $EnglishAudio
            Check-Exit 'Live AI smoke failed'
            Set-Location (Join-Path $root 'backend')
            & $python -m app.scripts.phase29_live_security
            Check-Exit 'Live security checks failed'
            & $python -m app.scripts.phase29_benchmark
            Check-Exit 'Local benchmark failed'
            & $python -m app.scripts.phase29_maintenance
            Check-Exit 'Retention preview failed'
        }
        'preview' {
            Set-Location (Join-Path $root 'backend')
            & $python -m app.scripts.phase29_maintenance
            Check-Exit 'Retention preview failed'
        }
        'benchmark' {
            Set-Location (Join-Path $root 'backend')
            & $python -m app.scripts.phase29_benchmark
            Check-Exit 'Benchmark failed'
        }
    }
} finally { Pop-Location }
