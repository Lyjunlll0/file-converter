# ============================================================
# Uninstall Windows Scheduled Task for File Converter
# 用法: 以管理员身份运行 PowerShell，执行此脚本
# ============================================================
param(
    [string]$Engine = "docling"
)

$TaskName = "FileConverter_$Engine"

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "[OK] Scheduled task '$TaskName' has been removed."
} else {
    Write-Host "[WARN] Scheduled task '$TaskName' not found."
}
