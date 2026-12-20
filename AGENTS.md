# Agent Playbook

This repository is designed to be deployed by a coding agent on a new Windows machine. Follow this file directly instead of guessing paths or editing registry state.

## Mission

Install a local-first dictation pipeline:

1. Handy handles the microphone, hotkey/overlay, live preview, and WAV capture.
2. A resident Python worker runs Qwen3-ASR 0.6B Q8_0 through Handy's `transcribe.dll`.
3. `HandyPostprocessLauncher.exe` launches `handy_postprocess.py` after Handy finishes.
4. The postprocessor applies deterministic Chinese/English corrections and optionally calls a context model for risky residual text.
5. Final Unicode text is inserted into the original foreground input box.

## Safety and privacy rules

- Work only inside the cloned repository and the documented per-user AppData locations.
- Never commit or upload model weights, API keys, `config.json`, Codex auth files, logs, PID files, recordings, or transcripts.
- Do not print API keys or full auth files in command output.
- Do not kill unrelated `pythonw.exe` processes. Stop the worker by its PID file and verify its command line contains `qwen_worker.py`.
- Preserve an existing `config.json` and existing Handy settings unrelated to this integration.

## Preconditions

- Windows 10/11 x64.
- Handy installed at `%LOCALAPPDATA%\Handy\handy.exe`.
- Python 3.10-3.13 installed as `python.exe`, with `pythonw.exe` beside it.
- Disk space for models: about 1.6 GB for the default setup, about 2.9 GB with Qwen3-ASR 1.7B.
- Start with `powershell -ExecutionPolicy Bypass -File scripts\diagnose.ps1`.

If Handy is missing, install Handy from <https://github.com/cjpais/Handy> first. Do not attempt to recreate Handy inside this repository.

## Deployment sequence

1. Download models:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\fetch-models.ps1
   ```

   This pins the Handy GGUF revisions for Nemotron Streaming 3.5 and Qwen3-ASR 0.6B. Only use `-FinalModel 1.7B` on a machine with enough GPU memory and after explaining the speed and memory cost.

2. Install and configure:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\install.ps1
   ```

   The installer copies runtime files into `%LOCALAPPDATA%\Programs\VoiceInputHotkey`, installs `requirements.txt`, compiles the C# launcher with Windows' built-in `csc.exe`, generates a local warmup WAV, merges `config.json`, configures Handy to use the external script, creates the startup shortcut, and starts the worker.

3. Restart Handy once. Handy keeps settings in memory and can overwrite direct file edits if it stays open. If needed, ask the user to reopen Handy, then verify `%APPDATA%\com.pais.handy\settings_store.json` contains:

   - `paste_method`: `external_script`
   - `external_script_path`: `%LOCALAPPDATA%\Programs\VoiceInputHotkey\HandyPostprocessLauncher.exe`
   - `bindings.transcribe.current_binding`: requested hotkey, default `mousemiddle`
   - `shortcut_activation`: `toggle` unless the user requested hold mode
   - `selected_model`: a streaming model, normally Nemotron Streaming 3.5

4. Verify:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\diagnose.ps1
   Invoke-RestMethod http://127.0.0.1:11436/health
   ```

   Required health fields: `status=ready`, `model_loaded=true`, `recording_watcher_ready=true`, and `warmup_error=null`.

5. Run the regression benchmark:

   ```powershell
   python run_voice_input_benchmark.py
   ```

   Confirm `asr_source=worker`, no unexpected CLI fallback, and final CER/term-hit metrics are no worse than before.

6. Ask the user to perform one real microphone test in a disposable text field. Confirm the start/stop sound, live preview, final insertion, and `/health` counters. Do not commit any resulting recording or transcript.

## Hardware decisions

- **Discrete NVIDIA/AMD GPU, 6 GB+ VRAM:** default 0.6B and `backend: auto`. The model loads during the first second of recording and unloads after 900 seconds idle.
- **Integrated GPU or shared memory:** use 0.6B, `backend: auto`, and lower `idle_unload_seconds` to 300-600. Model memory is shared with system RAM; 16 GB RAM is comfortable, 8 GB is workable with fewer apps open. If the Vulkan driver fails, switch to `backend: cpu`.
- **Very small memory or GPU instability:** set `disable_llm` to true and/or `backend` to `cpu`. Local deterministic corrections still work without any API key.
- **Maximum local accuracy:** Qwen3-ASR 1.7B is the only suggested accuracy upgrade. It is about 2.08 GB on disk and materially slower; do not make it the default silently. Set `model_path` in `config.json` and `VOICE_INPUT_FINAL_MODEL=handy-computer/Qwen3-ASR-1.7B-gguf/Qwen3-ASR-1.7B-Q8_0.gguf` for the CLI fallback path too.

## Runtime files and configuration

Installed runtime directory: `%LOCALAPPDATA%\Programs\VoiceInputHotkey`

`config.json` supports:

```json
{
  "api_key": "",
  "disable_llm": false,
  "backend": "auto",
  "idle_unload_seconds": 900
}
```

- Prefer `DEEPSEEK_API_KEY` or `VOICE_INPUT_API_KEY` in the process environment over storing a key in a file.
- `backend`: `auto` or `cpu`.
- `idle_unload_seconds`: must be positive; the default is 900.
- `disable_llm`: true guarantees transcript text stays local.
- `model_path`: optional absolute path to a custom GGUF.

Environment overrides: `QWEN_WORKER_BACKEND`, `QWEN_WORKER_IDLE_SECONDS`, `QWEN_WORKER_MODEL_PATH`, `VOICE_INPUT_DISABLE_LLM`, `VOICE_INPUT_API_KEY`, `DEEPSEEK_API_KEY`, `VOICE_INPUT_LLM_URL`, `VOICE_INPUT_LLM_MODEL`, `VOICE_INPUT_FINAL_MODEL`, `VOICE_INPUT_WORKER_URL`, `VOICE_INPUT_PYTHONW`.

## Troubleshooting

- **Health endpoint unreachable:** run `scripts\start-worker.ps1`; inspect `%LOCALAPPDATA%\Programs\VoiceInputHotkey\qwen_worker.log`.
- **`413 Request Entity Too Large`:** this is expected for recordings over 60 seconds; `handy_postprocess.py` falls back to Handy's chunking CLI automatically.
- **Hotkey does nothing:** check Handy is running, the selected model is downloaded, and `bindings.transcribe.current_binding` matches the requested key.
- **Text is inserted into the wrong window:** do not switch foreground windows while recording. The worker intentionally targets the window active when the recording completed.
- **No warmup WAV:** rerun `python scripts\generate_warmup.py <appDir>\qwen_warmup.wav`; the worker otherwise uses the newest short Handy recording.
- **Model fails to load:** run `handy.exe --list-devices`; try `backend: "cpu"` to distinguish a Vulkan problem from a missing/corrupt model.

## Definition of done

The worker responds, the Handy hook points to the compiled launcher, both models exist, diagnostics pass critical checks, and a real user dictation produces a final transcript. Do not mark the deployment complete based only on script exit codes.
