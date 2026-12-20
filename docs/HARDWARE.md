# Hardware and memory guide

## Default footprint

| Component | Disk | Approximate runtime cost |
|---|---:|---|
| Nemotron Streaming 3.5 Q8_0 | 716 MB | Handy's live preview model |
| Qwen3-ASR 0.6B Q8_0 | 811 MB | about 1.0 GB GPU memory while loaded |
| Qwen worker process | Python packages | about 312 MB working set while loaded; idle CPU sample was 0 s |

The default 0.6B worker releases GPU memory after 15 minutes without requests. The process stays alive and preloads again when the next Handy recording begins.

## Decision matrix

| Machine | Suggested final model | Backend | Idle unload | Notes |
|---|---|---|---:|---|
| Discrete GPU, 6-8 GB VRAM | Qwen3-ASR 0.6B Q8_0 | `auto` | 900 s | Recommended default; measured about 0.17 s warm ASR on RTX 3070 |
| Discrete GPU, 10 GB+ VRAM, accuracy first | Qwen3-ASR 1.7B Q8_0 | `auto` | 900 s | Better local accuracy, about 2.08 GB on disk and materially slower |
| Integrated GPU, 16 GB+ shared RAM | Qwen3-ASR 0.6B Q8_0 | `auto` | 300-600 s | Preload during speech hides most loading time; keep other GPU-heavy apps closed |
| Integrated GPU, 8 GB shared RAM | Qwen3-ASR 0.6B Q8_0 | `auto` or `cpu` | 300 s | Workable but tighter; disable the optional cloud postprocessor if RAM is constrained |
| CPU only / unstable Vulkan | Qwen3-ASR 0.6B Q8_0 | `cpu` | 300-600 s | Still local and functional; final recognition after speech is noticeably slower |

## Why 0.6B is the portable default

The 0.6B Q8 model is about 0.8 GB on disk. It supports Chinese, English, Cantonese, and mixed-language speech, and fits the same `transcribe.dll` runtime that Handy already installs. The 1.7B model is a useful accuracy tier, but doubling the weight size, more than doubling disk use, and slower decoding make it a poor silent default for thin laptops.

## Integrated-GPU expectations

- The model does not require a discrete NVIDIA GPU. `auto` lets `transcribe.cpp` select an available Vulkan device; `cpu` is an explicit escape hatch.
- Integrated graphics share RAM with Windows, so the relevant limit is total free memory rather than "VRAM" alone.
- Because preload starts when Handy enters recording mode, a typical one-second load overlaps with normal speech. A very short click-and-speak utterance can still wait a few hundred milliseconds at the end.
- The optional cloud correction is separate from local ASR. Disable it with `disable_llm: true` when offline or memory-constrained.

## Tuning

Edit `%LOCALAPPDATA%\Programs\VoiceInputHotkey\config.json`:

```json
{
  "backend": "auto",
  "idle_unload_seconds": 300,
  "disable_llm": true
}
```

For a custom GGUF, add `"model_path": "C:\\path\\to\\model.gguf"`. The fallback CLI model id can be set with `VOICE_INPUT_FINAL_MODEL`.
