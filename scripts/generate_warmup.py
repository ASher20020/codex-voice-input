from __future__ import annotations

import argparse
import subprocess
import tempfile
import wave
from array import array
from pathlib import Path


CREATE_NO_WINDOW = 0x08000000
TARGET_RATE = 16_000
SAMPLE_TEXT_ZH = (
    "请把实时预览和后处理的结果写入当前输入框，并检查 DeepSeek API 的返回结果。"
)
SAMPLE_TEXT_EN = (
    "Please check the API result and write it into the current input box."
)


def synthesize(source: Path) -> None:
    escaped_source = str(source).replace("'", "''")
    script = f"""
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = @($speaker.GetInstalledVoices())
if ($voices.Count -eq 0) {{ throw 'No Windows speech voices are installed.' }}
$zh = $voices | Where-Object {{ $_.VoiceInfo.Culture.Name -like 'zh-*' }} | Select-Object -First 1
if ($zh) {{
    $speaker.SelectVoice($zh.VoiceInfo.Name)
    $text = '{SAMPLE_TEXT_ZH}'
}} else {{
    $speaker.SelectVoice($voices[0].VoiceInfo.Name)
    $text = '{SAMPLE_TEXT_EN}'
}}
$speaker.SetOutputToWaveFile('{escaped_source}')
$speaker.Speak($text)
$speaker.Dispose()
"""
    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ],
        check=True,
        creationflags=CREATE_NO_WINDOW,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a local QTTS warmup WAV.")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="voice-input-warmup-") as temp_dir:
        source = Path(temp_dir) / "source.wav"
        synthesize(source)
        with wave.open(str(source), "rb") as handle:
            channels = handle.getnchannels()
            sample_width = handle.getsampwidth()
            rate = handle.getframerate()
            if sample_width != 2:
                raise RuntimeError(f"Expected 16-bit speech output, got {sample_width * 8}-bit")
            raw = handle.readframes(handle.getnframes())

        samples = array("h")
        samples.frombytes(raw)
        if channels > 1:
            mono = array(
                "h",
                (
                    int(sum(samples[index : index + channels]) / channels)
                    for index in range(0, len(samples), channels)
                ),
            )
        else:
            mono = samples

        if rate != TARGET_RATE and mono:
            step = rate / float(TARGET_RATE)
            output_length = max(1, int(round(len(mono) * TARGET_RATE / rate)))
            resampled = array("h", [0]) * output_length
            last_index = len(mono) - 1
            for output_index in range(output_length):
                position = output_index * step
                left = min(int(position), last_index)
                right = min(left + 1, last_index)
                fraction = position - left
                value = mono[left] * (1.0 - fraction) + mono[right] * fraction
                resampled[output_index] = max(-32768, min(32767, int(round(value))))
            mono = resampled

        with wave.open(str(args.output), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(TARGET_RATE)
            handle.writeframes(mono.tobytes())

    seconds = len(mono) / float(TARGET_RATE)
    print(f"Generated {args.output} ({seconds:.2f}s, 16 kHz mono PCM)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
