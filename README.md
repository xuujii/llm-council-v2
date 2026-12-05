# LLM Council V2

在 Codex 中召开多模型圆桌。当前 Codex 与启用的 API 模型分别作答，再匿名互评。每位评审只看其他模型的回答，候选顺序独立打乱。主持人汇总证据和分歧，讨论结束后可在本地复盘每份原稿、评语、排名和结论。

## 安装

需要 Windows、Git、Codex 和 Python 3.10 或更新版本。Python 须在 `PATH` 上，并包含用于打开设置窗口的 Tkinter。

在 PowerShell 运行：

```powershell
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$skillsDir = Join-Path $codexDir 'skills'
New-Item -ItemType Directory -Force -Path $skillsDir | Out-Null
$councilDir = Join-Path $skillsDir 'llm-council-v2'
git clone https://github.com/xuujii/llm-council-v2.git $councilDir
& (Join-Path $councilDir 'Open-Model-Settings.cmd')
```

## 配置和使用

1. 在设置窗口选择预设服务商，或添加自定义 API。可选协议包括 OpenAI Chat Completions、Anthropic Messages 和 Gemini GenerateContent。
2. 填写 API 地址和密钥，拉取模型目录或手动输入模型 ID。启用要参加圆桌的模型，选择由当前 Codex 或其中一个 API 模型主持，然后保存。密钥保存在 Windows 凭据管理器中。
3. 在 Codex 聊天中输入 `$llm-council-v2`，再写下问题。若 Skill 列表尚未刷新，重启 Codex。
4. 点击回复里的 **查看本场复盘**，按模型切换原稿和评语，或从设置窗口打开 **讨论记录**。复盘是本地 HTML，由默认浏览器打开。

已有版本的服务商配置、密钥和讨论记录可直接沿用。配置与讨论记录位于用户目录下的 `.llm-council`。题目和互评所需的草稿会发给本场选定的 API 服务商。

## 项目来源

三阶段圆桌流程受 Andrej Karpathy 的 [LLM Council](https://github.com/karpathy/llm-council) 启发。
