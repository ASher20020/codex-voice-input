[CmdletBinding()]
param([switch]$Quiet)

$ErrorActionPreference = "Stop"
$appDir = Join-Path $env:LOCALAPPDATA "Programs\VoiceInputHotkey"
$worker = Join-Path $appDir "qwen_worker.py"
$marker = Join-Path $appDir "pythonw_path.txt"

try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:11436/health" -TimeoutSec 2
    if (-not $Quiet) {
        Write-Host "Worker is already running (status=$($health.status))."
    }
    exit 0
} catch {
}

if (-not (Test-Path $worker)) {
    throw "Worker is not installed. Run scripts\install.ps1 first."
}

$pythonw = $null
if (Test-Path $marker) {
    $candidate = (Get-Content $marker -Raw).Trim()
    if (Test-Path $candidate) { $pythonw = $candidate }
}
if (-not $pythonw) {
    foreach ($version in @("Python313", "Python312", "Python311", "Python310")) {
        $candidate = Join-Path $env:LOCALAPPDATA "Programs\Python\$version\pythonw.exe"
        if (Test-Path $candidate) { $pythonw = $candidate; break }
    }
}
if (-not $pythonw) {
    throw "pythonw.exe was not found. Set VOICE_INPUT_PYTHONW or reinstall."
}

& (Join-Path $PSScriptRoot "stop-worker.ps1") -Quiet
Start-Process -FilePath $pythonw -ArgumentList ('"' + $worker + '"') -WorkingDirectory $appDir -WindowStyle Hidden

$deadline = (Get-Date).AddSeconds(35)
$health = $null
do {
    Start-Sleep -Milliseconds 400
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:11436/health" -TimeoutSec 2
    } catch {
        $health = $null
    }
} until (($health -and $health.recording_watcher_ready -and $health.status -eq "ready") -or (Get-Date) -gt $deadline)

if (-not $health) {
    throw "Worker did not become ready. Check $appDir\qwen_worker.log."
}
if (-not $Quiet) {
    Write-Host "Worker ready: backend=$($health.backend), warmup=$($health.last_warmup_seconds)s."
}
