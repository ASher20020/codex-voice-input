[CmdletBinding()]
param(
    [string]$Python = "",
    [string]$Hotkey = "mousemiddle",
    [ValidateSet("toggle", "hold")]
    [string]$Activation = "toggle",
    [ValidateSet("auto", "cpu")]
    [string]$Backend = "auto",
    [ValidateRange(60, 86400)]
    [int]$IdleTimeoutSeconds = 900,
    [switch]$DisableLlm,
    [switch]$SkipDependencies,
    [switch]$SkipHandyConfig,
    [switch]$NoAutostart,
    [switch]$NoStart
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$appDir = Join-Path $env:LOCALAPPDATA "Programs\VoiceInputHotkey"
$handyDir = Join-Path $env:LOCALAPPDATA "Handy"
$handyExe = Join-Path $handyDir "handy.exe"
$settingsPath = Join-Path $env:APPDATA "com.pais.handy\settings_store.json"
$modelsDir = Join-Path $env:APPDATA "com.pais.handy\models"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Set-JsonProperty {
    param($Object, [string]$Name, $Value)
    if ($Object.PSObject.Properties[$Name]) {
        $Object.$Name = $Value
    } else {
        Add-Member -InputObject $Object -NotePropertyName $Name -NotePropertyValue $Value
    }
}

if (-not (Test-Path $handyExe)) {
    throw "Handy was not found at $handyExe. Install Handy first: https://github.com/cjpais/Handy"
}

if ($Python) {
    $pythonExe = (Resolve-Path $Python).Path
} else {
    $command = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $command) {
        throw "Python 3.10+ was not found. Install Python or pass -Python <path>."
    }
    $pythonExe = (& $command.Source -c "import sys; print(sys.executable)").Trim()
}
if (-not (Test-Path $pythonExe)) {
    throw "Python executable not found: $pythonExe"
}
$pythonw = Join-Path (Split-Path -Parent $pythonExe) "pythonw.exe"
if (-not (Test-Path $pythonw)) {
    throw "pythonw.exe was not found next to $pythonExe"
}
$version = (& $pythonExe -c "import sys; print('%d.%d' % sys.version_info[:2])").Trim()
if (-not $version.StartsWith("3.")) {
    throw "Python 3 is required, found $version."
}
Write-Host "[1/7] Python ${version}: $pythonExe"

New-Item -ItemType Directory -Path $appDir -Force | Out-Null
$runtimeFiles = @(
    "qwen_worker.py",
    "handy_postprocess.py",
    "win_typing.py",
    "run_voice_input_benchmark.py",
    "voice_input_test_cases.json",
    "spoken_voice_test_cases.md",
    "HandyPostprocessLauncher.cs"
)
foreach ($file in $runtimeFiles) {
    Copy-Item -LiteralPath (Join-Path $repoRoot $file) -Destination (Join-Path $appDir $file) -Force
}
[IO.File]::WriteAllText((Join-Path $appDir "pythonw_path.txt"), $pythonw, $utf8NoBom)
Write-Host "[2/7] Runtime files copied to $appDir"

if (-not $SkipDependencies) {
    Write-Host "[3/7] Installing Python dependencies"
    & $pythonExe -m pip install --disable-pip-version-check -r (Join-Path $repoRoot "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        throw "pip install failed with exit code $LASTEXITCODE"
    }
} else {
    Write-Host "[3/7] Dependency installation skipped"
}

$warmupScript = Join-Path $PSScriptRoot "generate_warmup.py"
$warmupOutput = Join-Path $appDir "qwen_warmup.wav"
& $pythonExe $warmupScript $warmupOutput
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Could not generate qwen_warmup.wav. The worker will fall back to the latest Handy recording."
}

$cscCandidates = @(
    (Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"),
    (Join-Path $env:WINDIR "Microsoft.NET\Framework\v4.0.30319\csc.exe")
)
$csc = $cscCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $csc) {
    throw "C# compiler (csc.exe) was not found. .NET Framework 4.x is required."
}
$launcher = Join-Path $appDir "HandyPostprocessLauncher.exe"
& $csc /nologo /optimize+ /target:winexe "/out:$launcher" (Join-Path $repoRoot "HandyPostprocessLauncher.cs")
if ($LASTEXITCODE -ne 0) {
    throw "Failed to compile HandyPostprocessLauncher.exe"
}
Write-Host "[4/7] Launcher compiled: $launcher"

$configPath = Join-Path $appDir "config.json"
if (Test-Path $configPath) {
    $config = Get-Content $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
} else {
    $config = New-Object PSObject
}
Set-JsonProperty $config "backend" $Backend
Set-JsonProperty $config "idle_unload_seconds" $IdleTimeoutSeconds
if ($DisableLlm) {
    Set-JsonProperty $config "disable_llm" $true
} elseif (-not $config.PSObject.Properties["disable_llm"]) {
    Set-JsonProperty $config "disable_llm" $false
}
[IO.File]::WriteAllText($configPath, ($config | ConvertTo-Json -Depth 20), $utf8NoBom)

if (-not $SkipHandyConfig -and (Test-Path $settingsPath)) {
    $settings = Get-Content $settingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
    Set-JsonProperty $settings.settings "paste_method" "external_script"
    Set-JsonProperty $settings.settings "external_script_path" $launcher
    Set-JsonProperty $settings.settings "shortcut_activation" $Activation
    $transcribeBinding = $settings.settings.bindings.transcribe
    Set-JsonProperty $transcribeBinding "current_binding" $Hotkey
    [IO.File]::WriteAllText($settingsPath, ($settings | ConvertTo-Json -Depth 100), $utf8NoBom)
    Write-Host "[5/7] Handy configured: $Hotkey, $Activation, external_script"
} else {
    Write-Host "[5/7] Handy settings unchanged"
}

if (-not $NoAutostart) {
    $startupDir = [Environment]::GetFolderPath("Startup")
    $shortcutPath = Join-Path $startupDir "Codex Qwen Final ASR.lnk"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = '"' + (Join-Path $appDir "qwen_worker.py") + '"'
    $shortcut.WorkingDirectory = $appDir
    $shortcut.WindowStyle = 7
    $shortcut.Description = "Codex Voice Input - Qwen3 final ASR"
    $shortcut.Save()
    Write-Host "[6/7] Startup shortcut saved: $shortcutPath"
} else {
    Write-Host "[6/7] Startup shortcut skipped"
}

if (-not $NoStart) {
    & (Join-Path $PSScriptRoot "start-worker.ps1")
}

$modelPath = Join-Path $modelsDir "Qwen3-ASR-0.6B-Q8_0.gguf"
if (-not (Test-Path $modelPath)) {
    Write-Warning "Qwen3-ASR 0.6B is missing. Run scripts\fetch-models.ps1 or download it in Handy."
}
if (-not $NoAutostart) {
    Write-Host "[7/7] Installed. Restart Handy once so it reloads the updated settings."
} else {
    Write-Host "[7/7] Installed without autostart."
}
