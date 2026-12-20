[CmdletBinding()]
param(
    [ValidateSet("0.6B", "1.7B")]
    [string]$FinalModel = "0.6B",
    [switch]$SkipStreaming
)

$ErrorActionPreference = "Stop"
$modelsDir = Join-Path $env:APPDATA "com.pais.handy\models"
New-Item -ItemType Directory -Path $modelsDir -Force | Out-Null

function Get-HfModel {
    param(
        [string]$Name,
        [string]$Repo,
        [string]$Revision,
        [string]$File,
        [long]$ExpectedBytes = 0
    )

    $destination = Join-Path $modelsDir $File
    if (Test-Path $destination) {
        $actual = (Get-Item $destination).Length
        if (($ExpectedBytes -gt 0 -and $actual -eq $ExpectedBytes) -or ($ExpectedBytes -eq 0 -and $actual -gt 10MB)) {
            Write-Host "[OK] $Name already present ($([math]::Round($actual / 1MB, 1)) MB)"
            return
        }
    }

    $partial = "$destination.part"
    $url = "https://huggingface.co/$Repo/resolve/$Revision/$File`?download=true"
    $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
    Write-Host "[DOWNLOAD] $Name"
    Write-Host "  $url"

    if ($curl) {
        & $curl.Source -L --fail --retry 5 --retry-delay 2 --continue-at - --output $partial $url
        if ($LASTEXITCODE -ne 0) {
            throw "curl failed for $Name with exit code $LASTEXITCODE"
        }
    } else {
        Invoke-WebRequest -Uri $url -OutFile $partial -UseBasicParsing
    }

    Move-Item -LiteralPath $partial -Destination $destination -Force
    Write-Host "[OK] $Name saved to $destination"
}

if (-not $SkipStreaming) {
    Get-HfModel `
        -Name "Nemotron Streaming 3.5 (Handy live preview)" `
        -Repo "handy-computer/nemotron-3.5-asr-streaming-0.6b-gguf" `
        -Revision "6d44e540bc31b0de1dbe174a3cea87f53a7f22fb" `
        -File "nemotron-3.5-asr-streaming-0.6b-Q8_0.gguf" `
        -ExpectedBytes 751094240
}

if ($FinalModel -eq "0.6B") {
    Get-HfModel `
        -Name "Qwen3-ASR 0.6B (Q8_0)" `
        -Repo "handy-computer/Qwen3-ASR-0.6B-gguf" `
        -Revision "e4e16599b900eb0cb36e524514756bb92eb092b7" `
        -File "Qwen3-ASR-0.6B-Q8_0.gguf" `
        -ExpectedBytes 850423456
} else {
    Get-HfModel `
        -Name "Qwen3-ASR 1.7B (Q8_0)" `
        -Repo "handy-computer/Qwen3-ASR-1.7B-gguf" `
        -Revision "92282af1610a2db19d66f2bef1e260f5deca782d" `
        -File "Qwen3-ASR-1.7B-Q8_0.gguf"
}

Write-Host "Model directory: $modelsDir"
