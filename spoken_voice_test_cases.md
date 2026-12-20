# 语音输入口述测试用例

测试方式：先点一下目标输入框，再点鼠标中键开始录音；说完一段后稍等半秒，再点中键结束。每次尽量单独录一句，方便判断英文、标点、长句和速度问题。

## 1. 基础中文与标点

这个方案有两个问题：第一，延迟太高；第二，标点不稳定。先修复这两个问题，再继续测试。

## 2. DeepSeek 语境

请检查 DeepSeek 的 API 返回结果，并把 DBC 的 API 账号配置迁移到 DeepSeek。

## 3. DeepSeek VPN 与超时

刚才调用 DBC 的 API 一直失败，原来是 DBC 的 VPN 没有连接，请把 DBC 的连接状态和超时提醒加进去。

## 4. 元讨论保护

这里的 DeepSeek 刚才被识别成了 DBC，我不希望它再出现这个错误，但讨论错误本身时可以保留 DBC 这个写法。

## 5. 英文产品名

请对比 DeepSeek、Claude 和 Codex 在英文技术问题上的回答，并输出 JSON 结果。

## 6. 软件与工具链

我在 GitHub 上下载了一个 Python 项目，用 CUDA 跑 GPU 推理，最后通过 API 返回 JSON。

## 7. Codex 与 Windows 工具

请打开 Codex，检查 AutoHotkey 和 PowerShell 脚本，然后更新 Visual Studio Code 里的配置。

## 8. GPU 训练

新一批 GPU 训练还没有提交，数据准备任务发现训练集存在重复地址。

## 9. VR 索引与去重

保留原索引，核查重复行是否完全一致，生成可追溯的去重训练集。

## 10. Mask 门控

不要放宽阈值，也不要把 Mask 门控关闭，测试结束后输出完整报告。

## 11. 控制工程

用 MATLAB 检查 Simulink 模型，然后在 CarSim 里验证 MPC 和 LQR 控制参数。

## 12. 英文技术词与项目内部命名

请把 Qwen3 的最终识别结果写入 HandyPostprocessLauncher，并检查 TranscribeCpp 的 vocabulary 参数和 CUDA kernel 日志。

## 13. 长句连续性

数据检查已经发现重复记录，因此先停止训练任务；等原索引完成核查以后，再生成去重训练集并重新提交。

## 14. 中英数字混合

请把 batch size 设为 16，learning rate 设为 0.001，然后重新提交 GPU 训练任务。

## 15. 新术语压力测试

请检查 RoPE scaling、FlashAttention、TensorRT 和 ONNX Runtime 的兼容性，并把结果写入 benchmark report。
