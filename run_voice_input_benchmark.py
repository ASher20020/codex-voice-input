from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly


APP_DIR = Path(__file__).resolve().parent
TEST_FILE = APP_DIR / "voice_input_test_cases.json"
HANDY_EXE = Path(os.environ["LOCALAPPDATA"]) / "Handy" / "handy.exe"
HANDY_MODEL = os.environ.get(
    "VOICE_INPUT_FINAL_MODEL",
    "handy-computer/Qwen3-ASR-0.6B-gguf/Qwen3-ASR-0.6B-Q8_0.gguf",
)
QWEN_WORKER_URL = os.environ.get(
    "VOICE_INPUT_WORKER_URL", "http://127.0.0.1:11436/transcribe"
)
CREATE_NO_WINDOW = 0x08000000

sys.path.insert(0, str(APP_DIR))
from handy_postprocess import (  # noqa: E402
    apply_known_corrections,
    correct_text,
    needs_text_correction,
    remove_fillers,
)


def normalize(text: str) -> str:
    text = text.lower()
    return re.sub(r"[\s，。！？；：、,.!?;:'\"（）()【】\[\]《》<>-]+", "", text)


def edit_distance(reference: str, hypothesis: str) -> int:
    previous = list(range(len(hypothesis) + 1))
    for row, ref_char in enumerate(reference, start=1):
        current = [row]
        for column, hyp_char in enumerate(hypothesis, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (ref_char != hyp_char),
                )
            )
        previous = current
    return previous[-1]


def synthesize(text: str, output: Path) -> None:
    escaped_text = text.replace("'", "''")
    escaped_output = str(output).replace("'", "''")
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.SelectVoice('Microsoft Huihui Desktop'); "
        f"$s.SetOutputToWaveFile('{escaped_output}'); "
        f"$s.Speak('{escaped_text}'); $s.Dispose()"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", script],
        check=True,
        creationflags=CREATE_NO_WINDOW,
    )
    sample_rate, samples = wavfile.read(output)
    if samples.dtype != np.int16:
        samples = np.clip(samples, -32768, 32767).astype(np.int16)
    if sample_rate != 16_000:
        from math import gcd

        divisor = gcd(sample_rate, 16_000)
        samples = resample_poly(samples, 16_000 // divisor, sample_rate // divisor)
        samples = np.clip(samples, -32768, 32767).astype(np.int16)
        wavfile.write(output, 16_000, samples)


def transcribe(wav: Path) -> tuple[str, str]:
    try:
        payload = json.dumps({"path": str(wav)}, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            QWEN_WORKER_URL,
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
        text = result.get("text", "").strip()
        if text:
            return text, "worker"
    except Exception:
        pass

    process = subprocess.run(
        [
            str(HANDY_EXE),
            "--transcribe-file",
            str(wav),
            "--model",
            HANDY_MODEL,
            "--json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        creationflags=CREATE_NO_WINDOW,
    )
    if process.returncode != 0:
        raise RuntimeError(process.stderr.strip() or f"exit {process.returncode}")
    return json.loads(process.stdout)["text"].strip(), "cli"


def main() -> int:
    cases = json.loads(TEST_FILE.read_text(encoding="utf-8"))
    results = []
    with tempfile.TemporaryDirectory(prefix="handy-benchmark-") as temp_dir:
        for case in cases:
            wav = Path(temp_dir) / f"{case['id']}.wav"
            synthesize(case.get("spoken_text", case["text"]), wav)
            started = time.monotonic()
            raw_text, asr_source = transcribe(wav)
            elapsed = time.monotonic() - started
            reference = normalize(case["text"])
            hypothesis = normalize(raw_text)
            distance = edit_distance(reference, hypothesis)
            cer = distance / max(1, len(reference))
            term_hits = [
                term for term in case["terms"] if term.lower() in raw_text.lower()
            ]
            corrected_text = apply_known_corrections(remove_fillers(raw_text))
            correction_started = time.monotonic()
            if needs_text_correction(corrected_text):
                try:
                    corrected_text = apply_known_corrections(correct_text(corrected_text))
                except Exception:
                    pass
            correction_seconds = time.monotonic() - correction_started
            final_distance = edit_distance(reference, normalize(corrected_text))
            final_cer = final_distance / max(1, len(reference))
            final_term_hits = [
                term
                for term in case["terms"]
                if term.lower() in corrected_text.lower()
            ]
            results.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "asr_source": asr_source,
                    "seconds": round(elapsed, 2),
                    "cer": round(cer, 3),
                    "term_hit_rate": round(len(term_hits) / max(1, len(case["terms"])), 3),
                    "needs_correction": needs_text_correction(raw_text),
                    "correction_seconds": round(correction_seconds, 2),
                    "final_cer": round(final_cer, 3),
                    "final_term_hit_rate": round(
                        len(final_term_hits) / max(1, len(case["terms"])), 3
                    ),
                    "reference": case["text"],
                    "recognized": raw_text,
                    "corrected": corrected_text,
                }
            )

    average_cer = sum(result["cer"] for result in results) / len(results)
    average_terms = sum(result["term_hit_rate"] for result in results) / len(results)
    average_final_cer = sum(result["final_cer"] for result in results) / len(results)
    average_final_terms = (
        sum(result["final_term_hit_rate"] for result in results) / len(results)
    )
    output = {
        "average_cer": round(average_cer, 3),
        "average_term_hit_rate": round(average_terms, 3),
        "average_final_cer": round(average_final_cer, 3),
        "average_final_term_hit_rate": round(average_final_terms, 3),
        "results": results,
    }
    output_path = APP_DIR / "voice_input_benchmark_results.json"
    output_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
