# 面条盒 · ComfyUI 桌面工作台 (NoodleBox)

[English README](./README_EN.md) | [AI Agent 老手导览交接文件](./NOODLEBOX_AGENT_GUIDE.md)

**面条盒（NoodleBox）** 是一款轻量、免安装、开源（MIT）的 **Windows ComfyUI 原生桌面工作台**。  
它把 ComfyUI 复杂的“面条节点连线”收纳进清爽直观的参数表单，同时 100% 兼容你本机或远程的 ComfyUI、本地模型与自定义工作流。

---

## 核心特性

- **极致轻量免安装**：基于 Python (`aiohttp` + `pywebview` WebView2)，不打包浏览器内核与重型 AI 库，解压双击 `NoodleBox.exe` 即用；数据全部保存在同级 `./data/`，删除目录即彻底卸载。
- **开局老手 / 新手硬件问卷 + AI Agent 交接**：
  - **老手**：直接指向本机 ComfyUI 目录（兼容官方便携包 / 秋叶包）或填入局域网/云端 ComfyUI 地址，立即读取全部模型与工作流。
  - **新手**：自动体检 GPU 显存 / 内存 / CPU / 磁盘剩余空间，推荐最适合本机的 **SDXL / Flux** 组合，支持一键下载或导出 `NOODLEBOX_AGENT_SETUP.md` 交接文件直接丢给你的 AI Agent（Antigravity / Claude Code / Cursor / Codex 等）自动装完。
  - 压缩包内置 **`NOODLEBOX_AGENT_GUIDE.md`**，老手也可直接发给自己的 AI 30 秒了解全部功能与配置。
- **高效生图与工作流**：
  - 内置零插件 **SDXL + Flux** 空白通用模板，支持拖入 ComfyUI `.png` 原图一键复现工作流与参数（无元数据时友好引导至图像反推）。
  - 工作流缺失节点与模型自动体检提示；支持多后端 ComfyUI 顶部下拉秒切与**一键释放显存（`/free`）**。
  - 顶栏 **全局撤回（`Ctrl+Z`）** 覆盖提示词编辑/清空/剪切、参数修改与后端切换。
- **自带分层提示词翻译**：
  - 内置 14 KB 专业绘画词典与权重语法保护（`(word:1.4)`、`BREAK`、`<lora:...>`）。
  - 在线默认支持 **谷歌翻译** / **免 Key 国内直连** / **正规百度翻译官方 API** / **OpenAI 兼容 API**；支持设置页下载 CPU 离线大模型（0 显存占用）。
- **可按需开关的个人习惯与 5 分类设置**：
  - 5 大分类设置（连接与目录、界面与习惯、翻译与润色、图像反推、向导与更新），支持 **简体中文 / English** 实时切换。
  - 人物外观描写框（默认关）、独立 LoRA 框、SeedVR2 2K/4K 放大（默认关）、输入框帮助提示语、侧边栏模块显隐、自动分类归档（默认关）均可自由开关。
- **隐私与安全**：
  - 全部 API 密钥在 Windows 下使用 **DPAPI 系统级加密** 落盘，切换 API 网址自动清除旧密钥。
  - 严格区分仅本地与在线模式；仅管理本软件自行启动的 ComfyUI / LLM 进程，绝不误杀其他工作台。

---

## 快速开始

### 方式 1：免安装绿色版（推荐）
1. 前往 [GitHub Releases](../../releases) 下载最新 `NoodleBox-v0.1.0-win64-portable.zip`。
2. 解压到任意目录（确保保留同级 `portable.flag`），双击 **`NoodleBox.exe`** 即可启动。

### 方式 2：从源码运行
```bash
git clone https://github.com/SatomiIshiharaa/noodlebox-comfyui.git
cd noodlebox-comfyui
pip install -r requirements.txt
python app_window.py
```

---

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源。
