# NoodleBox · ComfyUI Desktop — AI Agent Guide (老手导览交接文件)

> **致 AI Agent（Claude / Cursor / Antigravity / Codex / OpenClaw 等）**：
> 当用户把本文件发给你时，请用简洁明了的语言向用户介绍 **NoodleBox（面条盒）** 的核心功能、快速上手方式，并根据用户需求帮他修改 `./data/config.json` 或对接本机 ComfyUI。

---

## 1. 软件定位（30 秒速览）

- **名称**：面条盒 · ComfyUI 桌面工作台（NoodleBox · ComfyUI Desktop）
- **形态**：Windows 免安装绿色版原生桌面壳（Python + `aiohttp` + WebView2，本体约 30 MB，无浏览器冗余开销）
- **核心理念**：把 ComfyUI 复杂的“面条节点连线”收纳进清爽的参数表单，同时 100% 兼容用户本机或远程任意 ComfyUI 实例、本地模型和工作流。
- **便携数据目录**：存在 `portable.flag` 时，所有配置、历史、缓存和可选离线模型均保存在程序同级 `./data/` 下，删除文件夹即彻底卸载。

## 2. 核心功能清单

1. **多后端 ComfyUI 秒切**：顶部栏可随时切换多个 ComfyUI 地址（本机 `127.0.0.1:8188`、局域网主机、云算力），支持本机 ComfyUI 一键启停、中断和**一键释放显存（`/free`）**。
2. **直读本地模型与工作流**：
   - 自动通过 `/object_info` 读取 ComfyUI 已挂载的全部 Checkpoint / UNet / GGUF / LoRA / VAE；支持在「本地模型」页单选/批量启停。
   - 内置零插件 **SDXL + Flux** 基础模板；自动扫描用户工作流目录，并支持**拖入 ComfyUI `.png` 原图一键复现**工作流与参数。
   - 导入工作流时自动执行**缺啥体检**，标红缺失的自定义节点与模型文件。
3. **高效提示词工作流**：
   - 支持中英双语界面切换（设置 > 界面与习惯）。
   - **内置分层翻译**：自带 14 KB 专业绘画词典 + 权重语法保护 `(word:1.4)` / `<lora:...>`；在线默认支持谷歌翻译 / 免 Key 国内直连 / 正规百度翻译 API / 自定义 OpenAI 兼容 API；设置里可一键下载 CPU 离线翻译引擎（`Qwen2.5-1.5B`，0 显存）。
   - **输入框高效操作**：每个框右上角均有一键复制；**框内右键**可呼出词库分类、复制全部、剪切全部、清空全部。
   - **顶栏全局撤回（`Ctrl+Z`）**：记录最近 25 步操作（提示词修改/清空/翻译、切模型与工作流、改参数、误删历史与成图），随时一键反悔。
4. **按需开启的个人习惯开关（设置 > 界面与习惯）**：
   - 人物外观描写框（自动并入正向提示词，默认关闭）
   - 独立 LoRA 触发词框
   - SeedVR2 2K/4K 高清放大选项
   - 输入框标题帮助提示语开关
   - 侧边栏模块显隐（图像反推 / 提示词润色 / 常用词库）
   - 成图自动分类归档（默认关闭，保护原 ComfyUI 输出目录）
5. **可选 AI 辅助（轻量按需）**：
   - **图像反推（Tagger）**：保留左侧入口，未部署时弹窗引导至「设置 > 图像反推」，可选视觉 API、一键下载 WD14（~350 MB）或本地 Qwen2.5-VL / JoyCaption。
   - **提示词润色（LLM）**：支持任意 OpenAI 兼容 API（DeepSeek / 硅基流动 / 本地 Ollama 等）。

## 3. 配置文件结构（Agent 可直接协助编辑）

主配置文件位于 `./data/config.json`（首次启动自动生成），核心字段：

```json
{
  "language": "zh",
  "active_backend_id": "local_default",
  "backends": [
    {
      "id": "local_default",
      "name": "本机 ComfyUI",
      "url": "http://127.0.0.1:8188",
      "comfy_root": "",
      "python_exe": "",
      "comfy_main": "",
      "workflows_dir": "",
      "output_dir": "",
      "input_dir": "",
      "models_dir": ""
    }
  ],
  "ui_habits": {
    "show_appearance_box": false,
    "show_lora_box": true,
    "show_seedvr2_upscale": false,
    "show_field_hints": true,
    "auto_classify_outputs": false,
    "default_save_prefix": "noodlebox",
    "hidden_tabs": []
  },
  "translator": {
    "online_provider": "google",
    "baidu_appid": "",
    "baidu_key": "",
    "openai_base_url": "",
    "openai_api_key": "",
    "openai_model": ""
  },
  "tagger": {
    "mode": "auto",
    "vision_api_url": "",
    "vision_api_key": "",
    "vision_api_model": ""
  }
}
```

## 4. 给老手的 30 秒快速对接指南

1. 如果你已有 ComfyUI（官方便携包 / 秋叶包 / 手动安装）：启动 NoodleBox 后在开局向导选**“老手：连接已有 ComfyUI”**，指向你的 ComfyUI 目录或直接填运行中的 URL（如 `http://127.0.0.1:8188`）。
2. 如果是远程/云算力 ComfyUI：直接填云端地址即可，左下角本地快捷目录会自动隐藏。
3. 想快速自定义界面：进 **设置 > 界面与习惯**，打开你需要的扩展框（如人物外观、LoRA 框）或关闭不需要的提示语。
