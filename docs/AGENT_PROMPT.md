# Copy-paste deployment prompt

把下面这段发给另一台 Windows 电脑上的 Codex 或其他编码 Agent：

```text
请在这台 Windows 电脑上部署 Codex Voice Input。先克隆或进入仓库，完整阅读 AGENTS.md，然后按其中的部署顺序直接执行，不要只给操作建议。

目标：
1. 使用 %LOCALAPPDATA%\Handy\handy.exe 作为麦克风、实时预览和快捷键外壳。
2. 使用 Qwen3-ASR 0.6B Q8_0 做最终本地识别，NVIDIA Nemotron Streaming 3.5 做实时预览。
3. 使用仓库中的 qwen_worker.py、handy_postprocess.py、win_typing.py 和 HandyPostprocessLauncher.cs。
4. 最终文本自动写入当前前台输入框，开始和结束使用 Handy 的提示音与悬浮窗。

执行要求：
- 先运行 scripts\diagnose.ps1，识别缺少的依赖、模型和配置。
- 如果缺少模型，运行 scripts\fetch-models.ps1；不要从非官方链接下载。
- 运行 scripts\install.ps1 完成安装，然后重启或提示用户重启 Handy，使其重新加载设置。
- 如果这台电脑只有核显或内存较小：保持 Qwen3-ASR 0.6B，不要自动换 1.7B；把 idle_unload_seconds 设为 300，并优先使用 backend=auto。只有在 Vulkan 报错时才改用 backend=cpu。
- 如果用户不提供 API Key，启用 disable_llm=true，保证全本地运行。
- 最后运行 scripts\diagnose.ps1、请求 http://127.0.0.1:11436/health、运行 python run_voice_input_benchmark.py，并请用户做一次真实麦克风测试。
- 不要把录音、日志、API Key、config.json、auth.json、模型权重或任何个人文件上传到 GitHub。

完成时请报告：模型路径、后端是 Vulkan 还是 CPU、热态识别耗时、空闲自动卸载时间、诊断结果，以及需要用户手动完成的步骤。
```

English prompt for an international agent:

```text
Deploy Codex Voice Input on this Windows machine. Clone or enter the repository, read AGENTS.md completely, and execute the deployment instead of only describing it.

Use Handy at %LOCALAPPDATA%\Handy\handy.exe for microphone capture, live preview, and the global trigger. Use Qwen3-ASR 0.6B Q8_0 for the final local pass and Nemotron Streaming 3.5 for live preview. Run scripts\diagnose.ps1 first, scripts\fetch-models.ps1 for pinned models, then scripts\install.ps1. Restart Handy so it reloads settings.

On integrated graphics or low-memory systems, keep the 0.6B model, set idle_unload_seconds to 300, and use backend=auto. Switch to backend=cpu only if Vulkan fails. If no API key is available, set disable_llm=true for a fully local pipeline.

Finish by running scripts\diagnose.ps1, checking http://127.0.0.1:11436/health, running python run_voice_input_benchmark.py, and asking the user for one real microphone test. Never upload recordings, transcripts, logs, keys, runtime config, or models. Report backend, latency, idle unload policy, diagnostics, and any manual step.
```
