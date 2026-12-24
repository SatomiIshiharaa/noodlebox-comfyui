<p align="center">
  <img src="./static/icon.png" width="112" alt="NoodleBox Logo" />
</p>

<h1 align="center">面条盒 · ComfyUI 桌面工作台 (NoodleBox)</h1>

<p align="center">
  <b>轻量、免安装、开源的 Windows ComfyUI 原生桌面壳 — 把满屏“面条节点”收进清爽工作台</b>
</p>

<p align="center">
  <a href="./README_EN.md">English README</a> ·
  <a href="https://github.com/SatomiIshiharaa/noodlebox-comfyui/releases">下载免安装绿色版 (Releases)</a> ·
  <a href="./NOODLEBOX_AGENT_GUIDE.md">AI Agent 老手导览交接文件</a>
</p>

---

## 界面预览

| 快速生图（English 原生双语） | 图像反推（简体中文） |
| :---: | :---: |
| ![Generate EN](./docs/screenshots/generate_en.png) | ![Image Tagger ZH](./docs/screenshots/tagger_zh.png) |

<details>
<summary>点击展开更多截图（Image Tagger English）</summary>

![Image Tagger EN](./docs/screenshots/tagger_en.png)

</details>

---

## 为什么做面条盒（NoodleBox）？

- **极轻免安装（~35 MB）**：基于 Python (`aiohttp` + `pywebview` WebView2)，不捆绑 Electron 浏览器内核、不塞入 PyTorch / CUDA / 大模型权重；解压双击 `NoodleBox.exe` 即用，所有数据保存在同级 `./data/`，删文件夹即彻底卸载。
- **首次启动自动适配系统语言**：简体中文 Windows 自动启动中文版，其他所有语言系统自动启动 **English** 版（设置里随时切换）。
- **既照顾老手，也照顾纯新手**：
  - **老手**：指向本机已有 ComfyUI（兼容官方便携包 / 秋叶包 / Git 源码）或局域网/云端 ComfyUI 地址，立即读取全部模型与工作流。
  - **新手**：内置硬件自动体检（GPU 显存 / 内存 / CPU / 磁盘剩余空间），推荐最适合本机的 **SDXL / Flux** 方案，并支持一键导出 **`NOODLEBOX_AGENT_SETUP.md`** 交接文件，直接丢给你的 AI Agent（Antigravity / Claude Code / Cursor / Codex 等）全自动帮装。

---

## 核心功能

1. **多后端 ComfyUI 秒切 & 显存控制**：顶栏下拉切换本机 / 局域网 / 云端 ComfyUI，支持**一键释放显存（`/free`）**、实时显存/温度状态与进程隔离管理（只管理本软件自行启动的进程，绝不误杀其他工作台）。
2. **通用工作流与拖图复现**：内置零插件 **SDXL + Flux** 空白基础模板；支持直接把 ComfyUI `.png` 原图拖进窗口一键复现工作流与参数（无元数据时自动引导至图像反推）；导入工作流自动执行**缺失节点与模型体检**。
3. **顺手的提示词工作流**：
   - 顶栏 **全局撤回（`Ctrl+Z`）**：覆盖提示词编辑/清空/剪切、参数调整与后端切换。
   - 每个输入框配**一键复制** + **显性词库按钮** + **统一右键菜单**（词库分类 / 复制 / 粘贴 / 一键剪切全部 / 一键清空）。
   - **自带分层提示词翻译**：内置 14 KB 专业绘画词典与权重语法保护（`(word:1.4)`、`BREAK`、`<lora:...>`）；在线可选 **谷歌翻译（默认）** / **免 Key 国内直连** / **百度翻译官方 API** / **OpenAI 兼容 API**；设置页支持下载 CPU 离线引擎（0 显存）。
4. **5 分类设置与个人习惯开关**：
   - 设置重组为 5 大标签：**连接与目录 / 界面与习惯 / 翻译与润色 / 图像反推 / 向导与更新**。
   - 人物外观描写框（默认关）、独立 LoRA 触发词框、SeedVR2 2K/4K 放大（默认关）、输入框括号帮助提示语、侧边栏模块显隐、自动分类归档（默认关）全部可自由开关。
5. **按需轻量化图像反推 & 提示词润色**：
   - 图像反推支持**一键导入本地已有反推模型目录**、一键下载 **WD14（~350 MB）** 或配置多模态视觉 API。
   - 提示词润色支持任意 **OpenAI 兼容 API**（DeepSeek / 硅基流动 / 本地 Ollama）。
6. **隐私与安全**：API 密钥在 Windows 下采用 **DPAPI 系统级加密**落盘，更换 API 网址自动清除旧密钥；严格遵守仅本地模式零联网策略。

---

## 快速上手

### 方式 1：直接下载免安装绿色版（推荐）
1. 前往 [Releases 页面](https://github.com/SatomiIshiharaa/noodlebox-comfyui/releases) 下载 `NoodleBox-v0.1.1-win64-portable.zip`。
2. 解压到任意目录（保留同级 `portable.flag`），双击 **`NoodleBox.exe`** 启动。
3. 跟随首次启动向导：
   - **已有 ComfyUI**：选「老手」，填入 ComfyUI 地址或选择本地目录即可开始生图。
   - **还没有 ComfyUI**：选「新手」，核对自动体检的显卡/内存/硬盘配置，一键导出 `NOODLEBOX_AGENT_SETUP.md` 丢给你的 AI Agent 自动部署，或在软件内直接下载模型。
   - **老手速览**：压缩包根目录自带 `NOODLEBOX_AGENT_GUIDE.md`，直接发给你的 AI 即可 30 秒了解全部隐藏开关和配置结构。

### 方式 2：从源码运行
```bash
git clone https://github.com/SatomiIshiharaa/noodlebox-comfyui.git
cd noodlebox-comfyui
pip install -r requirements.txt
python app_window.py
```

---

## 常见问题（FAQ）

- **Q：Windows 首次双击提示“Windows 已保护你的电脑（未知发布者）”怎么办？**  
  A：开源个人项目未购买付费 EV 签名证书，点击 **“更多信息” → “仍要运行”** 即可；所有 Release 压缩包均由本仓库 [GitHub Actions](https://github.com/SatomiIshiharaa/noodlebox-comfyui/actions) 公开构建，源码完全透明。
- **Q：提示缺少 WebView2 运行时怎么办？**  
  A：Windows 11 及大多数 Windows 10 已内置 WebView2；若为精简版系统，请前往微软官网下载安装免费的 *Microsoft Edge WebView2 Runtime*。
- **Q：怎么彻底卸载或迁移到别的盘？**  
  A：所有配置、历史与可选模型均在 `./data/` 目录中。直接复制整个文件夹即可迁移，删除文件夹即彻底卸载。

---

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源，欢迎 Star、Issue 与 PR！
