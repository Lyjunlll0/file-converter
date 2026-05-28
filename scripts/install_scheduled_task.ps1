# ============================================================
# Install Windows Scheduled Task for File Converter
# 用法: 以管理员身份运行 PowerShell，执行此脚本
# ============================================================
param(
    [string]$Engine = "docling",
    [string]$WatchDir = ""
)

$TaskName = "FileConverter_$Engine"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectDir = Split-Path -Parent $ScriptDir
$PythonExe = (Get-Command python).Source
$MainScript = Join-Path $ProjectDir "main.py"

# 如果未指定 WatchDir，尝试从 config.yaml 读取
if (-not $WatchDir) {
    $ConfigFile = Join-Path $ProjectDir "config.yaml"
    if (Test-Path $ConfigFile) {
        $Content = Get-Content $ConfigFile -Raw
        if ($Content -match 'watch_dir:\s*["'']?([^"''\s]+)["'']?') {
            $WatchDir = $Matches[1]
        }
    }
}

$Argument = "`"$MainScript`" --cli"

Write-Host "[INFO] Task Name: $TaskName"
Write-Host "[INFO] Project Dir: $ProjectDir"
Write-Host "[INFO] Python: $PythonExe"

# Build schtasks command
$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument $Argument -WorkingDirectory $ProjectDir

# Trigger 1: At system startup
$TriggerStartup = New-ScheduledTaskTrigger -AtStartup

# Trigger 2: Daily at 2:00 AM (health check / restart)
$TriggerDaily = New-ScheduledTaskTrigger -Daily -At "02:00AM"

# Settings
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

# Principal (current user)
$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest

# Register
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger @($TriggerStartup, $TriggerDaily) -Settings $Settings -Principal $Principal -Force

Write-Host "[OK] Scheduled task '$TaskName' registered successfully."
Write-Host "     Triggers: At startup + Daily 02:00 AM"
Write-Host "     Working directory: $ProjectDir"
