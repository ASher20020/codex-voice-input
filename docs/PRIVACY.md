# Privacy and data flow

## Local by default

- Microphone capture, live preview, WAV storage, final Qwen3-ASR recognition, deterministic cleanup, and cursor insertion all run locally.
- The final worker binds only to `127.0.0.1:11436`.
- Model downloads are explicit scripts using pinned Handy/Hugging Face repositories. No model weights are stored in Git.

## Optional cloud correction

If a DeepSeek-compatible API key is available and `disable_llm` is false, `handy_postprocess.py` may send the already transcribed text to `https://api.deepseek.com/chat/completions` when the local risk detector is triggered. Audio is never sent.

To guarantee offline operation:

```json
{
  "disable_llm": true
}
```

or set `VOICE_INPUT_DISABLE_LLM=1`.

## What is never committed

- Personal databases, notes, or unrelated repositories.
- Raw recordings and generated transcripts under Handy's AppData directory.
- Runtime logs, worker PIDs, generated warmup audio, or local Python path markers.
- API keys, `.env` files, Codex `auth.json`, or runtime `config.json`.
- Model weights and compiled launcher binaries.

The repository `.gitignore` blocks the common runtime artifacts. Before publishing a fork, still review `git status` and `git diff --cached` manually.

## Logs

Runtime logs stay under `%LOCALAPPDATA%\Programs\VoiceInputHotkey`. They contain timestamps, source selection, timing, character counts, and error classes. They are not uploaded. Delete them at any time after stopping the worker.
