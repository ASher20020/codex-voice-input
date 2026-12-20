# Codex Voice Input

![Codex Voice Input poster](docs/assets/poster.png)

本地优先的 Windows 桌面语音输入：按鼠标中键开始，Handy 负责实时预览，Qwen3-ASR 负责最终识别，再把整理后的文字写入当前光标。

[项目主页](https://asher20020.github.io/codex-voice-input/) · [Agent 部署提示词](docs/AGENT_PROMPT.md) · [架构](docs/ARCHITECTURE.md) · [硬件适配](docs/HARDWARE.md) · [隐私说明](docs/PRIVACY.md)

## 特性

- **实时预览 + 最终识别**：Nemotron Streaming 3.5 提供即时字幕，Qwen3-ASR 0.6B 输出更准确的最终文本。
- **说话时预加载**：Handy 进入录制状态后立即加载最终模型，典型口述结束时已经准备好。
- **空闲释放显存**：后台进程常驻，15 分钟无请求后卸载模型；下次录音开始再预加载。
- **术语与标点修复**：本地规则处理中英混合、空格、标点及常见误识别；仅在必要时调用可选的上下文模型。
- **可迁移**：固定版本模型链接、安装脚本、环境诊断和 Agent 操作说明，不把个人配置或模型权重放进 Git。

## 工作流

```text
中键开始 -> Handy + Nemotron 实时预览
         -> 检测到录制窗口 -> 后台预加载 Qwen3-ASR
中键结束 -> Handy 保存 WAV -> 本地最终识别 -> 术语修正 -> 写入原前台窗口
```

## 实测

![Benchmark snapshot](docs/assets/benchmark.png)

参考机：Windows 11，RTX 3070 8 GB。14 条合成语音回归集上，热态最终识别平均 `0.18 s`、最慢 `0.36 s`，CER `3.5% -> 0%`，术语命中 `90% -> 100%`；从开始录制到最终模型加载完成约 `1.08 s`，空闲卸载后的首次请求约 `1.00 s`。合成结果用于回归测试，不代表所有口音和环境。

## 快速部署

前置条件：Windows 10/11、已安装 [Handy](https://github.com/cjpais/Handy)、Python 3.10-3.13。

```powershell
git clone https://github.com/ASher20020/codex-voice-input.git
cd codex-voice-input

# 从固定版本链接下载模型到 Handy 模型目录（可选）
powershell -ExecutionPolicy Bypass -File scripts\fetch-models.ps1

# 安装依赖、复制运行文件、编译启动器、配置 Handy、创建自启动
powershell -ExecutionPolicy Bypass -File scripts\install.ps1

# 检查真实安装状态
powershell -ExecutionPolicy Bypass -File scripts\diagnose.ps1
```

安装后重启一次 Handy，让它重新读取配置。另一台电脑交给 Agent 时，直接使用 [docs/AGENT_PROMPT.md](docs/AGENT_PROMPT.md)。

低内存、核显或纯 CPU 配置：

```powershell
# 核显 / 低内存：5 分钟释放 + 完全本地
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -IdleTimeoutSeconds 300 -DisableLlm

# Vulkan 不稳定时强制 CPU
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -Backend cpu
```

## 模型

模型不存入仓库，下载脚本使用固定 revision。

| 角色 | 模型 | 大小 | 链接 |
|---|---|---:|---|
| 实时预览 | Nemotron Streaming 3.5 0.6B Q8_0 | 约 716 MB | [Handy GGUF](https://huggingface.co/handy-computer/nemotron-3.5-asr-streaming-0.6b-gguf/tree/6d44e540bc31b0de1dbe174a3cea87f53a7f22fb) |
| 最终识别 | Qwen3-ASR 0.6B Q8_0 | 约 811 MB | [Handy GGUF](https://huggingface.co/handy-computer/Qwen3-ASR-0.6B-gguf/tree/e4e16599b900eb0cb36e524514756bb92eb092b7) · [Qwen 官方仓库](https://github.com/QwenLM/Qwen3-ASR) |
| 准确率升级 | Qwen3-ASR 1.7B Q8_0 | 约 2.08 GB | [Handy GGUF](https://huggingface.co/handy-computer/Qwen3-ASR-1.7B-gguf/tree/92282af1610a2db19d66f2bef1e260f5deca782d) |

项目代码使用 MIT 许可证，模型与 Handy 遵循各自上游许可。

## 硬件选择

| 机器 | 建议 | 说明 |
|---|---|---|
| 独显 6-8 GB | 0.6B · `auto` · 900 s | 默认推荐，实测约 1 GB 显存增量 |
| 核显 / 共享内存 | 0.6B · `auto` · 300-600 s | 建议 16 GB RAM，使用共享内存与 Vulkan |
| 纯 CPU / Vulkan 异常 | 0.6B · `cpu` · 300-600 s | 可用，最终识别会比 GPU 慢 |
| 追求较高准确率 | 1.7B · `auto` | 更大、更慢，8 GB 显存或核显上需要自行测量 |

详细参数见 [docs/HARDWARE.md](docs/HARDWARE.md)。

## 隐私与可选纠错

默认链路只在本地处理，音频不会上传。只有在提供 API Key 且 `disable_llm` 为 false 时，少量风险文本才会发送给 DeepSeek 兼容接口；在 `config.json` 设置 `"disable_llm": true` 即可完全离线。

仓库不包含个人数据库、录音、转录历史、日志、API Key、`auth.json`、运行时 `config.json` 或模型权重。更多说明见 [docs/PRIVACY.md](docs/PRIVACY.md)。

## 目录

```text
qwen_worker.py                 常驻最终识别服务、预加载与空闲卸载
handy_postprocess.py           最终转写、术语规则、可选纠错与写回
win_typing.py                  Win32 Unicode 输入
HandyPostprocessLauncher.cs    Handy 调用的无窗口启动器
run_voice_input_benchmark.py   合成语音回归测试
scripts/                       下载、安装、启动、停止、诊断、海报生成
docs/                          GitHub Pages、Agent 提示词与专项说明
legacy/                        早期 Whisper / AutoHotkey 原型存档
```
