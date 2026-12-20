[CmdletBinding()]
param([switch]$Quiet)

$ErrorActionPreference = "Stop"
$appDir = Join-Path $env:LOCALAPPDATA "Programs\VoiceInputHotkey"
$pidFile = Join-Path $appDir "qwen_worker.pid"

if (-not (Test-Path $pidFile)) {
    if (-not $Quiet) { Write-Host "Worker PID file not found." }
    exit 0
}

$workerPid = [int](Get-Content $pidFile -Raw).Trim()
$process = Get-CimInstance Win32_Process -Filter "ProcessId=$workerPid" -ErrorAction SilentlyContinue
if ($process -and $process.CommandLine -like "*qwen_worker.py*") {
    Stop-Process -Id $workerPid -Force
    if (-not $Quiet) { Write-Host "Stopped worker PID $workerPid." }
} elseif (-not $Quiet) {
    Write-Host "PID $workerPid is not the voice worker; nothing stopped."
}
Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
