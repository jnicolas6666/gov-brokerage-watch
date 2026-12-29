# Registers a daily Windows Task Scheduler job for CanGovWatch
# Run in PowerShell:
#   powershell -ExecutionPolicy Bypass -File .\scripts\setup_daily_schedule.ps1 -RunTime "07:00"

param(
    [string]$TaskName = "CanGovWatch-Daily-GovWatch",
    [string]$RunTime = "07:00"
)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BatchPath = Join-Path $ProjectRoot "scripts\run_daily.bat"

$Action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$BatchPath`"" -WorkingDirectory $ProjectRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At $RunTime
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "Scheduled task '$TaskName' registered to run daily at $RunTime."
Write-Host "Wrapper: $BatchPath"
Write-Host "To test immediately: Start-ScheduledTask -TaskName '$TaskName'"
Write-Host "To remove later:     Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
