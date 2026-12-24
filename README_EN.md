<p align="center">
  <img src="./static/icon.png" width="112" alt="NoodleBox Logo" />
</p>

<h1 align="center">NoodleBox · ComfyUI Desktop</h1>

<p align="center">
  <b>Lightweight, portable, MIT-licensed Windows desktop studio for ComfyUI — tucking spaghetti node graphs into a clean workbench.</b>
</p>

<p align="center">
  <a href="./README.md">简体中文 README</a> ·
  <a href="https://github.com/SatomiIshiharaa/noodlebox-comfyui/releases">Download Portable ZIP (Releases)</a> ·
  <a href="./NOODLEBOX_AGENT_GUIDE.md">AI Agent Guide</a>
</p>

---

## Screenshots

| Generate Workbench (English UI) | Image Tagger (English UI) |
| :---: | :---: |
| ![Generate EN](./docs/screenshots/generate_en.png) | ![Image Tagger EN](./docs/screenshots/tagger_en.png) |

<details>
<summary>More Screenshots (Simplified Chinese UI)</summary>

![Image Tagger ZH](./docs/screenshots/tagger_zh.png)

</details>

---

## Why NoodleBox?

- **Ultra-Lightweight Portable (~35 MB)**: Built with Python (`aiohttp` + `pywebview` WebView2) — no Electron bloat and no bundled PyTorch/CUDA weights. Unzip and double-click `NoodleBox.exe`; all runtime data stays inside `./data/`.
- **Auto OS Language Detection**: Starts in Simplified Chinese on zh-CN/zh-SG Windows and automatically starts in **English** on all other OS locales (switchable anytime in Settings).
- **Built for Both Veterans & Beginners**:
  - **Veterans**: Point to your existing local ComfyUI folder (Portable / Aki / git clone) or remote/cloud URL to immediately access all your models and workflows.
  - **Beginners**: Auto-probes GPU VRAM, RAM, CPU, and free disk space, recommends the right **SDXL / Flux** tier, and exports **`NOODLEBOX_AGENT_SETUP.md`** so your AI Agent (Antigravity / Claude Code / Cursor / Codex) can automate installation.

---

## Key Features

1. **Multi-Backend Switcher & VRAM Control**: Switch between local, LAN, and cloud ComfyUI backends from the topbar, with **One-Click Free VRAM (`/free`)**, live GPU telemetry, and strict process-ownership isolation (never kills external ComfyUI/LLM processes).
2. **Universal Workflows & PNG Drop-to-Reproduce**: Bundled zero-plugin **SDXL + Flux** starter templates; drag-and-drop any ComfyUI `.png` to reproduce its workflow & parameters (or route to Image Tagger if metadata was stripped); built-in **missing-node & missing-model health check**.
3. **Power-User Prompt UX**:
   - **Global Undo (`Ctrl+Z`)** in the topbar covering prompt edits/clears/cuts, parameter changes, and backend switches.
   - One-click copy buttons, explicit Lexicon button, and unified right-click menu (Categories / Copy / Paste / Cut All / Clear All).
   - **Layered Prompt Translation**: Built-in 14 KB AI-art dictionary preserving `(word:1.4)`, `BREAK`, and `<lora:...>`, plus selectable online providers (Google Translate default, Free Direct, Baidu Official API, OpenAI-compatible API) and optional CPU offline LLM.
4. **5-Tab Settings & Customizable UI Habits**:
   - Organized into **Connections / UI & Habits / Translate & Polish / Image Tagger / Wizard & Updates**.
   - Toggle optional boxes on demand: Character Appearance (off by default), LoRA Triggers, SeedVR2 2K/4K Upscale (off by default), field helper hints, sidebar tabs, and output auto-archiving (off by default).
5. **On-Demand Image Tagger & Prompt Polish**:
   - Import an existing local tagger folder in one click, download lightweight **WD14 (~350 MB)**, or plug in any OpenAI-compatible Vision/LLM API.
6. **Security & Privacy First**: API keys are encrypted on disk with **Windows DPAPI** and automatically cleared if you switch service endpoints; strict offline mode guarantees zero outbound requests.

---

## Quick Start

### Option 1: Portable Release (Windows 10/11, Recommended)
1. Download `NoodleBox-v0.1.0-win64-portable.zip` from [GitHub Releases](https://github.com/SatomiIshiharaa/noodlebox-comfyui/releases).
2. Extract anywhere (keep `portable.flag` beside the exe) and double-click **`NoodleBox.exe`**.
3. Follow the first-run wizard to connect an existing ComfyUI or run the beginner hardware check & export `NOODLEBOX_AGENT_SETUP.md`.

### Option 2: Run From Source
```bash
git clone https://github.com/SatomiIshiharaa/noodlebox-comfyui.git
cd noodlebox-comfyui
pip install -r requirements.txt
python app_window.py
```

---

## FAQ

- **Q: Windows SmartScreen says "Windows protected your PC"?**  
  A: As an independent open-source project without a paid EV certificate, click **More info → Run anyway**. Every release ZIP is transparently built via [GitHub Actions](https://github.com/SatomiIshiharaa/noodlebox-comfyui/actions) directly from this repository.
- **Q: Missing WebView2 Runtime?**  
  A: Windows 11 and most Windows 10 PCs include WebView2. On stripped-down systems, install the free *Microsoft Edge WebView2 Runtime* from Microsoft.
- **Q: How do I uninstall or move NoodleBox?**  
  A: Everything lives in `./data/`. Move the folder to migrate, or delete the folder to uninstall cleanly.

---

## License

Released under the [MIT License](./LICENSE). Stars, issues, and PRs are welcome!
