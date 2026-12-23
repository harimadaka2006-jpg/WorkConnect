# Free online demo from this PC, through a Cloudflare quick tunnel.
#   .\demo.ps1 accounts-off   switch off the 10 made-up test accounts (do this first)
#   .\demo.ps1 accounts-on    switch them back on
#   .\demo.ps1 start          build the site, open the tunnel, show the link (Ctrl+C stops it)
param([Parameter(Mandatory=$true)][ValidateSet('accounts-off','accounts-on','start')][string]$Mode)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$frontend = Join-Path $root 'frontend'
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'backend\.venv is missing. Run this from the project folder.' }

function Invoke-Accounts([string[]]$Options) {
    Push-Location (Join-Path $root 'backend')
    try { & $python -m app.scripts.demo_test_accounts @Options | Out-Host; return $LASTEXITCODE }
    finally { Pop-Location }
}
function Test-Port([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try { $client.Connect('127.0.0.1', $Port); return $true } catch { return $false } finally { $client.Close() }
}
function Find-Cloudflared {
    $command = Get-Command cloudflared -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    foreach ($base in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($base) {
            $path = Join-Path $base 'cloudflared\cloudflared.exe'
            if (Test-Path -LiteralPath $path) { return $path }
        }
    }
    throw 'cloudflared is not installed. Install it from https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.msi then run this again.'
}

if ($Mode -ne 'start') {
    $flag = if ($Mode -eq 'accounts-off') { '--disable' } else { '--enable' }
    exit (Invoke-Accounts @($flag, '--confirm-database', 'employment_marketplace'))
}

$cloudflared = Find-Cloudflared
if (!(Test-Port 8000)) { throw 'The backend is not running. Start the backend tab first.' }
if (!(Test-Port 8002)) { throw 'The AI service is not running. Start the ai tab first.' }
if (!(Test-Port 8001)) { Write-Host 'Note: the indic tab is not running, so Telugu and Hindi voice search will not work.' }
if (Test-Port 4173) { throw 'Port 4173 is already in use. Close the other demo window first.' }
$check = Invoke-Accounts @('--check')
if ($check -eq 3) { throw 'The 10 test accounts can still sign in. Run this first: powershell -ExecutionPolicy Bypass -File .\demo.ps1 accounts-off' }
if ($check -ne 0) { throw 'Could not check the test accounts, so no link was opened.' }

$previousUrl = $env:VITE_API_BASE_URL
Push-Location $frontend
try {
    Write-Host 'Building the site (about a minute)...'
    $env:VITE_API_BASE_URL = '/api/v1'
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw 'The site did not build, so no link was opened.' }
} finally {
    $env:VITE_API_BASE_URL = $previousUrl
    Pop-Location
}

$logs = Join-Path ([System.IO.Path]::GetTempPath()) ('workconnect-demo-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $logs | Out-Null
$site = $null
$tunnel = $null
try {
    $node = (Get-Command node -CommandType Application | Select-Object -First 1).Source
    $site = Start-Process -FilePath $node -ArgumentList 'node_modules/vite/bin/vite.js', 'preview' -WorkingDirectory $frontend -PassThru -NoNewWindow `
        -RedirectStandardOutput (Join-Path $logs 'site.log') -RedirectStandardError (Join-Path $logs 'site-error.log')
    for ($i = 0; $i -lt 60 -and !(Test-Port 4173); $i++) {
        if ($site.HasExited) { throw "The site stopped. See $logs" }
        Start-Sleep -Milliseconds 500
    }
    if (!(Test-Port 4173)) { throw "The site did not start. See $logs" }

    $tunnelLog = Join-Path $logs 'tunnel.log'
    $tunnel = Start-Process -FilePath $cloudflared -ArgumentList 'tunnel', '--no-autoupdate', '--url', 'http://127.0.0.1:4173' -PassThru -NoNewWindow `
        -RedirectStandardOutput (Join-Path $logs 'tunnel-output.log') -RedirectStandardError $tunnelLog
    $link = $null
    for ($i = 0; $i -lt 120 -and !$link; $i++) {
        if ($tunnel.HasExited) { throw "The tunnel stopped. See $tunnelLog" }
        $found = Select-String -LiteralPath $tunnelLog -Pattern 'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com' -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($found) { $link = $found.Matches[0].Value } else { Start-Sleep -Milliseconds 500 }
    }
    if (!$link) { throw "No link after one minute. See $tunnelLog" }

    Write-Host ''
    Write-Host 'Your demo is online. Share this link:'
    Write-Host "  $link"
    Write-Host 'It can take a minute before the link opens. Keep this window open.'
    Write-Host 'Press Ctrl+C to take the demo offline.'
    while (!$site.HasExited -and !$tunnel.HasExited) { Start-Sleep -Seconds 1 }
    throw "The demo went offline. See $logs"
} finally {
    foreach ($process in @($tunnel, $site)) {
        if ($process -and !$process.HasExited) { Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue }
    }
    Write-Host 'Demo closed. The link no longer works.'
}
