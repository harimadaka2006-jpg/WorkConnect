param(
    [Parameter(Mandatory=$true)][ValidateSet('init','verify','ai','indic','backend','worker','reconcile','smoke')][string]$Mode,
    [switch]$DevDatabase,
    [string]$EnglishAudio
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$aiPython = Join-Path $root '.venv\Scripts\python.exe'
$backendPython = Join-Path $root 'backend\.venv\Scripts\python.exe'
# Outside the repository; not committed to Git or printed in the console.
$tokenDirectory = Join-Path $env:LOCALAPPDATA 'KrishnaEmploymentMarketplace'
$tokenFile = Join-Path $tokenDirectory 'ai-token.txt'
if ($Mode -eq 'init') {
    New-Item -ItemType Directory -Force -Path $tokenDirectory | Out-Null
    if (!(Test-Path -LiteralPath $tokenFile)) {
        $bytes = New-Object byte[] 32
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
        $secret = [BitConverter]::ToString($bytes).Replace('-','').ToLowerInvariant()
        [System.IO.File]::WriteAllText($tokenFile, $secret)
    }
    Write-Host 'Internal AI token initialized outside the repository.'
    exit 0
}
if (!(Test-Path -LiteralPath $aiPython) -or !(Test-Path -LiteralPath $backendPython)) {
    throw 'Expected root .venv and backend/.venv are not present.'
}
if ($Mode -ne 'verify' -and $Mode -ne 'indic') {
    if (!(Test-Path -LiteralPath $tokenFile)) { throw 'Run phase28.ps1 init first.' }
    $env:MARKETPLACE_AI_TOKEN = [System.IO.File]::ReadAllText($tokenFile).Trim()
    if ($env:MARKETPLACE_AI_TOKEN.Length -lt 32) { throw 'Invalid local AI token.' }
}
function Check-Exit([string]$message) {
    if ($LASTEXITCODE -ne 0) { throw $message }
}
Push-Location $root
try {
    switch ($Mode) {
        'verify' {
            if (!$DevDatabase) { throw 'Use -DevDatabase to confirm development database testing.' }
            & $aiPython -m pytest job_ai_engine/tests/test_engine.py job_ai_engine/tests/test_marketplace_inference.py -q
            Check-Exit 'AI algorithm/contract tests failed'
            Set-Location (Join-Path $root 'backend')
            foreach ($file in @('tests/test_ai_client.py','tests/test_ai_integration.py','tests/test_indexing_worker.py')) {
                if (!(Test-Path -LiteralPath $file) -or (Get-Item -LiteralPath $file).Length -eq 0) { throw "Missing test file: $file" }
            }
            $previousRate = $env:HARDEN_RATE_ENABLED
            try {
                $env:HARDEN_RATE_ENABLED = 'false'
                & $backendPython -m pytest tests -q
                Check-Exit 'Backend regression failed'
            } finally {
                if ($null -eq $previousRate) { Remove-Item Env:HARDEN_RATE_ENABLED -ErrorAction SilentlyContinue }
                else { $env:HARDEN_RATE_ENABLED = $previousRate }
            }
            Check-Exit 'Backend regression failed'
            & $backendPython -m alembic check
            Check-Exit 'Database schema verification failed'
            & $backendPython -m pip check
            Check-Exit 'Backend dependency verification failed'
            & $aiPython -m pip check
            Check-Exit 'AI dependency verification failed'
            Write-Host 'Phase 2.8 deterministic verification completed. Real-model smoke checks still required.'
        }
        'ai' {
            & $aiPython -m uvicorn job_ai_engine.api.inference_api:app --host 127.0.0.1 --port 8002 --workers 1 --no-proxy-headers --no-access-log
            Check-Exit 'AI service stopped with an error'
        }
        'indic' {
            & $aiPython -m job_ai_engine.voice.indic_service
            Check-Exit 'Indic service stopped with an error'
        }
        'backend' {
            Set-Location (Join-Path $root 'backend')
            # Safe because the backend listens on 127.0.0.1 only (see demo.ps1).
            $env:TRUST_CF_CONNECTING_IP = 'true'
            & $backendPython -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers --no-access-log
            Check-Exit 'Backend stopped with an error'
        }
        'worker' {
            Set-Location (Join-Path $root 'backend')
            & $backendPython -m app.workers.indexing_worker
            Check-Exit 'Indexing worker stopped with an error'
        }
        'reconcile' {
            if (!$DevDatabase) { throw 'Use -DevDatabase to confirm maintenance of the development catalog.' }
            Set-Location (Join-Path $root 'backend')
            & $backendPython -m app.workers.indexing_worker --reconcile --drain
            Check-Exit 'Index reconciliation failed'
        }
        'smoke' {
            if (!$DevDatabase) { throw 'Use -DevDatabase to confirm disposable test records in the development database.' }
            $smokeArgs = @('--dev-db-confirm')
            foreach ($lang in @('telugu','hindi')) {
                $path = Join-Path $root "job_ai_engine\samples\$lang.m4a"
                if (Test-Path -LiteralPath $path) { $smokeArgs += @("--$lang",$path) }
            }
            if ($EnglishAudio) { $smokeArgs += @('--english',(Resolve-Path -LiteralPath $EnglishAudio).Path) }
            Set-Location (Join-Path $root 'backend')
            & $backendPython -m app.scripts.phase28_live_smoke @smokeArgs
            Check-Exit 'Live AI smoke checks failed'
        }
    }
} finally {
    Pop-Location
}
