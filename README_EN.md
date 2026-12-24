# NoodleBox · ComfyUI Desktop

[简体中文 README](./README.md) | [AI Agent Guide](./NOODLEBOX_AGENT_GUIDE.md)

**NoodleBox** is a lightweight, portable, MIT-licensed **Windows native desktop frontend for ComfyUI**.  
It tucks ComfyUI's spaghetti node graphs into a clean parameter workbench while staying 100% compatible with your local or remote ComfyUI instance, local models, and custom workflows.

---

## Highlights

- **Ultra-Lightweight Portable App**: Built with Python (`aiohttp` + `pywebview` WebView2), zero Electron bloat and zero bundled PyTorch/CUDA weights. Unzip and run `NoodleBox.exe`; all runtime data stays inside `./data/`.
- **Veteran / Beginner Onboarding & AI Agent Handoff**:
  - **Veterans**: Point to your existing ComfyUI folder (Portable / Aki / git clone) or remote URL to load your models and workflows immediately.
  - **Beginners**: Auto-detects GPU VRAM, RAM, CPU, and free disk space, recommends the right **SDXL / Flux** tier, and exports `NOODLEBOX_AGENT_SETUP.md` so your AI Agent (Antigravity / Claude Code / Cursor / Codex) can automate installation.
  - Includes **`NOODLEBOX_AGENT_GUIDE.md`** in the release zip so power users can drop it to their AI Agent for an instant tour.
- **Streamlined Generation UX**:
  - Bundled zero-plugin **SDXL + Flux** starter workflows, drag-and-drop ComfyUI `.png` reproduction (or fallback to Image Tagger), and workflow missing-node / missing-model health check.
  - Topbar **Multi-Backend Switcher**, **One-Click Free VRAM (`/free`)**, and **Global Undo (`Ctrl+Z`)**.
  - Prompt box one-click copy buttons, lexicon picker, unified right-click menu (Categories / Copy / Paste / Cut All / Clear All), and toggleable helper hints.
- **Layered Prompt Translation & Optional AI Add-ons**:
  - Built-in 14 KB AI-art dictionary with SD weight/`BREAK`/`<lora:...>` preservation, plus selectable online providers (Google Translate default, Free Direct, Baidu Official API, OpenAI-compatible API) and optional CPU offline LLM.
  - Optional Image Tagger (WD14 / Vision API / Qwen-VL) and OpenAI-compatible Prompt Polish — clean popup guidance when unconfigured.
- **5-Tab Settings & Security First**:
  - Live **Chinese / English** UI switching and toggles for optional power-user boxes (Character Appearance, LoRA triggers, SeedVR2 upscale, auto-archive, sidebar tabs).
  - API keys encrypted on disk with **Windows DPAPI**; strict offline privacy mode; process ownership isolation so external ComfyUI/LLM processes are never killed.

---

## Quick Start

### Portable Release (Windows 10/11, Recommended)
1. Download `NoodleBox-v0.1.0-win64-portable.zip` from [GitHub Releases](../../releases).
2. Extract anywhere and double-click **`NoodleBox.exe`**.

### Run From Source
```bash
git clone https://github.com/SatomiIshiharaa/noodlebox-comfyui.git
cd noodlebox-comfyui
pip install -r requirements.txt
python app_window.py
```

---

## License

Released under the [MIT License](./LICENSE).
