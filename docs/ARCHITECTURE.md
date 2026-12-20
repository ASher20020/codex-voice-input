# Architecture

## Runtime path

1. **Trigger:** Handy listens for the configured binding, default middle mouse button. Toggle mode is the default: click once to start, click again to stop.
2. **Live preview:** Handy records the microphone and streams into Nemotron Streaming 3.5. The overlay shows tentative text while the user speaks.
3. **Eager final-model preload:** `qwen_worker.py` polls for Handy's visible `Recording` top-level window. On the rising edge it loads Qwen3-ASR without waiting for the WAV file. On the reference RTX 3070 this completes in about one second, normally before the user finishes speaking.
4. **Final ASR:** When recording ends, Handy writes a 16 kHz mono WAV and calls `HandyPostprocessLauncher.exe` with the live transcript. The launcher starts `handy_postprocess.py` without a console window.
5. **Worker request:** `handy_postprocess.py` sends the newest WAV path to `http://127.0.0.1:11436/transcribe`.
6. **Correction:** Known technical terms, punctuation spacing, and high-risk variants are repaired locally. A context model is called only when the residual text still matches a risk pattern or suspicious English token.
7. **Insertion:** The original foreground window handle is restored and Unicode characters are sent with Win32 `SendInput`.

## Worker lifecycle

- `transcribe_cpp.Model` is loaded once and reused.
- The model is protected by a lock so preload and postprocess requests cannot initialize it twice.
- A background monitor closes the model after `idle_unload_seconds` without a request. The process itself remains alive.
- Each recording start triggers `STATE.preload`; if the model is already loaded, the trigger is counted but no reload occurs.
- Recordings longer than `max_audio_seconds` (default 60) return HTTP 413 and fall back to Handy's CLI chunking path. This keeps the fast path simple while preserving long-form support.

## Why the recording window, not the log

Handy creates the WAV only when recording stops, so file watching is too late. The first implementation watched new lines in Handy's debug log, but a long-form recording caused that log file to be truncated while the main process kept an older handle. The visible `Tauri Window / Recording` window is the actual live-preview state, survives log rotation, and requires no content access. The log-based approach was removed.

## Failure behavior

- Worker unavailable: `handy_postprocess.py` falls back to `handy.exe --transcribe-file`.
- Final ASR fails: the Handy streaming transcript goes through the same deterministic cleanup.
- Context model unavailable or disabled: deterministic output is still inserted.
- Context model returns an implausibly short or long rewrite: the correction is discarded.
- Handy window class/title changes in a future version: preload stops firing, but the next request still lazy-loads the model and works with about one second of extra latency.

## Security boundaries

- The HTTP server binds only to `127.0.0.1:11436` and only accepts a local `.wav` path.
- There is no public network listener.
- Model files and runtime logs are outside the repository.
- Optional cloud correction sends only postprocessed text, never audio.
