"""Dual-engine 100%-offline, zero-GPU-VRAM image-to-prompt reverse tagger.

Engines:
  1. Qwen2.5-VL-3B-Instruct (GGUF Q4_K_M + Q8_0 mmproj) via local CPU llama-server.exe
     - Best for photorealistic natural-language prompts (camera, lighting, face, hair,
       expression, pose, clothing/footwear/stockings textures, background).
     - Lazy on-demand startup on 127.0.0.1:18200 with 5-minute idle auto-unload so it
       uses 0 MB RAM when idle and 0 MB GPU VRAM at all times.
  2. WD14-SwinV2-Tagger v3 (ONNX Runtime CPU)
     - Ultra-fast (~0.3-0.6s) Danbooru-style comma-separated English tag extraction.
     - 0 MB GPU VRAM, ~450 MB RAM on demand.
  3. Dual-Engine Combo ('combo')
     - Runs WD14 ONNX first for high-precision fine details, then Qwen2.5-VL-3B for
       photorealistic photography prose & structure, merging cleanly without duplicates.
"""

from __future__ import annotations

import atexit
import base64
import csv
import io
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

import noodlebox_config as nb_cfg

MODELS_TAGGER_ROOT = nb_cfg.get_tagger_models_dir()
QWEN_VL_DIR = MODELS_TAGGER_ROOT / "qwen25_vl_3b"
QWEN_VL_GGUF = "Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf"
QWEN_VL_MMPROJ = "mmproj-Qwen2.5-VL-3B-Instruct-Q8_0.gguf"
WD14_DIR = (MODELS_TAGGER_ROOT / "wd14") if (MODELS_TAGGER_ROOT / "wd14" / "model.onnx").is_file() else (MODELS_TAGGER_ROOT / "wd14_swinv2_v3")
WD14_ONNX = WD14_DIR / "model.onnx"
WD14_CSV = WD14_DIR / "selected_tags.csv"

LLAMA_DIR = nb_cfg.get_translator_models_dir() / "llama_cpu"
VISION_HOST = "127.0.0.1"
VISION_PORT = 18200
VISION_URL = f"http://{VISION_HOST}:{VISION_PORT}"
VISION_IDLE_TIMEOUT_SEC = 300.0  # Auto-unload after 5 min idle to free ~2.5 GB RAM

_VISION_LOCK = threading.Lock()
_VISION_PROC: Optional[subprocess.Popen] = None
_VISION_LAST_USED = 0.0
_IDLE_WATCHER_STARTED = False

_WD14_LOCK = threading.Lock()
_WD14_SESSION = None
_WD14_TAGS: Optional[Tuple[List[str], List[int], List[int]]] = None  # (names, general_idx, char_idx)
_WD14_SOURCE_KEY: Optional[Tuple[str, int, str, int]] = None

_KAOMOJI = {
    "0_0", "(o)_(o)", "+_+", "+_-", "._.", "<o>_<o>", "<|>_<|>", "=_=", ">_<",
    "3_3", "6_9", ">_o", "@_@", "^_^", "o_o", "u_u", "x_x", "|_|", "||_||",
}


def _find_llama_server_exe() -> Optional[Path]:
    if not LLAMA_DIR.exists():
        return None
    direct = LLAMA_DIR / "llama-server.exe"
    if direct.exists():
        return direct
    for p in LLAMA_DIR.rglob("llama-server.exe"):
        return p
    return None


def _vision_health_ok(timeout: float = 0.6) -> bool:
    try:
        req = urllib.request.Request(f"{VISION_URL}/health", method="GET")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=timeout) as r:
            if r.status == 200:
                data = json.loads(r.read().decode("utf-8", errors="ignore"))
                return str(data.get("status", "")).lower() in ("ok", "ready")
    except Exception:
        pass
    return False


def _start_idle_watcher() -> None:
    global _IDLE_WATCHER_STARTED
    if _IDLE_WATCHER_STARTED:
        return
    _IDLE_WATCHER_STARTED = True

    def _loop():
        while True:
            time.sleep(30.0)
            with _VISION_LOCK:
                proc = _VISION_PROC
                last_used = _VISION_LAST_USED
            if proc is not None and proc.poll() is None and last_used > 0:
                if (time.monotonic() - last_used) >= VISION_IDLE_TIMEOUT_SEC:
                    stop_vision_llm()

    threading.Thread(target=_loop, name="VisionIdleWatcher", daemon=True).start()


def _ensure_vision_llm(wait_ready_sec: float = 25.0) -> bool:
    """Start local CPU Qwen2.5-VL-3B llama-server on demand (0 MB GPU VRAM)."""
    global _VISION_PROC, _VISION_LAST_USED
    _VISION_LAST_USED = time.monotonic()
    if _vision_health_ok(timeout=0.35):
        return True

    exe = _find_llama_server_exe()
    if not exe:
        return False
    if not (QWEN_VL_DIR / QWEN_VL_GGUF).exists() or not (QWEN_VL_DIR / QWEN_VL_MMPROJ).exists():
        return False

    with _VISION_LOCK:
        if _vision_health_ok(timeout=0.35):
            _VISION_LAST_USED = time.monotonic()
            return True

        need_spawn = _VISION_PROC is None or (_VISION_PROC.poll() is not None)
        if need_spawn:
            cpu_count = os.cpu_count() or 8
            threads = max(4, min(12, cpu_count // 2 + 2))
            cmd = [
                str(exe),
                "-m", QWEN_VL_GGUF,
                "--mmproj", QWEN_VL_MMPROJ,
                "--host", VISION_HOST,
                "--port", str(VISION_PORT),
                "-ngl", "0",          # Strict CPU-only: 0 MB GPU VRAM
                "-t", str(threads),
                "-tb", str(threads),
                "-c", "4096",
                "-np", "1",
                "--log-disable",
            ]
            creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
            try:
                _VISION_PROC = subprocess.Popen(
                    cmd,
                    cwd=str(QWEN_VL_DIR),  # Pure ASCII relative filenames avoid Windows Unicode fopen issues
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags,
                )
                _start_idle_watcher()
            except Exception:
                return False

    deadline = time.monotonic() + wait_ready_sec
    while time.monotonic() < deadline:
        if _vision_health_ok(timeout=0.45):
            _VISION_LAST_USED = time.monotonic()
            return True
        if _VISION_PROC is not None and _VISION_PROC.poll() is not None:
            return False
        time.sleep(0.2)
    return _vision_health_ok(timeout=0.45)


def stop_vision_llm() -> None:
    global _VISION_PROC
    with _VISION_LOCK:
        proc = _VISION_PROC
        _VISION_PROC = None
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=2.5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


atexit.register(stop_vision_llm)


def get_status() -> dict:
    root = nb_cfg.get_tagger_models_dir()
    qwen_dir = root / "qwen25_vl_3b"
    qwen_installed = (
        bool(_find_llama_server_exe())
        and (qwen_dir / QWEN_VL_GGUF).exists()
        and (qwen_dir / QWEN_VL_MMPROJ).exists()
    )
    wd14_onnx, wd14_csv = _resolve_wd14_paths()
    wd14_installed = wd14_onnx.exists() and wd14_csv.exists()
    cur_key = None
    if wd14_installed:
        try:
            cur_key = (
                str(wd14_onnx.resolve()),
                wd14_onnx.stat().st_mtime_ns,
                str(wd14_csv.resolve()),
                wd14_csv.stat().st_mtime_ns,
            )
        except Exception:
            cur_key = None
    return {
        "qwen_vl_installed": qwen_installed,
        "qwen_vl_running": _vision_health_ok(timeout=0.2) if qwen_installed else False,
        "wd14_installed": wd14_installed,
        "wd14_loaded": bool(_WD14_SESSION is not None and cur_key is not None and _WD14_SOURCE_KEY == cur_key),
    }


def _ensure_wd14():
    global _WD14_SESSION, _WD14_TAGS, _WD14_SOURCE_KEY
    wd14_onnx, wd14_csv = _resolve_wd14_paths()
    if not wd14_onnx.exists() or not wd14_csv.exists():
        raise RuntimeError("WD14-Tagger 模型文件未安装")

    src_key = (
        str(wd14_onnx.resolve()),
        wd14_onnx.stat().st_mtime_ns,
        str(wd14_csv.resolve()),
        wd14_csv.stat().st_mtime_ns,
    )
    if _WD14_SESSION is not None and _WD14_TAGS is not None and _WD14_SOURCE_KEY == src_key:
        return _WD14_SESSION, _WD14_TAGS

    with _WD14_LOCK:
        if _WD14_SESSION is not None and _WD14_TAGS is not None and _WD14_SOURCE_KEY == src_key:
            return _WD14_SESSION, _WD14_TAGS

        import onnxruntime as ort

        opts = ort.SessionOptions()
        cpu_count = os.cpu_count() or 8
        opts.intra_op_num_threads = max(4, min(8, cpu_count // 2))
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        # Load from bytes so non-ASCII Windows paths never fail
        sess = ort.InferenceSession(
            wd14_onnx.read_bytes(),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )

        names: List[str] = []
        general_idx: List[int] = []
        char_idx: List[int] = []
        with wd14_csv.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader):
                raw_name = (row.get("name") or "").strip()
                clean_name = raw_name if raw_name in _KAOMOJI else raw_name.replace("_", " ")
                names.append(clean_name)
                cat = int(row.get("category") or 0)
                if cat == 0:
                    general_idx.append(idx)
                elif cat == 4:
                    char_idx.append(idx)

        _WD14_SESSION = sess
        _WD14_TAGS = (names, general_idx, char_idx)
        _WD14_SOURCE_KEY = src_key
        return _WD14_SESSION, _WD14_TAGS


def _preprocess_wd14(img: Image.Image, target_size: int = 448) -> np.ndarray:
    # Composite transparency onto white background
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        canvas = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        canvas.alpha_composite(rgba)
        rgb = canvas.convert("RGB")
    else:
        rgb = img.convert("RGB")

    # Pad to square with white
    w, h = rgb.size
    side = max(w, h)
    padded = Image.new("RGB", (side, side), (255, 255, 255))
    padded.paste(rgb, ((side - w) // 2, (side - h) // 2))

    if side != target_size:
        padded = padded.resize((target_size, target_size), Image.Resampling.BICUBIC)

    arr = np.asarray(padded, dtype=np.float32)
    # WD14 ONNX expects BGR in [0, 255]
    arr = arr[:, :, ::-1]
    return np.expand_dims(arr, axis=0)


def tag_image_wd14(img_bytes: bytes, threshold: float = 0.35, max_tags: int = 40) -> dict:
    t0 = time.perf_counter()
    sess, (names, general_idx, char_idx) = _ensure_wd14()
    img = Image.open(io.BytesIO(img_bytes))
    inp_meta = sess.get_inputs()[0]
    target_size = int(inp_meta.shape[1]) if (len(inp_meta.shape) >= 2 and isinstance(inp_meta.shape[1], int)) else 448
    arr = _preprocess_wd14(img, target_size=target_size)

    probs = sess.run(None, {inp_meta.name: arr})[0][0]

    scored: List[Tuple[str, float]] = []
    for idx in char_idx:
        p = float(probs[idx])
        if p >= 0.85:
            scored.append((names[idx], p))
    for idx in general_idx:
        p = float(probs[idx])
        if p >= threshold:
            scored.append((names[idx], p))

    scored.sort(key=lambda x: x[1], reverse=True)
    top = scored[:max_tags]
    tags_str = ", ".join(t for t, _ in top)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "english": tags_str,
        "tags": [{"tag": t, "score": round(s, 3)} for t, s in top[:25]],
        "engine": "wd14_v3",
        "elapsed_ms": elapsed_ms,
    }


def _encode_image_for_vl(img_bytes: bytes, max_side: int = 560) -> str:
    img = Image.open(io.BytesIO(img_bytes))
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        canvas = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        canvas.alpha_composite(rgba)
        rgb = canvas.convert("RGB")
    else:
        rgb = img.convert("RGB")

    w, h = rgb.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        rgb = rgb.resize((max(32, int(w * scale)), max(32, int(h * scale))), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=88)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _clean_caption_output(text: str) -> str:
    s = (text or "").strip()
    # Strip markdown fences or common assistant preambles
    s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    s = re.sub(
        r"^(?:Here(?:'s| is)\s+(?:a\s+|the\s+)?(?:detailed\s+)?(?:English\s+)?(?:AI\s+)?(?:image\s+)?prompt[^:]*:\s*|Prompt:\s*)",
        "",
        s,
        flags=re.IGNORECASE,
    )
    s = s.strip().strip('"').strip("'").strip()
    s = re.sub(r"\s+", " ", s)
    return s


def caption_image_qwen_vl(img_bytes: bytes, hint_tags: str = "", detail_level: str = "detailed") -> dict:
    global _VISION_LAST_USED
    t0 = time.perf_counter()
    if not _ensure_vision_llm(wait_ready_sec=28.0):
        raise RuntimeError("本地 Qwen2.5-VL-3B 视觉引擎未就绪，请检查模型文件")

    is_detailed = (detail_level or "detailed").strip().lower() != "standard"
    max_side = 640 if is_detailed else 448
    max_tokens = 520 if is_detailed else 260
    data_url = _encode_image_for_vl(img_bytes, max_side=max_side)

    if is_detailed:
        sys_msg = (
            "You are an expert photorealistic AI image-generation prompt writer (Flux / SDXL). "
            "Write a thorough, richly detailed English image-generation prompt describing ONLY what is actually visible inside the frame, "
            "with maximum precision on visible physical appearance and exact limb/body pose.\n"
            "STRICT ANTI-HALLUCINATION RULE: If a body part (such as face, hair, torso, legs, or feet) is out of frame, hidden, or not visible, "
            "DO NOT mention, guess, or invent it.\n"
            "For EVERY element that IS visibly present in the image, describe it concretely and exhaustively:\n"
            "1. Camera framing, perspective, and exact camera angle (close-up, medium, full-body, low-angle, high-angle, eye-level).\n"
            "2. Visible physical appearance: gender, apparent age/ethnicity, body build and curves (if body is visible), skin tone, natural skin texture, "
            "visible tattoos/freckles/blush/body hair; if face is visible, describe face shape, eye shape, gaze direction, expression, and makeup; "
            "if hair is visible, describe exact length, texture, bangs/parting, hair color, and any dark root regrowth.\n"
            "3. Visible body posture and exact limb mechanics (never be vague): overall posture (standing, sitting, deep wide-legged squat, lying down, leaning, arching), "
            "torso orientation, head tilt; exact positions of visible shoulders, upper arms, elbows, wrists, hands, and finger gestures "
            "(what each hand touches, holds, supports, or forms); exact positions of visible hips, thighs, knees (spread angle, bent or straight), "
            "calves, ankles, feet, and toes (planted, raised, pointed, crossed).\n"
            "4. Visible clothing, legwear, and footwear (or state clearly if nude/partially clothed): exact cut, color, pattern, fabric, drape; "
            "stocking/sock color, sheerness, and exact top height; shoe color, material (glossy patent leather, suede, matte), toe shape, heel height/thickness, and thin single-sole vs platform sole.\n"
            "5. Visible environment, surfaces, props, lighting direction/softness, depth of field, and realistic photography look.\n"
            "Output ONLY one fluent English prompt paragraph. No markdown, no bullet points, no headings, no intro text, and no invented off-frame body parts."
        )
        user_text = (
            "Write an ultra-detailed photorealistic English prompt for ONLY what is visibly shown in this image, "
            "giving thorough precision to visible physical appearance and exact limb, hand, finger, torso, leg, and foot positions."
        )
    else:
        sys_msg = (
            "You are a professional photography prompt writer for Flux and Stable Diffusion XL. "
            "Write one crisp English image-generation prompt faithfully describing the image: "
            "camera framing and angle, subject's appearance (gender, face, expression, hair color/roots), "
            "exact pose and hand gestures, clothing, stockings/legwear, exact footwear (color, material like patent leather/suede, "
            "toe shape, stiletto vs block heel, thin single-sole vs platform sole), background, lighting, and photorealistic camera look. "
            "Output ONLY the English prompt in one clean paragraph. No preamble, no markdown, no bullet points, no meta phrases."
        )
        user_text = "Write a precise photorealistic English AI image-generation prompt for this image."

    if hint_tags:
        user_text += (
            f" Use these detected visual tags as a checklist to avoid missing fine details "
            f"(only include details actually visible in the image): {hint_tags}"
        )

    payload = {
        "model": QWEN_VL_GGUF,
        "messages": [
            {"role": "system", "content": sys_msg},
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": data_url}},
                    {"type": "text", "text": user_text},
                ],
            },
        ],
        "temperature": 0.2,
        "top_p": 0.9,
        "max_tokens": max_tokens,
        "stream": False,
    }

    req = urllib.request.Request(
        f"{VISION_URL}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=140.0) as r:
        resp = json.loads(r.read().decode("utf-8"))
    _VISION_LAST_USED = time.monotonic()

    raw = (((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    clean = _clean_caption_output(raw)
    if not clean:
        raise RuntimeError("视觉模型返回空结果")

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "english": clean,
        "engine": "qwen25_vl_3b",
        "elapsed_ms": elapsed_ms,
    }


def analyze_image(
    img_bytes: bytes,
    mode: str = "qwen_vl",
    threshold: float = 0.35,
    with_chinese: bool = True,
    detail_level: str = "detailed",
) -> dict:
    """Analyze image using chosen offline mode: 'qwen_vl' | 'wd14' | 'combo'."""
    t0 = time.perf_counter()
    mode = (mode or "qwen_vl").strip().lower()
    if mode not in ("qwen_vl", "wd14", "combo"):
        mode = "qwen_vl"
    detail_level = (detail_level or "detailed").strip().lower()
    if detail_level not in ("detailed", "standard"):
        detail_level = "detailed"

    wd14_tags = ""
    wd14_items = []

    if mode == "wd14":
        r = tag_image_wd14(img_bytes, threshold=threshold, max_tags=55 if detail_level == "detailed" else 35)
        english = r["english"]
        wd14_tags = english
        wd14_items = r["tags"]
        engine = "wd14_v3"
    elif mode == "qwen_vl":
        r = caption_image_qwen_vl(img_bytes, detail_level=detail_level)
        english = r["english"]
        engine = "qwen25_vl_3b"
    else:
        # Dual-engine combo: fast WD14 ONNX extracts fine visual tags -> guides Qwen2.5-VL-3B
        r_wd = tag_image_wd14(img_bytes, threshold=min(threshold, 0.30) if detail_level == "detailed" else threshold, max_tags=36)
        wd14_tags = r_wd["english"]
        wd14_items = r_wd["tags"]
        r_vl = caption_image_qwen_vl(img_bytes, hint_tags=wd14_tags, detail_level=detail_level)
        english = r_vl["english"]
        engine = "combo_qwen_wd14"

    chinese = ""
    segments = []
    if with_chinese and english:
        try:
            import prompt_translator as _pt
            tr = _pt.translate_prompt_local(english, back_translate=True)
            chinese = tr.get("back_text") or ""
            segments = tr.get("segments") or []
        except Exception:
            chinese = ""
            segments = []

    return {
        "ok": True,
        "mode": mode,
        "engine": engine,
        "english": english,
        "chinese": chinese,
        "segments": segments,
        "wd14_tags": wd14_tags,
        "wd14_items": wd14_items,
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
    }


def _resolve_wd14_paths() -> Tuple[Path, Path]:
    root = nb_cfg.get_tagger_models_dir()
    for sub in ("wd14", "wd14_swinv2_v3"):
        onnx_p = root / sub / "model.onnx"
        csv_p = root / sub / "selected_tags.csv"
        if onnx_p.is_file() and csv_p.is_file():
            return onnx_p, csv_p
    return root / "wd14" / "model.onnx", root / "wd14" / "selected_tags.csv"


def is_any_engine_ready() -> Dict[str, Any]:
    """Check whether WD14 (with CSV + onnxruntime), local Qwen-VL (with mmproj), or Vision API is configured/installed."""
    import importlib.util
    root = nb_cfg.get_tagger_models_dir()
    ort_ok = importlib.util.find_spec("onnxruntime") is not None
    wd14_onnx, wd14_csv = _resolve_wd14_paths()
    wd14_ok = ort_ok and wd14_onnx.is_file() and wd14_csv.is_file()
    qwen_dir = root / "qwen25_vl_3b"
    qwen_ok = (qwen_dir / QWEN_VL_GGUF).is_file() and (qwen_dir / QWEN_VL_MMPROJ).is_file() and _find_llama_server_exe() is not None
    tcfg = nb_cfg.load_config().get("tagger") or {}
    api_ok = bool((tcfg.get("vision_api_url") or "").strip())
    return {
        "ready": wd14_ok or qwen_ok or api_ok,
        "wd14_ready": wd14_ok,
        "qwen_vl_ready": qwen_ok,
        "vision_api_ready": api_ok,
        "onnxruntime_installed": ort_ok,
        "models_dir": str(root),
    }


def caption_image_vision_api(img_bytes: bytes, detail_level: str = "detailed") -> dict:
    """Use OpenAI-compatible Vision API (Gemini / SiliconFlow / GPT-4o / Ollama) for image tagging."""
    t0 = time.perf_counter()
    full_cfg = nb_cfg.load_config()
    tcfg = full_cfg.get("tagger") or {}
    base = (tcfg.get("vision_api_url") or "").strip().rstrip("/")
    api_key, unreadable = nb_cfg.get_usable_secret(full_cfg, "tagger", "vision_api_key")
    model = (tcfg.get("vision_api_model") or "gpt-4o-mini").strip()
    if unreadable:
        raise RuntimeError("视觉 API 密钥在当前系统无法解密，请在设置中重新填写")
    if not base:
        raise RuntimeError("Vision API URL not configured")

    b64 = base64.b64encode(img_bytes).decode("ascii")
    endpoint = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
    prompt = (
        "Describe this image as a clean, detailed English AI image generation prompt "
        "(subject, composition, lighting, style, quality). Output ONLY the prompt."
        if detail_level == "detailed"
        else "Describe this image as concise English AI image tags separated by commas. Output ONLY the tags."
    )
    payload = json.dumps({
        "model": model,
        "temperature": 0.2,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }],
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(endpoint, data=payload, headers=headers)
    with urllib.request.urlopen(req, timeout=30.0) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    english = str((((data.get("choices") or [{}])[0].get("message") or {}).get("content")) or "").strip()
    return {
        "ok": True,
        "mode": "vision_api",
        "engine": f"vision_api:{model}",
        "english": english,
        "chinese": "",
        "segments": [],
        "wd14_tags": "",
        "wd14_items": [],
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
    }
