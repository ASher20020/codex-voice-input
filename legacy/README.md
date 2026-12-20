# Legacy prototypes

These files are kept as a project archive and are not installed or imported by the current pipeline.

- `local_dictation.py`: earlier standalone microphone recorder using `faster-whisper`, `sounddevice`, and a file-based hotkey signal.
- `postprocess_proxy.py`: earlier local OpenAI-compatible proxy that forwarded requests to DeepSeek.
- `voice-input-hotkey.ahk`: earlier AutoHotkey trigger for Windows built-in dictation.

The active implementation uses Handy for recording/live preview, `qwen_worker.py` for final ASR, and `handy_postprocess.py` for correction and insertion. If you want to run a legacy prototype, install its dependencies separately; they are intentionally absent from the main `requirements.txt`.
