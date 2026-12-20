[CmdletBinding()]
param()

$ErrorActionPreference = "Continue"
$appDir = Join-Path $env:LOCALAPPDATA "Programs\VoiceInputHotkey"
$handyDir = Join-Path $env:LOCALAPPDATA "Handy"
$modelsDir = Join-Path $env:APPDATA "com.pais.handy\models"
$settingsPath = Join-Path $env:APPDATA "com.pais.handy\settings_store.json"
$criticalFailures = 0

function Add-Check {
    param(
        [string]$Name,
        [bool]$Ok,
        [string]$Detail,
        [bool]$Critical = $false
    )
    if ($Ok) {
        $label = "PASS"
    } elseif ($Critical) {
        $label = "FAIL"
        $script:criticalFailures += 1
    } else {
        $label = "WARN"
    }
    Write-Host ("[{0}] {1}: {2}" -f $label, $Name, $Detail)
}

$isWindowsPlatform = [Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT
Add-Check "Windows" $isWindowsPlatform "win32 required for Handy and SendInput" $true
$handyExe = Join-Path $handyDir "handy.exe"
Add-Check "Handy executable" (Test-Path $handyExe) $handyExe $true
Add-Check "Handy runtime DLL" (Test-Path (Join-Path $handyDir "transcribe.dll")) (Join-Path $handyDir "transcribe.dll") $true

$pythonw = $null
$marker = Join-Path $appDir "pythonw_path.txt"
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
Add-Check "pythonw.exe" ([bool]$pythonw) ($(if ($pythonw) { $pythonw } else { "not found" })) $true

if ($pythonw) {
    $python = Join-Path (Split-Path -Parent $pythonw) "python.exe"
    if (Test-Path $python) {
        $modules = (& $python -c "import importlib.util; mods=['numpy','scipy','transcribe_cpp']; print(','.join(m for m in mods if importlib.util.find_spec(m)))").Trim()
        Add-Check "Python modules" ($modules -match "numpy" -and $modules -match "transcribe_cpp") $modules $true
        $scipyOk = $modules -match "scipy"
        Add-Check "Benchmark dependency (scipy)" $scipyOk $(if ($scipyOk) { "present" } else { "optional; required only for benchmark" })
    }
}

$runtime = @("qwen_worker.py", "handy_postprocess.py", "win_typing.py", "HandyPostprocessLauncher.exe")
$missingRuntime = @($runtime | Where-Object { -not (Test-Path (Join-Path $appDir $_)) })
Add-Check "Installed runtime" ($missingRuntime.Count -eq 0) ($(if ($missingRuntime.Count -eq 0) { $appDir } else { "missing: " + ($missingRuntime -join ", ") })) $true

$qwenModel = Join-Path $modelsDir "Qwen3-ASR-0.6B-Q8_0.gguf"
Add-Check "Final ASR model" (Test-Path $qwenModel) $qwenModel $true
$streamingModel = Join-Path $modelsDir "nemotron-3.5-asr-streaming-0.6b-Q8_0.gguf"
Add-Check "Streaming preview model" (Test-Path $streamingModel) $streamingModel $false

$warmup = Join-Path $appDir "qwen_warmup.wav"
Add-Check "Warmup audio" (Test-Path $warmup) $warmup $false

if (Test-Path $settingsPath) {
    try {
        $settings = (Get-Content $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json).settings
        $pasteOk = $settings.paste_method -eq "external_script" -and $settings.external_script_path -eq (Join-Path $appDir "HandyPostprocessLauncher.exe")
        Add-Check "Handy paste hook" $pasteOk ("method={0}; path={1}" -f $settings.paste_method, $settings.external_script_path) $false
        Add-Check "Handy hotkey" $true ("binding={0}; activation={1}; selected_model={2}" -f $settings.bindings.transcribe.current_binding, $settings.shortcut_activation, $settings.selected_model) $false
    } catch {
        Add-Check "Handy settings" $false $_.Exception.Message $false
    }
} else {
    Add-Check "Handy settings" $false $settingsPath $false
}

try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:11436/health" -TimeoutSec 3
    Add-Check "Qwen worker" ($health.recording_watcher_ready -eq $true) ("status={0}; loaded={1}; backend={2}; triggers={3}; preloads={4}; idle_unload={5}s" -f $health.status, $health.model_loaded, $health.backend, $health.trigger_count, $health.preload_count, $health.idle_unload_seconds) $true
} catch {
    Add-Check "Qwen worker" $false "http://127.0.0.1:11436/health unavailable" $true
}

$gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
Add-Check "GPU inventory" ($gpus.Count -gt 0) (($gpus -join "; ")) $false
$nvidiaSmi = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
if ($nvidiaSmi) {
    $smi = & $nvidiaSmi.Source --query-gpu=name,memory.total,memory.used,memory.free --format=csv,noheader,nounits 2>$null
    if ($LASTEXITCODE -eq 0 -and $smi) {
        Add-Check "NVIDIA memory" $true (($smi -join " | ") + " (name,total,used,free MB)")
    }
}

$configPath = Join-Path $appDir "config.json"
if (Test-Path $configPath) {
    try {
        $config = Get-Content $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $hasKey = [bool]($config.api_key -or $env:VOICE_INPUT_API_KEY -or $env:DEEPSEEK_API_KEY)
        $authPath = Join-Path $HOME ".codex\auth.json"
        if (-not $hasKey -and (Test-Path $authPath)) {
            try {
                $auth = Get-Content $authPath -Raw -Encoding UTF8 | ConvertFrom-Json
                $hasKey = [bool]$auth.OPENAI_API_KEY
            } catch {
            }
        }
        Add-Check "Optional LLM key" $hasKey $(if ($hasKey) { "configured" } else { "not configured; deterministic corrections still work" })
    } catch {
        Add-Check "Runtime config" $false $_.Exception.Message $false
    }
}

if ($criticalFailures -gt 0) {
    Write-Host "Diagnosis found $criticalFailures critical issue(s)."
    exit 1
}
Write-Host "Diagnosis passed all critical checks."
exit 0
