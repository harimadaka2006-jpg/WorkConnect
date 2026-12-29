# Automatic backups of the WorkConnect database and profile photos.
#   .\backup.ps1 on                      back up every day at 8 PM (and once now)
#   .\backup.ps1 off                     stop the daily backup
#   .\backup.ps1 now                     make a backup right away
#   .\backup.ps1 list                    show the backups
#   .\backup.ps1 test                    prove the newest backup can be brought back
#   .\backup.ps1 copy-to E:\WorkConnectBackups   keep a second copy on another drive
#   .\backup.ps1 restore FILE            replace the data with a backup (asks first)
param(
    [Parameter(Mandatory=$true)][ValidateSet('on','off','now','list','test','restore','copy-to')][string]$Mode,
    [string]$Name
)
$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$pythonw = Join-Path $backend '.venv\Scripts\pythonw.exe'
$task = 'WorkConnect daily backup'
if (!(Test-Path -LiteralPath $python)) { throw 'backend\.venv is missing. Run this from the project folder.' }

if ($Mode -eq 'off') {
    if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $task -Confirm:$false
    }
    Write-Host 'The daily backup is off. Backups already made were not deleted.'
    exit 0
}
if ($Mode -eq 'on') {
    # No window and no saved password: it runs as you, while you are signed in to Windows.
    $action = New-ScheduledTaskAction -Execute $pythonw -Argument '-m app.scripts.backup scheduled' -WorkingDirectory $backend
    $trigger = New-ScheduledTaskTrigger -Daily -At '20:00'
    # If the PC is off at 8 PM, it runs when the PC is next on.
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
    Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Write-Host 'Making the first backup the same way it will run every day...'
    Start-ScheduledTask -TaskName $task
    $result = 267011
    for ($i = 0; $i -lt 150; $i++) {
        Start-Sleep -Seconds 2
        $result = (Get-ScheduledTaskInfo -TaskName $task).LastTaskResult
        # 267009 is still running, 267011 is not started yet, 267045 is waiting to start.
        if ($result -notin @(267009, 267011, 267045)) { break }
    }
    if ($result -ne 0) {
        Write-Host "The daily backup is set up, but the first run did not work (code $result)."
        Write-Host "Details: $(Join-Path $HOME 'WorkConnectBackups\backup_log.txt')"
        exit 1
    }
    Write-Host 'The daily backup is ON, every day at 8 PM.'
    $Mode = 'list'
}
$options = @($Mode)
if ($Name) { $options += $Name }
Push-Location $backend
# Not piped, so that questions show up before they are answered.
try { & $python -m app.scripts.backup @options }
finally { Pop-Location }
exit $LASTEXITCODE
