from __future__ import annotations

import ctypes
import os
import re
import struct
import sys
import time
import winsound
from pathlib import Path
from typing import Any

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel


APP_DIR = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "VoiceInputHotkey"
SIGNAL_FILE = APP_DIR / "dictation-toggle.req"
PID_FILE = APP_DIR / "dictation.pid"
LOG_FILE = APP_DIR / "dictation.log"
SAMPLE_RATE = 16_000
MODEL_NAME = "medium"
INITIAL_PROMPT = (
    "以下是简体中文普通话口述。请保留原意，自动添加规范的中文标点，"
    "不要添加解释，也不要把口述内容改写成书面报告。"
)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_uint),
        ("time", ctypes.c_uint),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_uint),
        ("dwFlags", ctypes.c_uint),
        ("time", ctypes.c_uint),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_uint),
        ("wParamL", ctypes.c_ushort),
        ("wParamH", ctypes.c_ushort),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint),
        ("union", INPUT_UNION),
    ]


def log(message: str) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"{timestamp} {message}\n")


def acquire_single_instance() -> int | None:
    handle = kernel32.CreateMutexW(None, False, "Local\\CodexLocalDictation")
    if not handle:
        return None
    if kernel32.GetLastError() == 183:
        kernel32.CloseHandle(handle)
        return None
    return handle


def activate_window(hwnd: int) -> None:
    if not hwnd or not user32.IsWindow(hwnd):
        return

    foreground = user32.GetForegroundWindow()
    current_thread = kernel32.GetCurrentThreadId()
    foreground_thread = user32.GetWindowThreadProcessId(foreground, None)
    target_thread = user32.GetWindowThreadProcessId(hwnd, None)
    attached_foreground = False
    attached_target = False

    try:
        if foreground_thread and foreground_thread != current_thread:
            attached_foreground = bool(
                user32.AttachThreadInput(current_thread, foreground_thread, True)
            )
        if target_thread and target_thread != current_thread:
            attached_target = bool(
                user32.AttachThreadInput(current_thread, target_thread, True)
            )
        user32.ShowWindow(hwnd, 9)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attached_target:
            user32.AttachThreadInput(current_thread, target_thread, False)
        if attached_foreground:
            user32.AttachThreadInput(current_thread, foreground_thread, False)


def type_unicode_text(text: str) -> None:
    clean_text = text.replace("\r", " ").replace("\n", " ")
    if not clean_text:
        return

    encoded = clean_text.encode("utf-16-le")
    code_units = struct.unpack(f"<{len(encoded) // 2}H", encoded)
    key_unicode = 0x0004
    input_keyboard = 1

    for offset in range(0, len(code_units), 256):
        chunk = code_units[offset : offset + 256]
        events = (INPUT * (len(chunk) * 2))()
        for index, code_unit in enumerate(chunk):
            for event_index, flags in ((index * 2, key_unicode), (index * 2 + 1, key_unicode | 0x0002)):
                events[event_index].type = input_keyboard
                events[event_index].union.ki = KEYBDINPUT(
                    0, code_unit, flags, 0, 0
                )
        sent = user32.SendInput(len(events), events, ctypes.sizeof(INPUT))
        if sent != len(events):
            raise ctypes.WinError(ctypes.get_last_error())


def normalize_transcript(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", text)
    text = re.sub(r"(?<=[\u3400-\u9fff]),(?=[\u3400-\u9fff])", "，", text)
    text = re.sub(r"(?<=[\u3400-\u9fff])\?(?=[\u3400-\u9fff]|$)", "？", text)
    text = re.sub(r"(?<=[\u3400-\u9fff])!(?=[\u3400-\u9fff]|$)", "！", text)
    text = re.sub(r"(?<=[\u3400-\u9fff]);(?=[\u3400-\u9fff])", "；", text)
    text = re.sub(r"(?<=[\u3400-\u9fff]):(?=[\u3400-\u9fff])", "：", text)
    if text.endswith(".") and re.search(r"[\u3400-\u9fff]", text):
        text = text[:-1] + "。"
    text = re.sub(r"\s+([，。！？；：、）》】”])", r"\1", text)
    text = re.sub(r"([（《【“])\s+", r"\1", text)
    if text and not re.search(r"[。！？.!?…]$", text):
        text += "。"
    return text


class LocalDictation:
    def __init__(self, model: WhisperModel):
        self.model = model
        self.stream: sd.InputStream | None = None
        self.audio_chunks: list[np.ndarray] = []
        self.recording = False
        self.target_window = 0
        self.started_at = 0.0

    def start(self) -> None:
        self.target_window = int(user32.GetForegroundWindow())
        self.audio_chunks = []

        def callback(indata: np.ndarray, frames: int, time_info: Any, status: Any) -> None:
            if status:
                log(f"audio status: {status}")
            self.audio_chunks.append(indata.copy())

        try:
            self.stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="float32",
                latency="low",
                callback=callback,
            )
            self.stream.start()
        except Exception:
            self.stream = None
            log("failed to start microphone stream")
            raise

        self.recording = True
        self.started_at = time.monotonic()
        winsound.Beep(880, 70)
        log("recording started")

    def stop(self) -> None:
        if not self.recording:
            return

        duration = time.monotonic() - self.started_at
        self.recording = False
        winsound.Beep(660, 70)

        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            finally:
                self.stream = None

        if duration < 0.35 or not self.audio_chunks:
            log(f"recording discarded, duration={duration:.2f}s")
            return

        audio = np.concatenate(self.audio_chunks, axis=0).reshape(-1)
        self.audio_chunks = []
        rms = float(np.sqrt(np.mean(audio * audio))) if audio.size else 0.0
        if rms < 0.0008:
            log(f"recording discarded, rms={rms:.6f}")
            return

        log(f"transcribing duration={duration:.2f}s rms={rms:.4f}")
        try:
            segments, _ = self.model.transcribe(
                audio,
                language="zh",
                beam_size=5,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 300},
                condition_on_previous_text=False,
                initial_prompt=INITIAL_PROMPT,
                without_timestamps=True,
            )
            raw_text = "".join(segment.text for segment in segments)
            transcript = normalize_transcript(raw_text)
        except Exception:
            log("transcription failed")
            raise

        if not transcript:
            log("transcription was empty")
            return

        activate_window(self.target_window)
        time.sleep(0.12)
        type_unicode_text(transcript)
        log(f"transcript inserted, chars={len(transcript)}")


def load_model() -> WhisperModel:
    try:
        model = WhisperModel(
            MODEL_NAME,
            device="cuda",
            compute_type="float16",
            local_files_only=True,
        )
        log("model loaded on CUDA")
        return model
    except Exception:
        log("CUDA model load failed; falling back to CPU")
        model = WhisperModel(
            MODEL_NAME,
            device="cpu",
            compute_type="int8",
            local_files_only=True,
        )
        log("model loaded on CPU")
        return model


def run() -> int:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    mutex = acquire_single_instance()
    if mutex is None:
        return 0

    PID_FILE.write_text(str(os.getpid()), encoding="ascii")
    SIGNAL_FILE.unlink(missing_ok=True)
    log("service starting")

    try:
        dictation = LocalDictation(load_model())
        log("service ready")
        while True:
            if SIGNAL_FILE.exists():
                SIGNAL_FILE.unlink(missing_ok=True)
                try:
                    if dictation.recording:
                        dictation.stop()
                    else:
                        dictation.start()
                except Exception as error:
                    log(f"toggle failed: {type(error).__name__}: {error}")
            time.sleep(0.05)
    finally:
        PID_FILE.unlink(missing_ok=True)
        kernel32.CloseHandle(mutex)
        log("service stopped")


if __name__ == "__main__":
    sys.exit(run())
