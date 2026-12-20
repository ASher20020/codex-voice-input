from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np


APP_DIR = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "VoiceInputHotkey"
CONFIG_FILE = APP_DIR / "config.json"
HANDY_DIR = Path(os.environ["LOCALAPPDATA"]) / "Handy"
HANDY_DLL = HANDY_DIR / "transcribe.dll"
HANDY_EXE = HANDY_DIR / "handy.exe"
RECORDINGS_DIR = Path(os.environ["APPDATA"]) / "com.pais.handy" / "recordings"
WARMUP_WAV = APP_DIR / "qwen_warmup.wav"
LOG_FILE = APP_DIR / "qwen_worker.log"
PID_FILE = APP_DIR / "qwen_worker.pid"
HOST = "127.0.0.1"
PORT = 11436
MAX_DIRECT_SECONDS = float(os.environ.get("QWEN_WORKER_MAX_AUDIO_SECONDS", "60"))
MAX_BODY_BYTES = 1_000_000
WINDOW_POLL_SECONDS = float(os.environ.get("QWEN_WORKER_WINDOW_POLL_SECONDS", "0.1"))


def read_config() -> dict:
    import json

    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


CONFIG = read_config()
DEFAULT_MODEL = (
    Path(os.environ["APPDATA"])
    / "com.pais.handy"
    / "models"
    / "Qwen3-ASR-0.6B-Q8_0.gguf"
)
MODEL_PATH = Path(
    os.environ.get("QWEN_WORKER_MODEL_PATH")
    or CONFIG.get("model_path")
    or str(DEFAULT_MODEL)
)
IDLE_UNLOAD_SECONDS = int(
    os.environ.get(
        "QWEN_WORKER_IDLE_SECONDS", CONFIG.get("idle_unload_seconds", "900")
    )
)
MONITOR_INTERVAL_SECONDS = float(
    os.environ.get(
        "QWEN_WORKER_MONITOR_INTERVAL", CONFIG.get("monitor_interval_seconds", "30")
    )
)
BACKEND = os.environ.get("QWEN_WORKER_BACKEND", CONFIG.get("backend", "auto"))

os.environ.setdefault("TRANSCRIBE_LIBRARY", str(HANDY_DLL))
import transcribe_cpp  # noqa: E402


class AudioTooLong(Exception):
    def __init__(self, duration: float):
        super().__init__(f"audio duration {duration:.2f}s exceeds limit")
        self.duration = duration


class WavFormatError(Exception):
    pass


WATCHER_READY = threading.Event()


def log(message: str) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"{timestamp} {message}\n")


def read_pcm_wav(path: Path) -> tuple[np.ndarray, float]:
    if not path.exists():
        raise FileNotFoundError(str(path))
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        sample_width = handle.getsampwidth()
        sample_rate = handle.getframerate()
        if channels != 1 or sample_width != 2 or sample_rate != 16_000:
            raise WavFormatError(
                f"expected 16 kHz mono 16-bit PCM, got {sample_rate} Hz / "
                f"{channels} ch / {sample_width * 8}-bit"
            )
        frames = handle.readframes(handle.getnframes())
    samples = np.frombuffer(frames, dtype=np.int16)
    if samples.size == 0:
        raise WavFormatError("empty audio")
    duration = samples.size / float(sample_rate)
    pcm = samples.astype(np.float32) / 32768.0
    return np.ascontiguousarray(pcm), duration


def find_warmup_wav() -> Path | None:
    override = os.environ.get("QWEN_WORKER_WARMUP_WAV", "").strip()
    if override:
        path = Path(override)
        return path if path.is_file() else None
    if WARMUP_WAV.is_file():
        return WARMUP_WAV
    candidates = []
    if RECORDINGS_DIR.is_dir():
        for path in RECORDINGS_DIR.glob("*.wav"):
            try:
                seconds = path.stat().st_size / 32_000.0
            except OSError:
                continue
            if 0.8 <= seconds <= 20.0:
                candidates.append((path.stat().st_mtime, path))
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


class ModelState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.model = None
        self.loading = False
        self.warming_up = False
        self.warmup_seconds = 0.0
        self.warmup_error: str | None = None
        self.last_error: str | None = None
        self.backend: str | None = None
        self.last_used = time.monotonic()
        self.load_count = 0
        self.inference_count = 0
        self.trigger_count = 0
        self.preload_count = 0
        self.last_load_seconds = 0.0
        self.last_inference_seconds = 0.0
        self.last_preload_seconds = 0.0
        self.last_trigger: str | None = None

    def _load_locked(self) -> None:
        if self.model is not None:
            return
        self.loading = True
        self.last_error = None
        started = time.monotonic()
        try:
            model = transcribe_cpp.Model(str(MODEL_PATH), backend=BACKEND)
            self.model = model
            self.backend = str(model.backend)
            self.load_count += 1
            self.last_load_seconds = time.monotonic() - started
            log(
                f"model loaded backend={self.backend} "
                f"load={self.last_load_seconds:.2f}s count={self.load_count}"
            )
        except Exception as error:
            self.last_error = f"{type(error).__name__}: {error}"
            log(f"model load failed: {self.last_error}")
            raise
        finally:
            self.loading = False

    def warmup(self) -> None:
        with self.lock:
            self.warming_up = True
            self.warmup_error = None
            started = time.monotonic()
            try:
                path = find_warmup_wav()
                if path is None:
                    self.warmup_error = "no warmup wav"
                    log("warmup skipped: no wav found")
                    return
                self._load_locked()
                pcm, duration = read_pcm_wav(path)
                if duration > MAX_DIRECT_SECONDS:
                    self.warmup_error = "warmup wav too long"
                    log(f"warmup skipped: {duration:.2f}s exceeds limit")
                    return
                with self.model.session() as session:
                    session.run(pcm, language=None, timestamps="none")
                self.warmup_seconds = time.monotonic() - started
                self.last_used = time.monotonic()
                log(
                    f"warmup ok file={path.name} audio={duration:.2f}s "
                    f"total={self.warmup_seconds:.2f}s"
                )
            except Exception as error:
                self.warmup_error = f"{type(error).__name__}: {error}"
                log(f"warmup failed: {self.warmup_error}")
            finally:
                self.warming_up = False

    def preload(self, trigger: str) -> bool:
        with self.lock:
            self.trigger_count += 1
            self.last_trigger = trigger
            if self.model is not None:
                return False
            started = time.monotonic()
            try:
                self._load_locked()
            except Exception:
                return False
            self.last_used = time.monotonic()
            self.preload_count += 1
            self.last_preload_seconds = time.monotonic() - started
            log(
                f"preload ok trigger={trigger} "
                f"elapsed={self.last_preload_seconds:.2f}s count={self.preload_count}"
            )
            return True

    def transcribe(self, path: Path) -> dict:
        with self.lock:
            self._load_locked()
            pcm, duration = read_pcm_wav(path)
            if duration > MAX_DIRECT_SECONDS:
                raise AudioTooLong(duration)

            started = time.monotonic()
            with self.model.session() as session:
                result = session.run(pcm, language=None, timestamps="none")
            elapsed = time.monotonic() - started
            text = result.text.strip()
            if not text:
                raise RuntimeError("empty transcription")

            self.last_inference_seconds = elapsed
            self.last_used = time.monotonic()
            self.inference_count += 1
            log(
                f"transcribe ok file={path.name} audio={duration:.2f}s "
                f"inference={elapsed:.2f}s chars={len(text)}"
            )
            return {
                "text": text,
                "audio_seconds": round(duration, 2),
                "inference_seconds": round(elapsed, 2),
                "backend": self.backend,
            }

    def maybe_unload(self) -> None:
        with self.lock:
            if self.model is None:
                return
            idle = time.monotonic() - self.last_used
            if idle < IDLE_UNLOAD_SECONDS:
                return
            try:
                self.model.close()
            except Exception as error:
                log(f"model unload error: {type(error).__name__}")
            self.model = None
            self.backend = None
            log(f"model unloaded after idle={idle:.0f}s")

    def snapshot(self) -> dict:
        if self.loading:
            status = "loading"
        elif self.warming_up:
            status = "warming"
        elif self.model is not None:
            status = "ready"
        else:
            status = "idle"
        return {
            "status": status,
            "model_loaded": self.model is not None,
            "backend": self.backend,
            "idle_seconds": round(time.monotonic() - self.last_used, 1),
            "idle_unload_seconds": IDLE_UNLOAD_SECONDS,
            "load_count": self.load_count,
            "inference_count": self.inference_count,
            "trigger_count": self.trigger_count,
            "preload_count": self.preload_count,
            "last_trigger": self.last_trigger,
            "last_load_seconds": round(self.last_load_seconds, 2),
            "last_inference_seconds": round(self.last_inference_seconds, 2),
            "last_preload_seconds": round(self.last_preload_seconds, 2),
            "last_warmup_seconds": round(self.warmup_seconds, 2),
            "warmup_error": self.warmup_error,
            "recording_watcher_ready": WATCHER_READY.is_set(),
            "last_error": self.last_error,
        }


STATE = ModelState()


class Handler(BaseHTTPRequestHandler):
    server_version = "CodexQwenWorker/1.0"

    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self.send_json(200, STATE.snapshot())
            return
        self.send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path != "/transcribe":
            self.send_json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY_BYTES:
                self.send_json(400, {"error": "invalid body size"})
                return
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            path_value = payload.get("path")
            if not isinstance(path_value, str) or not path_value:
                self.send_json(400, {"error": "missing path"})
                return
            path = Path(path_value)
            if path.suffix.lower() != ".wav":
                self.send_json(400, {"error": "expected wav file"})
                return
            result = STATE.transcribe(path)
            self.send_json(200, result)
        except AudioTooLong as error:
            self.send_json(
                413,
                {
                    "error": "audio_too_long",
                    "duration": round(error.duration, 2),
                    "limit_seconds": MAX_DIRECT_SECONDS,
                },
            )
        except FileNotFoundError:
            self.send_json(404, {"error": "recording not found"})
        except (WavFormatError, ValueError):
            self.send_json(400, {"error": "invalid wav format"})
        except Exception as error:
            log(f"transcribe failed: {type(error).__name__}: {error}")
            self.send_json(500, {"error": f"{type(error).__name__}: {error}"})

    def log_message(self, format: str, *args: object) -> None:
        return


def idle_monitor() -> None:
    while True:
        time.sleep(MONITOR_INTERVAL_SECONDS)
        STATE.maybe_unload()


USER32 = ctypes.WinDLL("user32", use_last_error=True)
KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
USER32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
USER32.FindWindowW.restype = wt.HWND
USER32.IsWindowVisible.argtypes = [wt.HWND]
USER32.IsWindowVisible.restype = wt.BOOL
USER32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
USER32.GetWindowThreadProcessId.restype = wt.DWORD
KERNEL32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
KERNEL32.OpenProcess.restype = wt.HANDLE
KERNEL32.QueryFullProcessImageNameW.argtypes = [
    wt.HANDLE,
    wt.DWORD,
    wt.LPWSTR,
    ctypes.POINTER(wt.DWORD),
]
KERNEL32.QueryFullProcessImageNameW.restype = wt.BOOL
KERNEL32.CloseHandle.argtypes = [wt.HANDLE]
KERNEL32.CloseHandle.restype = wt.BOOL


def is_handy_process(pid: int) -> bool:
    if pid <= 0:
        return False
    handle = KERNEL32.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buffer))
        if not KERNEL32.QueryFullProcessImageNameW(
            handle, 0, buffer, ctypes.byref(size)
        ):
            return False
        return os.path.normcase(buffer.value) == os.path.normcase(str(HANDY_EXE))
    finally:
        KERNEL32.CloseHandle(handle)


def is_handy_recording_active() -> bool:
    hwnd = USER32.FindWindowW("Tauri Window", "Recording")
    if not hwnd or not USER32.IsWindowVisible(hwnd):
        return False
    pid = wt.DWORD()
    USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return is_handy_process(pid.value)


def recording_window_watcher() -> None:
    WATCHER_READY.set()
    was_active = False
    while True:
        try:
            active = is_handy_recording_active()
        except Exception:
            active = False
        if active and not was_active:
            STATE.preload("handy_recording_window")
        was_active = active
        time.sleep(WINDOW_POLL_SECONDS)


def startup_warmup() -> None:
    STATE.warmup()


def close_handle(handle: int) -> None:
    KERNEL32.CloseHandle(handle)


def acquire_single_instance() -> int | None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, "Local\\CodexQwenAsrWorker")
    if not handle:
        return None
    if ctypes.get_last_error() == 183:
        close_handle(handle)
        return None
    return handle


def run() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    mutex = acquire_single_instance()
    if mutex is None:
        return

    PID_FILE.write_text(str(os.getpid()), encoding="ascii")
    log(f"worker starting pid={os.getpid()} port={PORT}")
    worker_thread = threading.Thread(target=idle_monitor, daemon=True)
    worker_thread.start()
    watcher_thread = threading.Thread(target=recording_window_watcher, daemon=True)
    watcher_thread.start()
    warmup_thread = threading.Thread(target=startup_warmup, daemon=True)
    warmup_thread.start()
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
        try:
            server.serve_forever(poll_interval=0.5)
        finally:
            server.server_close()
    except OSError as error:
        log(f"server bind failed: {type(error).__name__}: {error}")
    finally:
        with STATE.lock:
            if STATE.model is not None:
                try:
                    STATE.model.close()
                except Exception:
                    pass
                STATE.model = None
        PID_FILE.unlink(missing_ok=True)
        close_handle(mutex)
        log("worker stopped")


if __name__ == "__main__":
    run()
