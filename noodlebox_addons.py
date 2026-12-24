"""NoodleBox Addons: Hardware Probe, Recommendations, Agent Handoff, Health Check, Downloads & Updates."""

from __future__ import annotations

import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import noodlebox_config as nb_cfg


# ---------------------------------------------------------------------------
# 1. Hardware Probe (Zero heavy dependencies)
# ---------------------------------------------------------------------------

def _get_ram_gb() -> float:
    try:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        return round(stat.ullTotalPhys / (1024 ** 3), 1)
    except Exception:
        return 16.0


def _get_gpu_info() -> Dict[str, Any]:
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            timeout=3,
            creationflags=flags,
        ).decode("utf-8", errors="ignore").strip()
        if out:
            line = out.splitlines()[0]
            parts = [p.strip() for p in line.split(",")]
            name = parts[0] if parts else "NVIDIA GPU"
            vram_mb = float(parts[1]) if len(parts) > 1 else 0.0
            return {
                "vendor": "nvidia",
                "name": name,
                "vram_gb": round(vram_mb / 1024.0, 1),
            }
    except Exception:
        pass
    return {"vendor": "other", "name": "未检测到 NVIDIA 独立显卡 / No NVIDIA GPU", "vram_gb": 0.0}


def probe_hardware(target_path: str = "") -> Dict[str, Any]:
    gpu = _get_gpu_info()
    ram_gb = _get_ram_gb()
    cpu_cores = os.cpu_count() or 4
    cpu_name = platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER", "Unknown CPU")
    check_path = Path(target_path) if target_path else nb_cfg.get_app_dir()
    try:
        while not check_path.exists() and check_path.parent != check_path:
            check_path = check_path.parent
        usage = shutil.disk_usage(str(check_path))
        disk_free_gb = round(usage.free / (1024 ** 3), 1)
    except Exception:
        disk_free_gb = None

    return {
        "gpu_vendor": gpu["vendor"],
        "gpu_name": gpu["name"],
        "vram_gb": gpu["vram_gb"],
        "ram_gb": ram_gb,
        "cpu_cores": cpu_cores,
        "cpu_name": cpu_name,
        "disk_free_gb": disk_free_gb,
        "target_path": str(check_path),
    }


# ---------------------------------------------------------------------------
# 2. Hardware -> Model Recommendation Engine
# ---------------------------------------------------------------------------

MODEL_CATALOG: Dict[str, Dict[str, Any]] = {
    "sdxl_base": {
        "id": "sdxl_base",
        "name": "SDXL 1.0 Base (通用稳定底模)",
        "name_en": "SDXL 1.0 Base (Universal)",
        "size_gb": 6.5,
        "target_rel": "models/checkpoints/sd_xl_base_1.0.safetensors",
        "url_official": "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors",
        "url_mirror": "https://hf-mirror.com/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors",
    },
    "flux1_gguf": {
        "id": "flux1_gguf",
        "name": "Flux.1-dev GGUF Q4_K_S (8G 显存推荐)",
        "name_en": "Flux.1-dev GGUF Q4_K_S (8GB VRAM)",
        "size_gb": 6.8,
        "target_rel": "models/diffusion_models/flux1-dev-Q4_K_S.gguf",
        "url_official": "https://huggingface.co/city96/FLUX.1-dev-gguf/resolve/main/flux1-dev-Q4_K_S.gguf",
        "url_mirror": "https://hf-mirror.com/city96/FLUX.1-dev-gguf/resolve/main/flux1-dev-Q4_K_S.gguf",
    },
    "flux1_fp8": {
        "id": "flux1_fp8",
        "name": "Flux.1-dev FP8 (12G+ 高质量)",
        "name_en": "Flux.1-dev FP8 (12GB+ VRAM)",
        "size_gb": 11.9,
        "target_rel": "models/diffusion_models/flux1-dev-fp8.safetensors",
        "url_official": "https://huggingface.co/Kijai/flux-fp8/resolve/main/flux1-dev-fp8.safetensors",
        "url_mirror": "https://hf-mirror.com/Kijai/flux-fp8/resolve/main/flux1-dev-fp8.safetensors",
    },
    "flux2_quant": {
        "id": "flux2_quant",
        "name": "Flux.1-schnell FP8 快速高质量底模 (12G+ 推荐)",
        "name_en": "Flux.1-schnell FP8 Fast High-Quality (12GB+)",
        "size_gb": 11.9,
        "target_rel": "models/diffusion_models/flux1-schnell-fp8.safetensors",
        "url_official": "https://huggingface.co/Kijai/flux-fp8/resolve/main/flux1-schnell-fp8-e4m3fn.safetensors",
        "url_mirror": "https://hf-mirror.com/Kijai/flux-fp8/resolve/main/flux1-schnell-fp8-e4m3fn.safetensors",
    },
    "sd15_lite": {
        "id": "sd15_lite",
        "name": "SD 1.5 / SDXL Turbo 轻量底模 (≤6G 显存)",
        "name_en": "SD 1.5 / SDXL Turbo Lite (<=6GB VRAM)",
        "size_gb": 2.1,
        "target_rel": "models/checkpoints/v1-5-pruned-emaonly-fp16.safetensors",
        "url_official": "https://huggingface.co/Comfy-Org/stable-diffusion-v1-5-archive/resolve/main/v1-5-pruned-emaonly-fp16.safetensors",
        "url_mirror": "https://hf-mirror.com/Comfy-Org/stable-diffusion-v1-5-archive/resolve/main/v1-5-pruned-emaonly-fp16.safetensors",
    },
    "wd14_tagger": {
        "id": "wd14_tagger",
        "name": "WD14 ViT v2 轻量离线反推 (~350 MB)",
        "name_en": "WD14 ViT v2 Lightweight Offline Tagger (~350 MB)",
        "size_gb": 0.35,
        "target_rel": "data/models/tagger/wd14/model.onnx",
        "url_official": "https://huggingface.co/SmilingWolf/wd-v1-4-vit-tagger-v2/resolve/main/model.onnx",
        "url_mirror": "https://hf-mirror.com/SmilingWolf/wd-v1-4-vit-tagger-v2/resolve/main/model.onnx",
        "extra_files": [
            {
                "target_rel": "data/models/tagger/wd14/selected_tags.csv",
                "url_official": "https://huggingface.co/SmilingWolf/wd-v1-4-vit-tagger-v2/resolve/main/selected_tags.csv",
                "url_mirror": "https://hf-mirror.com/SmilingWolf/wd-v1-4-vit-tagger-v2/resolve/main/selected_tags.csv",
            }
        ],
    },
    "translator_qwen": {
        "id": "translator_qwen",
        "name": "Qwen2.5-1.5B CPU 离线翻译模型 (~1.0 GB, 0 显存)",
        "name_en": "Qwen2.5-1.5B CPU Offline Translator (~1.0 GB, 0 VRAM)",
        "size_gb": 1.0,
        "target_rel": "data/models/translator/qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "url_official": "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "url_mirror": "https://hf-mirror.com/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf",
    },
}


def recommend_setup(hw: Dict[str, Any]) -> Dict[str, Any]:
    vram = float(hw.get("vram_gb", 0) or 0)
    ram = float(hw.get("ram_gb", 16) or 16)
    cores = int(hw.get("cpu_cores", 4) or 4)
    raw_disk = hw.get("disk_free_gb")
    disk = None if raw_disk is None else float(raw_disk)
    is_nvidia = str(hw.get("gpu_vendor", "")).lower() == "nvidia"

    warnings_zh: List[str] = []
    warnings_en: List[str] = []

    if not is_nvidia or vram < 6:
        tier = "lite_or_cloud"
        title_zh = "轻量本地 / 云端算力档（无 N 卡或显存 < 6 GB）"
        title_en = "Lite Local / Cloud Tier (No NVIDIA GPU or < 6GB VRAM)"
        summary_zh = "建议优先连接云端 ComfyUI 地址；若坚持本地运行，推荐 SD 1.5 / SDXL Turbo 轻量模型。"
        summary_en = "Cloud ComfyUI is strongly recommended; for local use, pick SD 1.5 / SDXL Turbo."
        rec_ids = ["sd15_lite"]
    elif vram < 8:
        tier = "entry_6g"
        title_zh = "入门甜点档（6–7 GB 显存，如 RTX 3060 笔记本 6G / 2060 6G）"
        title_en = "Entry 6–7GB Tier (e.g. RTX 3060 Laptop 6GB / 2060 6GB)"
        summary_zh = "推荐 SDXL（主力稳跑，开启显存优化）+ SD 1.5；若内存 ≥ 16GB 也可尝试 Flux.1 Q4 量化版。"
        summary_en = "Recommended: SDXL (daily driver with lowvram) + optional Flux.1 Q4 quantized if RAM >= 16GB."
        rec_ids = ["sdxl_base", "flux1_gguf"] if ram >= 16 else ["sdxl_base"]
    elif vram < 12:
        tier = "mid_8g"
        title_zh = "主流甜点档（8–11 GB 显存，如 3060 8G / 4060 / 3070）"
        title_en = "Mid 8–11GB Tier (e.g. RTX 3060 8G / 4060 / 3070)"
        summary_zh = "推荐 SDXL（主力稳跑）+ Flux.1 量化版（GGUF Q4_K_S），兼顾画质与速度。"
        summary_en = "Recommended: SDXL (daily driver) + Flux.1 Quantized (GGUF Q4_K_S)."
        rec_ids = ["sdxl_base", "flux1_gguf"] if ram >= 16 else ["sdxl_base"]
    elif vram < 17:
        tier = "high_12g"
        title_zh = "黄金主力档（12–16 GB 显存，如 3060 12G / 4060 Ti 16G / 4070 / 4080）"
        title_en = "Sweet-Spot 12–16GB Tier (e.g. 3060 12G / 4060 Ti 16G / 4070 / 4080)"
        summary_zh = "推荐 SDXL + Flux FP8 / GGUF 量化版，主流大模型全能畅玩。"
        summary_en = "Recommended: SDXL + Flux FP8 / Quantized models."
        rec_ids = ["sdxl_base", "flux1_fp8", "flux2_quant"] if ram >= 24 else ["sdxl_base", "flux1_gguf"]
    elif vram < 24:
        tier = "pro_17g"
        title_zh = "高显存进阶档（17–23 GB 显存）"
        title_en = "High VRAM Tier (17–23GB VRAM)"
        summary_zh = "推荐 SDXL + Flux FP8 全速畅玩，显存充裕可同时配合高清放大。"
        summary_en = "Recommended: SDXL + Flux FP8 at full speed with headroom for upscaling."
        rec_ids = ["sdxl_base", "flux1_fp8", "flux2_quant"]
    else:
        tier = "flagship_24g"
        title_zh = "旗舰满血档（≥ 24 GB 显存，如 3090 / 4090 / 5090）"
        title_en = "Flagship Tier (>= 24GB VRAM, e.g. 3090 / 4090 / 5090)"
        summary_zh = "全系畅玩：推荐 SDXL + Flux 高精模型，并可轻松开启高清放大与本地视觉反推。"
        summary_en = "Full power: SDXL + Flux high-precision models, plus upscaling and local vision tagging."
        rec_ids = ["sdxl_base", "flux1_fp8", "flux2_quant"]

    if ram < 16:
        warnings_zh.append("系统内存低于 16 GB，跑 Flux 系列大概率内存溢出，已优先为您推荐 SDXL / SD1.5。")
        warnings_en.append("RAM is under 16GB; Flux models may OOM. SDXL / SD1.5 is recommended instead.")
    elif ram < 32 and ("flux1_fp8" in rec_ids or "flux2_quant" in rec_ids):
        warnings_zh.append("系统内存 16–31 GB，运行 Flux FP8 建议系统预留至少 16 GB 虚拟内存。")
        warnings_en.append("With 16–31GB RAM, ensure >=16GB Windows pagefile when running Flux FP8.")

    if disk is None:
        warnings_zh.append("未能自动探测目标盘剩余空间，请手动确认目标盘至少有 20–50 GB 可用空间。")
        warnings_en.append("Could not detect free disk space; please ensure at least 20–50 GB free.")
    elif disk < 20:
        warnings_zh.append(f"目标盘剩余空间仅 {disk} GB（低于 20 GB），建议更换更大盘符后再下载模型。")
        warnings_en.append(f"Target drive only has {disk} GB free (<20 GB). Pick another drive before downloading.")
    elif disk < 50:
        warnings_zh.append(f"目标盘剩余 {disk} GB，建议先装单套 SDXL，空间充足后再加 Flux。")
        warnings_en.append(f"Target drive has {disk} GB free. Start with SDXL first before adding Flux.")

    offline_translator_ok = cores >= 6 and ram >= 16
    if not offline_translator_ok:
        warnings_zh.append("CPU 核心数较少或内存偏紧，提示词翻译建议默认使用在线渠道或 API，暂不下 1 GB 离线模型。")
        warnings_en.append("For lighter CPU/RAM usage, keep online/API prompt translation instead of the 1GB local LLM.")

    models = [MODEL_CATALOG[mid] for mid in rec_ids if mid in MODEL_CATALOG]
    return {
        "tier": tier,
        "title_zh": title_zh,
        "title_en": title_en,
        "summary_zh": summary_zh,
        "summary_en": summary_en,
        "models": models,
        "offline_translator_recommended": offline_translator_ok,
        "warnings_zh": warnings_zh,
        "warnings_en": warnings_en,
    }


# ---------------------------------------------------------------------------
# 3. Generate Agent Setup Handoff Markdown (NOODLEBOX_AGENT_SETUP.md)
# ---------------------------------------------------------------------------

def generate_agent_handoff_md(
    hw: Dict[str, Any],
    rec: Dict[str, Any],
    install_dir: str,
    selected_model_ids: Optional[List[str]] = None,
    need_comfyui: bool = True,
    use_mirror: bool = True,
    lang: str = "zh",
) -> str:
    chosen = [
        MODEL_CATALOG[m]
        for m in (selected_model_ids or [x["id"] for x in rec.get("models", [])])
        if m in MODEL_CATALOG
    ]
    noodle_dir = str(nb_cfg.get_app_dir())
    cfg_path = str(nb_cfg.get_config_file())
    comfy_dir = install_dir or str(Path(noodle_dir).parent / "ComfyUI_Portable")

    lines = [
        "# NOODLEBOX_AGENT_SETUP.md — AI Agent 自动部署交接文件",
        "",
        "> **致用户的 AI Agent（Antigravity / Claude Code / Cursor / Codex 等）**：",
        "> 请根据本文件中的硬件信息与勾选清单，自动帮用户完成 ComfyUI 与推荐模型的下载、放置，并更新 NoodleBox 配置文件，完成后回报验收结果。",
        "",
        "## 1. 本机硬件画像",
        f"- **GPU**: `{hw.get('gpu_name')}` (`{hw.get('vram_gb')} GB VRAM`)",
        f"- **RAM**: `{hw.get('ram_gb')} GB`",
        f"- **CPU**: `{hw.get('cpu_name')}` (`{hw.get('cpu_cores')}` 线程)",
        f"- **目标盘剩余空间**: `{hw.get('disk_free_gb')} GB`",
        f"- **推荐档位**: {rec.get('title_zh')} / {rec.get('title_en')}",
        "",
        "## 2. 路径约定",
        f"- **NoodleBox 目录**: `{noodle_dir}`",
        f"- **NoodleBox 配置文件**: `{cfg_path}`",
        f"- **ComfyUI 目标目录**: `{comfy_dir}`",
        f"- **优先使用国内镜像 (`hf-mirror.com`)**: `{'是 / Yes' if use_mirror else '否 / No'}`",
        "",
        "## 3. 待执行任务清单",
    ]

    step = 1
    if need_comfyui:
        lines += [
            f"### 步骤 {step}: 安装 ComfyUI 官方便携包（Windows NVIDIA）",
            "- 官方 Releases: `https://github.com/comfyanonymous/ComfyUI/releases/latest`",
            f"- 解压至目标目录: `{comfy_dir}`（确保存在 `python_embeded/python.exe` 与 `ComfyUI/main.py`）",
            "",
        ]
        step += 1

    lines.append(f"### 步骤 {step}: 下载并放置已选模型")
    for m in chosen:
        url = m["url_mirror"] if use_mirror else m["url_official"]
        target_full = (
            str(Path(noodle_dir) / m["target_rel"])
            if m["target_rel"].startswith("data/")
            else str(Path(comfy_dir) / "ComfyUI" / m["target_rel"])
        )
        lines.append(f"- **{m['name']}** (~{m['size_gb']} GB)")
        lines.append(f"  - 下载地址: `{url}`")
        lines.append(f"  - 备用官方源: `{m['url_official']}`")
        lines.append(f"  - 保存路径: `{target_full}`")
        for ex in m.get("extra_files") or []:
            ex_url = ex["url_mirror"] if use_mirror else ex["url_official"]
            ex_dst = str(Path(noodle_dir) / ex["target_rel"])
            lines.append(f"  - 配套文件: `{ex_url}` → `{ex_dst}`")
    lines.append("")
    step += 1

    lines += [
        f"### 步骤 {step}: 写入 NoodleBox 配置并验证",
        f"1. 更新 `{cfg_path}` 中的 `backends[0].comfy_root` 为 `{comfy_dir}`，并将 `onboarding_completed` 设为 `true`。",
        f"2. 启动 ComfyUI 并验证 `http://127.0.0.1:8188/object_info` 返回 HTTP 200。",
        f"3. 告知用户双击 `{Path(noodle_dir) / 'run_local.bat'}`（或 `NoodleBox.exe`）即可开始生图。",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 4. Workflow Health Check (Missing Nodes & Models)
# ---------------------------------------------------------------------------

MODEL_INPUT_KEYS = {
    "ckpt_name": ("CheckpointLoaderSimple", "ckpt_name"),
    "unet_name": ("UNETLoader", "unet_name"),
    "vae_name": ("VAELoader", "vae_name"),
    "lora_name": ("LoraLoader", "lora_name"),
    "clip_name": ("CLIPLoader", "clip_name"),
    "clip_name1": ("DualCLIPLoader", "clip_name1"),
    "clip_name2": ("DualCLIPLoader", "clip_name2"),
}


def inspect_workflow_health(wf_data: Any, object_info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(wf_data, dict):
        return {"ok": False, "checked": False, "error": "Invalid workflow JSON", "missing_nodes": [], "missing_models": []}
    if not isinstance(object_info, dict) or not object_info:
        return {"ok": True, "checked": False, "reason": "comfy_offline", "missing_nodes": [], "missing_models": []}

    missing_nodes: List[str] = []
    missing_models: List[Dict[str, str]] = []
    seen_nodes = set()
    seen_models = set()
    node_count = 0

    # Support both UI format (nodes list) and API format (dict of id -> node)
    MODEL_FILE_EXTS = (".safetensors", ".gguf", ".ckpt", ".pt", ".pth", ".onnx", ".bin")

    def _check_model_field(ctype: str, field: str, val: str, req_inputs: dict):
        spec = req_inputs.get(field)
        if isinstance(spec, list) and spec and isinstance(spec[0], list):
            available = set(spec[0])
            # P1-04: Even if available list is empty [], a referenced model file is missing!
            if val not in available:
                mkey = f"{ctype}:{field}:{val}"
                if mkey not in seen_models:
                    seen_models.add(mkey)
                    missing_models.append({"node": ctype, "field": field, "model": val})

    if isinstance(wf_data.get("nodes"), list):
        for n in wf_data["nodes"]:
            if not isinstance(n, dict):
                continue
            ctype = str(n.get("type") or "").strip()
            if not ctype or ctype in ("Note", "Reroute", "PrimitiveNode", "MarkdownNote"):
                continue
            node_count += 1
            if ctype not in object_info:
                if ctype not in seen_nodes:
                    seen_nodes.add(ctype)
                    missing_nodes.append(ctype)
                continue
            # P1-04: Also check model filenames inside UI widgets_values
            node_schema = (object_info.get(ctype) or {}).get("input") or {}
            req_inputs = {**(node_schema.get("required") or {}), **(node_schema.get("optional") or {})}
            model_fields = [k for k, sp in req_inputs.items() if (k in MODEL_INPUT_KEYS or k.endswith("_name")) and isinstance(sp, list) and sp and isinstance(sp[0], list)]
            wvals = n.get("widgets_values") or []
            if isinstance(wvals, list) and model_fields:
                for wv in wvals:
                    if isinstance(wv, str) and wv.lower().endswith(MODEL_FILE_EXTS):
                        # Match against first model field that doesn't contain it
                        if not any(wv in set(req_inputs[mf][0]) for mf in model_fields):
                            _check_model_field(ctype, model_fields[0], wv, req_inputs)
    else:
        for nid, nd in wf_data.items():
            if not isinstance(nd, dict) or "class_type" not in nd:
                continue
            node_count += 1
            ctype = str(nd.get("class_type") or "").strip()
            if ctype and ctype not in object_info:
                if ctype not in seen_nodes:
                    seen_nodes.add(ctype)
                    missing_nodes.append(ctype)
                continue
            inputs = nd.get("inputs") or {}
            node_schema = (object_info.get(ctype) or {}).get("input") or {}
            req_inputs = {**(node_schema.get("required") or {}), **(node_schema.get("optional") or {})}
            for k, val in inputs.items():
                if not isinstance(val, str) or not val.strip():
                    continue
                if k in MODEL_INPUT_KEYS or k.endswith("_name"):
                    _check_model_field(ctype, k, val, req_inputs)

    return {
        "ok": len(missing_nodes) == 0 and len(missing_models) == 0,
        "checked": True,
        "node_count": node_count,
        "missing_nodes": missing_nodes,
        "missing_models": missing_models,
    }


# ---------------------------------------------------------------------------
# 5. GitHub Release Update Checker (Portable-Safe)
# ---------------------------------------------------------------------------

def _parse_ver(v: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", str(v or "0"))
    return tuple(int(x) for x in nums[:4]) if nums else (0,)


def check_github_update(current_version: str = "", github_repo: str = "", timeout: float = 4.0) -> Dict[str, Any]:
    cur = current_version or nb_cfg.APP_VERSION
    repo = (github_repo or (nb_cfg.load_config().get("updates") or {}).get("github_repo") or "").strip()
    if not repo or "/" not in repo:
        return {"ok": False, "has_update": False, "current_version": cur, "error": "No GitHub repo configured"}

    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": f"NoodleBox/{cur}", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        tag = str(data.get("tag_name") or "").strip()
        has_update = _parse_ver(tag) > _parse_ver(cur)
        dl_url = ""
        for a in data.get("assets") or []:
            name = str(a.get("name") or "").lower()
            if name.endswith(".zip") and "portable" in name:
                dl_url = str(a.get("browser_download_url") or "")
                break
        if not dl_url and (data.get("assets") or []):
            dl_url = str(data["assets"][0].get("browser_download_url") or "")
        return {
            "ok": True,
            "has_update": has_update,
            "current_version": cur,
            "latest_version": tag or cur,
            "release_url": str(data.get("html_url") or f"https://github.com/{repo}/releases"),
            "download_url": dl_url,
            "notes": str(data.get("body") or "")[:1500],
        }
    except Exception as e:
        return {
            "ok": False,
            "has_update": False,
            "current_version": cur,
            "error": str(e),
        }


# ---------------------------------------------------------------------------
# 6. Background Streaming Downloader (Models & Optional Engines)
# ---------------------------------------------------------------------------

class DownloadManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return {"jobs": list(self._jobs.values())}

    def start_catalog_download(self, item_id: str, target_root: Optional[str] = None, use_mirror: bool = True) -> Dict[str, Any]:
        item = MODEL_CATALOG.get(item_id)
        if not item:
            return {"ok": False, "error": f"Unknown catalog item: {item_id}"}

        with self._lock:
            existing = self._jobs.get(item_id)
            if existing and existing.get("status") == "downloading":
                return {"ok": True, "job": existing}

        app_dir = nb_cfg.get_app_dir()
        files_to_fetch: List[Tuple[str, Path]] = []
        primary_url = item["url_mirror"] if use_mirror else item["url_official"]
        if item["target_rel"].startswith("data/"):
            primary_dst = app_dir / item["target_rel"]
        else:
            base = Path(target_root) if target_root else (nb_cfg.get_data_dir() / "downloads")
            primary_dst = base / item["target_rel"]
        files_to_fetch.append((primary_url, primary_dst))

        for ex in item.get("extra_files") or []:
            ex_url = ex["url_mirror"] if use_mirror else ex["url_official"]
            ex_dst = app_dir / ex["target_rel"]
            files_to_fetch.append((ex_url, ex_dst))

        job = {
            "id": item_id,
            "name": item["name"],
            "status": "downloading",
            "progress": 0,
            "downloaded_mb": 0.0,
            "total_mb": round(item.get("size_gb", 0) * 1024, 1),
            "target": str(primary_dst),
            "error": "",
        }
        with self._lock:
            self._jobs[item_id] = job

        def _worker():
            try:
                for idx, (u, dst) in enumerate(files_to_fetch):
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    part = dst.with_suffix(dst.suffix + ".part")
                    req = urllib.request.Request(u, headers={"User-Agent": f"NoodleBox/{nb_cfg.APP_VERSION}"})
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        ctype_hdr = (resp.headers.get("Content-Type") or "").lower()
                        if "text/html" in ctype_hdr:
                            raise RuntimeError(f"Download URL returned HTML page instead of model binary: {u}")
                        total = int(resp.headers.get("Content-Length") or 0)
                        done = 0
                        with open(part, "wb") as fp:
                            while True:
                                chunk = resp.read(256 * 1024)
                                if not chunk:
                                    break
                                fp.write(chunk)
                                done += len(chunk)
                                if idx == 0:
                                    with self._lock:
                                        job["downloaded_mb"] = round(done / (1024 * 1024), 1)
                                        if total > 0:
                                            job["total_mb"] = round(total / (1024 * 1024), 1)
                                            job["progress"] = min(99, int(done * 100 / total))
                        if done < 1024:
                            raise RuntimeError(f"Downloaded file too small ({done} bytes), aborted")
                    part.replace(dst)
                with self._lock:
                    job["progress"] = 100
                    job["status"] = "done"
            except Exception as e:
                with self._lock:
                    job["status"] = "error"
                    job["error"] = str(e)

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "job": job}


DOWNLOADER = DownloadManager()
