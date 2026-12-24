import asyncio
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from aiohttp import web, ClientSession, WSMsgType

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import prompt_translator as _local_translator
except Exception:
    _local_translator = None
try:
    import image_tagger as _image_tagger
except Exception:
    _image_tagger = None

import noodlebox_config as nb_cfg
import noodlebox_addons as nb_addons

ROOT_DIR = nb_cfg.get_app_dir()
BUILTIN_WORKFLOWS_DIR = nb_cfg.get_resource_dir() / "workflows_builtin"
STUDIO_CLIENT_ID = "noodlebox_comfyui_client"
SESSION_TOKEN = secrets.token_hex(24)
_COMFY_PROCS = {}  # backend_id -> subprocess.Popen
_COMFY_PROC_LOCK = threading.Lock()
JOB_PROGRESS = {}
WINDOW_ACTION_CALLBACK = None
UI_READY_CALLBACK = None

FRIENDLY_NODE_NAMES = {
    "UNETLoader": "加载主模型 (UNet)",
    "UnetLoaderGGUF": "加载 GGUF 主模型",
    "LoraLoaderModelOnly": "加载 LoRA",
    "CLIPLoader": "加载文本编码器",
    "VAELoader": "加载 VAE",
    "CLIPTextEncode": "编码提示词",
    "TextEncodeMOSSImageEdit": "编码图像编辑指令",
    "LoadImage": "读取输入图片",
    "LoadVideo": "读取输入视频",
    "ImageScaleToTotalPixels": "缩放输入图片",
    "GetImageSize": "读取图片尺寸",
    "ResolutionSelector": "计算画幅尺寸",
    "EmptyFlux2LatentImage": "初始化潜空间",
    "EmptyLatentImage": "初始化潜空间",
    "SkipLayerGuidanceDiTSimple": "配置 SLG 细节增强",
    "EasyCache": "配置 EasyCache 加速",
    "KSampler": "K采样器推理出图",
    "KSamplerAdvanced": "高级采样器推理",
    "VAEDecode": "VAE 解码图像",
    "VAEDecodeTiled": "VAE 分块解码",
    "FreeMemoryImagePassthrough": "释放显存",
    "SeedVR2LoadDiTModel": "加载 SeedVR2 放大模型",
    "SeedVR2LoadVAEModel": "加载 SeedVR2 VAE",
    "SeedVR2VideoUpscaler": "SeedVR2 高清放大",
    "ReActorFaceBoost": "配置人脸清晰度增强",
    "ReActorFaceSwap": "ReActor 人脸替换",
    "SaveImage": "保存成图",
    "SaveVideo": "保存视频",
}


def _build_node_labels(api_prompt: dict, wf_data: dict = None) -> dict:
    title_by_id = {}
    if isinstance(wf_data, dict):
        for n in (wf_data.get("nodes") or []):
            t = (n.get("title") or "").strip()
            if t:
                # Keep concise readable title before long parenthetical notes
                short_t = t.split("(")[0].split("（")[0].strip() or t
                title_by_id[str(n.get("id"))] = short_t
    labels = {}
    for nid, nd in api_prompt.items():
        ctype = nd.get("class_type", "")
        labels[str(nid)] = title_by_id.get(str(nid)) or FRIENDLY_NODE_NAMES.get(ctype) or ctype
    return labels


def _snapshot_job_ctx() -> dict:
    """P0-03: Freeze backend URL, remote flag, output & archive roots BEFORE submitting /prompt."""
    b_now = nb_cfg.get_active_backend()
    return {
        "backend_id": str(b_now.get("id") or "local_default"),
        "comfy_url": COMFY_URL,
        "is_remote": bool(b_now.get("is_remote")),
        "output_dir_snapshot": str(OUTPUT_DIR.resolve()),
        "archive_dir_snapshot": str(_get_active_output_dir().resolve()),
    }


def _register_job_progress(prompt_id: str, api_prompt: dict, wf_data: dict = None, workflow_name: str = "", prompt_text: str = "", appearance_text: str = "", job_ctx: dict = None):
    if not prompt_id:
        return
    # Keep dictionary bounded
    if len(JOB_PROGRESS) > 60:
        for old_k in list(JOB_PROGRESS.keys())[:25]:
            JOB_PROGRESS.pop(old_k, None)
    ctx = job_ctx or _snapshot_job_ctx()
    JOB_PROGRESS[prompt_id] = {
        "node_labels": _build_node_labels(api_prompt, wf_data),
        "total_nodes": max(1, len(api_prompt)),
        "done_nodes": set(),
        "current_node": None,
        "current_label": "排队等待引擎调度",
        "step_val": 0,
        "step_max": 0,
        "error": None,
        "finished": False,
        "workflow_name": workflow_name or "",
        "prompt_text": (prompt_text or "").strip()[:120],
        "appearance_text": (appearance_text or "").strip()[:300],
        "started_at": time.time(),
        "api_prompt": api_prompt,
        "backend_id": ctx["backend_id"],
        "comfy_url": ctx["comfy_url"],
        "is_remote": ctx["is_remote"],
        "output_dir_snapshot": ctx["output_dir_snapshot"],
        "archive_dir_snapshot": ctx["archive_dir_snapshot"],
        "archived_images": None,
    }


async def _comfy_ws_watcher(app: web.Application):
    while True:
        base_http = (COMFY_URL or "http://127.0.0.1:8188").rstrip("/")
        ws_base = base_http.replace("https://", "wss://").replace("http://", "ws://")
        ws_url = f"{ws_base}/ws?clientId={STUDIO_CLIENT_ID}"
        try:
            async with ClientSession() as session:
                async with session.ws_connect(ws_url, heartbeat=20, timeout=5) as ws:
                    async for msg in ws:
                        if msg.type != WSMsgType.TEXT:
                            continue
                        try:
                            ev = json.loads(msg.data)
                        except Exception:
                            continue
                        etype = ev.get("type")
                        data = ev.get("data") or {}
                        pid = data.get("prompt_id")
                        if not pid or pid not in JOB_PROGRESS:
                            continue
                        jp = JOB_PROGRESS[pid]
                        if etype == "execution_start":
                            jp["current_label"] = "开始执行工作流"
                        elif etype == "execution_cached":
                            for nid in (data.get("nodes") or []):
                                jp["done_nodes"].add(str(nid))
                        elif etype == "executing":
                            node_id = data.get("node")
                            if node_id is None:
                                jp["finished"] = True
                                jp["current_node"] = None
                                jp["current_label"] = "已完成"
                            else:
                                prev = jp.get("current_node")
                                if prev and prev != str(node_id):
                                    jp["done_nodes"].add(prev)
                                jp["current_node"] = str(node_id)
                                jp["current_label"] = jp["node_labels"].get(str(node_id), f"节点 {node_id}")
                                jp["step_val"] = 0
                                jp["step_max"] = 0
                        elif etype == "progress":
                            jp["step_val"] = int(data.get("value") or 0)
                            jp["step_max"] = int(data.get("max") or 0)
                            nid = data.get("node")
                            if nid is not None:
                                jp["current_node"] = str(nid)
                                jp["current_label"] = jp["node_labels"].get(str(nid), jp["current_label"])
                        elif etype == "progress_state":
                            nodes_state = data.get("nodes") or {}
                            for nid, st in nodes_state.items():
                                s = st.get("state")
                                if s == "finished":
                                    jp["done_nodes"].add(str(nid))
                                elif s == "running":
                                    jp["current_node"] = str(nid)
                                    jp["current_label"] = jp["node_labels"].get(str(nid), f"节点 {nid}")
                                    if st.get("max"):
                                        jp["step_val"] = int(st.get("value") or 0)
                                        jp["step_max"] = int(st.get("max") or 0)
                        elif etype == "executed":
                            nid = data.get("node")
                            if nid is not None:
                                jp["done_nodes"].add(str(nid))
                        elif etype == "execution_error":
                            nid = str(data.get("node_id") or "")
                            nlabel = jp["node_labels"].get(nid, data.get("node_type") or nid)
                            msg_err = (data.get("exception_message") or "节点执行出错").strip().splitlines()[0]
                            jp["error"] = f"{nlabel}：{msg_err}"
                            jp["finished"] = True
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(1.5)
DATA_DIR = nb_cfg.get_data_dir()
APP_DIR = ROOT_DIR / "app"
PYTHON_EXE = APP_DIR / "python_embeded" / "python.exe"
COMFY_MAIN = APP_DIR / "ComfyUI" / "main.py"
WORKFLOWS_DIR = DATA_DIR / "workflows"
WORKFLOWS_TRASH = DATA_DIR / "_workflows_trash"
OUTPUT_DIR = DATA_DIR / "output"
INPUT_DIR = DATA_DIR / "input"
USER_DIR = DATA_DIR / "user"
STATIC_DIR = nb_cfg.get_resource_dir() / "static"
PREFS_FILE = DATA_DIR / "studio_prefs.json"
HISTORY_FILE = DATA_DIR / "prompt_history.json"
TAGGER_HISTORY_FILE = DATA_DIR / "tagger_history.json"
TAGGER_THUMBS_DIR = DATA_DIR / "_tagger_thumbs"

MODEL_ROOTS = []
MODEL_EXTS = {".safetensors", ".gguf", ".onnx", ".pth", ".pt", ".ckpt", ".bin"}
MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm"}
MODEL_NAME_RE = re.compile(r'[\w\-\.]+\.(?:safetensors|gguf|onnx|pth|pt|ckpt|bin)', re.IGNORECASE)

COMFY_URL = "http://127.0.0.1:8188"
STUDIO_PORT = 18188


def _apply_active_backend_globals(cfg: dict = None):
    """Apply active ComfyUI backend paths & URL from NoodleBox config."""
    global ROOT_DIR, APP_DIR, PYTHON_EXE, COMFY_MAIN, WORKFLOWS_DIR, WORKFLOWS_TRASH
    global OUTPUT_DIR, INPUT_DIR, USER_DIR, MODEL_ROOTS, COMFY_URL

    c = cfg or nb_cfg.load_config()
    b = nb_cfg.get_active_backend(c)
    COMFY_URL = (b.get("url") or "http://127.0.0.1:8188").strip().rstrip("/")

    comfy_root_str = (b.get("comfy_root") or "").strip()
    detected = nb_cfg.detect_comfy_layout(comfy_root_str) if comfy_root_str else {}

    ROOT_DIR = Path(comfy_root_str) if comfy_root_str and Path(comfy_root_str).exists() else DATA_DIR
    APP_DIR = ROOT_DIR / "app"

    py_str = (b.get("python_exe") or detected.get("python_exe") or "").strip()
    main_str = (b.get("comfy_main") or detected.get("comfy_main") or "").strip()
    wf_str = (b.get("workflows_dir") or detected.get("workflows_dir") or "").strip()
    out_str = (b.get("output_dir") or detected.get("output_dir") or "").strip()
    in_str = (b.get("input_dir") or detected.get("input_dir") or "").strip()
    models_str = (b.get("models_dir") or detected.get("models_dir") or "").strip()

    PYTHON_EXE = Path(py_str) if py_str else (ROOT_DIR / "python_embeded" / "python.exe")
    COMFY_MAIN = Path(main_str) if main_str else (ROOT_DIR / "ComfyUI" / "main.py")
    WORKFLOWS_DIR = Path(wf_str) if wf_str else (DATA_DIR / "workflows")
    WORKFLOWS_TRASH = WORKFLOWS_DIR.parent / "_workflows_trash"
    OUTPUT_DIR = Path(out_str) if out_str else (DATA_DIR / "output")
    INPUT_DIR = Path(in_str) if in_str else (DATA_DIR / "input")
    USER_DIR = ROOT_DIR / "user"

    WORKFLOWS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    INPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Seed builtin SDXL + Flux workflows if user workflows dir is empty
    if BUILTIN_WORKFLOWS_DIR.is_dir() and not any(WORKFLOWS_DIR.glob("*.json")):
        for bp in BUILTIN_WORKFLOWS_DIR.glob("*.json"):
            try:
                shutil.copy2(str(bp), str(WORKFLOWS_DIR / bp.name))
            except Exception:
                pass

    std_cats = [
        "diffusion_models", "loras", "text_encoders", "unet",
        "vae", "SEEDVR2", "checkpoints", "controlnet", "upscale_models",
        "clip", "insightface", "facerestore_models",
    ]
    roots = []
    if models_str and Path(models_str).is_dir():
        roots.append(("main", Path(models_str), std_cats))
    elif (ROOT_DIR / "models").is_dir():
        roots.append(("main", ROOT_DIR / "models", std_cats))
    if COMFY_MAIN.parent.is_dir() and (COMFY_MAIN.parent / "models").is_dir():
        cm = COMFY_MAIN.parent / "models"
        if not any(r[1].resolve() == cm.resolve() for r in roots):
            roots.append(("comfy", cm, std_cats))
    MODEL_ROOTS = roots


_apply_active_backend_globals()

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _local_urlopen(url_or_req, timeout=15):
    """Open local 127.0.0.1 URLs bypassing any Windows/system HTTP proxy."""
    return _LOCAL_OPENER.open(url_or_req, timeout=timeout)


def _comfy_offline_env() -> dict:
    """Subprocess env for ComfyUI: force offline HF/Transformers & strip dead proxies."""
    env = os.environ.copy()
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(k, None)
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    env["HF_DATASETS_OFFLINE"] = "1"
    env["NO_PROXY"] = "127.0.0.1,localhost"
    env["no_proxy"] = "127.0.0.1,localhost"
    return env


def _get_active_output_dir() -> Path:
    prefs = _load_prefs_sync()
    raw = (prefs.get("custom_output_dir") or "").strip()
    if raw:
        try:
            p = Path(raw).expanduser()
            p.mkdir(parents=True, exist_ok=True)
            if p.is_dir():
                return p.resolve()
        except Exception:
            pass
    return OUTPUT_DIR.resolve()


def _get_classify_mode() -> str:
    nb_c = nb_cfg.load_config()
    if not (nb_c.get("ui_habits") or {}).get("auto_classify_outputs", False):
        return "none"
    prefs = _load_prefs_sync()
    mode = (prefs.get("output_classify_mode") or "category_date").strip().lower()
    return mode if mode in ("category_date", "category", "date", "none") else "category_date"


SAFE_OPEN_FILE_EXTS = MEDIA_EXTS | {".json", ".txt", ".md"}


def _is_subpath(child: Path, parent: Path) -> bool:
    try:
        return child.resolve().is_relative_to(parent.resolve())
    except Exception:
        return False


def _is_open_folder_allowed(resolved: Path) -> bool:
    allowed = [OUTPUT_DIR, _get_active_output_dir(), WORKFLOWS_DIR, INPUT_DIR]
    for _, mroot, _ in MODEL_ROOTS:
        allowed.append(mroot)
    return any(_is_subpath(resolved, a) for a in allowed if a is not None)


def _is_media_file_allowed(resolved: Path) -> bool:
    if resolved.suffix.lower() not in MEDIA_EXTS:
        return False
    allowed = [OUTPUT_DIR, _get_active_output_dir()]
    return any(_is_subpath(resolved, a) for a in allowed if a is not None)


def _is_open_file_allowed(resolved: Path) -> bool:
    if resolved.suffix.lower() not in SAFE_OPEN_FILE_EXTS:
        return False
    allowed = [OUTPUT_DIR, _get_active_output_dir(), WORKFLOWS_DIR]
    return any(_is_subpath(resolved, a) for a in allowed if a is not None)


def _is_path_allowed(resolved: Path) -> bool:
    return _is_open_folder_allowed(resolved)


def _infer_output_category(filename: str, wf_name: str = "", node_id: str = "", api_prompt: dict = None) -> str:
    ext = Path(filename).suffix.lower()
    if ext in (".mp4", ".webm", ".mov", ".mkv", ".gif"):
        return "视频生成"
    # Check if this specific SaveImage node comes from SeedVR2VideoUpscaler
    if isinstance(api_prompt, dict) and node_id and str(node_id) in api_prompt:
        nd = api_prompt.get(str(node_id)) or {}
        ins = nd.get("inputs") or {}
        img_src = ins.get("images")
        if isinstance(img_src, list) and img_src:
            src_nd = api_prompt.get(str(img_src[0])) or {}
            if "Upscal" in src_nd.get("class_type", "") or "SeedVR2" in src_nd.get("class_type", ""):
                return "高清放大"
    low_fn = (filename or "").lower()
    if any(k in low_fn for k in ("放大", "4k", "2k", "upscale", "seedvr2")):
        return "高清放大"
    low_wf = (wf_name or "").lower()
    if any(k in low_wf for k in ("reactor", "换脸", "faceswap")):
        return "换脸处理"
    if any(k in low_wf for k in ("wan", "视频", "i2v", "t2v", "video")):
        return "视频生成"
    if any(k in low_wf for k in ("编辑", "图生图", "edit", "kontext", "inpaint")):
        return "图生图与编辑"
    if any(k in low_wf for k in ("放大", "4k", "upscale")) and not any(k in low_wf for k in ("moss", "flux", "z-image", "sdxl", "noob", "illustrious", "qwen")):
        return "高清放大"
    if any(k in low_wf for k in ("moss", "flux", "z-image", "zit", "qwen", "sdxl", "noob", "illustrious", "生图", "建模", "参考图", "nsfw")):
        return "文生图"
    if isinstance(api_prompt, dict) and api_prompt:
        return _classify_workflow_data(api_prompt, True, wf_name)
    return "其他"


def _build_classified_dest(base_out: Path, filename: str, category: str, mode: str, ts_val: float = None) -> Path:
    from datetime import datetime
    dt = datetime.fromtimestamp(ts_val) if ts_val else datetime.now()
    date_str = dt.strftime("%Y-%m-%d")
    if mode == "category_date":
        target_dir = base_out / category / date_str
    elif mode == "category":
        target_dir = base_out / category
    elif mode == "date":
        target_dir = base_out / date_str
    else:
        target_dir = base_out
    target_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    cand = target_dir / f"{stem}{suffix}"
    idx = 2
    while cand.exists():
        cand = target_dir / f"{stem}_{idx}{suffix}"
        idx += 1
    return cand


_MOVED_OUTPUT_SOURCES = {}  # abs_src_path -> abs_dest_path (handles ComfyUI cached SaveImage on fixed-seed batches)


def _archive_job_outputs_sync(prompt_id: str, raw_images: list) -> list:
    jp = JOB_PROGRESS.get(prompt_id)
    if jp and jp.get("archived_images") is not None:
        return jp["archived_images"]

    # P0-03: Require a valid registered non-remote job context & freeze both source root and archive target root
    if not jp or bool(jp.get("is_remote")):
        if jp:
            jp["archived_images"] = raw_images
        return raw_images
    if not jp.get("output_dir_snapshot") or not jp.get("archive_dir_snapshot"):
        jp["archived_images"] = raw_images
        return raw_images
    job_out_root = Path(jp["output_dir_snapshot"])
    active_out = Path(jp["archive_dir_snapshot"])
    mode = _get_classify_mode()
    prefs = _load_prefs_sync()
    has_custom = active_out.resolve() != job_out_root.resolve()

    # If using default OUTPUT_DIR and classification is disabled, keep ComfyUI's original subfolder as-is
    if not has_custom and mode == "none":
        if jp:
            jp["archived_images"] = raw_images
        return raw_images

    wf_name = jp.get("workflow_name", "") if jp else ""
    api_prompt = jp.get("api_prompt") if jp else None
    final_list = []

    for img in raw_images:
        src = Path(img["full_path"])
        copy_only = False
        if not src.is_file():
            alt = active_out / img["rel_path"]
            prev_dest = _MOVED_OUTPUT_SOURCES.get(str(src.resolve()))
            if alt.is_file():
                src = alt
            elif prev_dest and Path(prev_dest).is_file():
                # ComfyUI cached SaveImage returned an already-archived file; copy it to a fresh classified slot
                src = Path(prev_dest)
                copy_only = True
            else:
                final_list.append(img)
                continue

        orig_src_key = str(Path(img["full_path"]).resolve())
        # P0-03: Strictly verify source resides inside THIS job's frozen output root (never another backend's active_out)
        if not _is_subpath(src, job_out_root):
            final_list.append(img)
            continue
        cat = _infer_output_category(img["filename"], wf_name, img.get("node_id", ""), api_prompt)
        dest = _build_classified_dest(active_out, Path(img["filename"]).name, cat, mode)
        try:
            if src.resolve() != dest.resolve():
                if copy_only:
                    shutil.copy2(str(src), str(dest))
                else:
                    shutil.move(str(src), str(dest))
                    _MOVED_OUTPUT_SOURCES[orig_src_key] = str(dest.resolve())
                    if len(_MOVED_OUTPUT_SOURCES) > 500:
                        _MOVED_OUTPUT_SOURCES.clear()
            rel = str(dest.resolve().relative_to(active_out)).replace("\\", "/")
            final_list.append({
                "filename": dest.name,
                "rel_path": rel,
                "full_path": str(dest.resolve()),
                "category": cat,
            })
        except Exception:
            final_list.append(img)

    if jp:
        jp["archived_images"] = final_list
    return final_list


def _is_localhost(request: web.Request) -> bool:
    return (request.remote or "") in ("127.0.0.1", "::1", "localhost", "")


def _scan_models():
    models = []
    for root_key, base_dir, categories in MODEL_ROOTS:
        disabled_root = base_dir / "_disabled"
        for cat in categories:
            # Enabled models
            cat_dir = base_dir / cat
            if cat_dir.is_dir():
                for p in sorted(cat_dir.rglob("*")):
                    if p.is_file() and p.suffix.lower() in MODEL_EXTS:
                        rel = str(p.relative_to(cat_dir))
                        st = p.stat()
                        models.append({
                            "id": f"{root_key}|{cat}|{rel}",
                            "root_key": root_key,
                            "category": cat,
                            "rel_path": rel,
                            "name": p.name,
                            "size_bytes": st.st_size,
                            "mtime": st.st_mtime,
                            "enabled": True,
                            "full_path": str(p),
                        })
            # Disabled models
            dis_cat_dir = disabled_root / cat
            if dis_cat_dir.is_dir():
                for p in sorted(dis_cat_dir.rglob("*")):
                    if p.is_file() and p.suffix.lower() in MODEL_EXTS:
                        rel = str(p.relative_to(dis_cat_dir))
                        st = p.stat()
                        models.append({
                            "id": f"{root_key}|{cat}|{rel}",
                            "root_key": root_key,
                            "category": cat,
                            "rel_path": rel,
                            "name": p.name,
                            "size_bytes": st.st_size,
                            "mtime": st.st_mtime,
                            "enabled": False,
                            "full_path": str(p),
                        })
    return models


def _scan_workflows(models_list=None):
    if models_list is None:
        models_list = _scan_models()
    model_by_name = {}
    for m in models_list:
        model_by_name[m["name"].lower()] = m

    workflows = []
    if not WORKFLOWS_DIR.is_dir():
        return workflows

    for p in sorted(WORKFLOWS_DIR.glob("*.json")):
        try:
            raw = p.read_text(encoding="utf-8")
            data = json.loads(raw)
        except Exception:
            raw = ""
            data = {}

        ref_names = sorted(set(MODEL_NAME_RE.findall(raw)))
        req_models = []
        for rn in ref_names:
            m = model_by_name.get(rn.lower())
            if m:
                req_models.append({
                    "name": rn,
                    "status": "enabled" if m["enabled"] else "disabled",
                    "model_id": m["id"],
                    "category": m["category"],
                })
            else:
                req_models.append({
                    "name": rn,
                    "status": "missing",
                    "model_id": None,
                    "category": "",
                })

        nodes = data.get("nodes") if isinstance(data, dict) else None
        node_count = len(nodes) if isinstance(nodes, list) else 0
        image_inputs = []
        if isinstance(nodes, list):
            for nd in nodes:
                if nd.get("type") == "LoadImage" and nd.get("mode", 0) == 0:
                    image_inputs.append({
                        "node_id": str(nd.get("id")),
                        "title": (nd.get("title") or "输入图片").split("(")[0].split("（")[0].strip(),
                    })
        st = p.stat()
        workflows.append({
            "filename": p.name,
            "name": p.stem,
            "size_bytes": st.st_size,
            "mtime": st.st_mtime,
            "node_count": node_count,
            "full_path": str(p),
            "required_models": req_models,
            "disabled_count": sum(1 for x in req_models if x["status"] == "disabled"),
            "missing_count": sum(1 for x in req_models if x["status"] == "missing"),
            "image_inputs": image_inputs,
        })
    return workflows


def _toggle_model_by_id(model_id: str, target_enabled: bool):
    parts = model_id.split("|", 2)
    if len(parts) != 3:
        raise ValueError("Invalid model_id")
    root_key, cat, rel = parts
    base_dir = None
    for rk, bd, cats in MODEL_ROOTS:
        if rk == root_key and cat in cats:
            base_dir = bd
            break
    if base_dir is None:
        raise ValueError("Unknown model root/category")

    enabled_path = (base_dir / cat / rel).resolve()
    disabled_path = (base_dir / "_disabled" / cat / rel).resolve()
    base_real = base_dir.resolve()
    if not _is_subpath(enabled_path, base_real) or not _is_subpath(disabled_path, base_real):
        raise ValueError("Path traversal blocked")

    src = disabled_path if target_enabled else enabled_path
    dst = enabled_path if target_enabled else disabled_path

    if dst.exists() and not src.exists():
        return {"id": model_id, "enabled": target_enabled, "path": str(dst), "changed": False}
    if not src.exists():
        raise FileNotFoundError(f"Model file not found: {src}")

    dst.parent.mkdir(parents=True, exist_ok=True)
    os.replace(str(src), str(dst))
    return {"id": model_id, "enabled": target_enabled, "path": str(dst), "changed": True}


_GPU_CACHE = {"ts": 0.0, "val": None}


def _get_gpu_info():
    import time
    now = time.monotonic()
    if now - _GPU_CACHE["ts"] < 4.0 and _GPU_CACHE["val"] is not None:
        return _GPU_CACHE["val"]
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits"],
            text=True, timeout=1.5, creationflags=subprocess.CREATE_NO_WINDOW
        ).strip()
        if out:
            name, used, total, temp = [x.strip() for x in out.splitlines()[0].split(",")]
            val = {
                "name": name,
                "vram_used_mb": int(used),
                "vram_total_mb": int(total),
                "temp_c": int(temp),
            }
            _GPU_CACHE["ts"] = now
            _GPU_CACHE["val"] = val
            return val
    except Exception:
        pass
    return _GPU_CACHE["val"]


def _is_comfy_running():
    try:
        with _local_urlopen(f"{COMFY_URL}/system_stats", timeout=0.35) as resp:
            if resp.status == 200:
                return True, json.loads(resp.read().decode("utf-8"))
    except Exception:
        pass
    return False, None


def _find_chrome():
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


async def handle_index(request: web.Request):
    html_path = STATIC_DIR / "index.html"
    if not html_path.is_file():
        return web.Response(text="index.html not found", status=404)
    html = html_path.read_text(encoding="utf-8")
    token_snippet = (
        f'<meta name="nb-token" content="{SESSION_TOKEN}" />'
        '<script>(function(){const tk="' + SESSION_TOKEN + '";const _f=window.fetch;'
        'window.fetch=function(u,o){try{const raw=typeof u==="string"?u:(u&&u.url||"");'
        'const parsed=new URL(raw,window.location.origin);'
        'if(parsed.origin===window.location.origin&&parsed.pathname.startsWith("/api/")){'
        'o=Object.assign({},o||{});const h=new Headers(o.headers||{});if(!h.has("X-NoodleBox-Token"))h.set("X-NoodleBox-Token",tk);o.headers=h;}}'
        'catch(_){}return _f.call(this,u,o);};})();</script>'
    )
    html = html.replace("</head>", token_snippet + "\n</head>", 1)
    return web.Response(text=html, content_type="text/html", charset="utf-8")


async def api_ping(request: web.Request):
    return web.json_response({"ok": True})


def _count_active_tasks_sync() -> int:
    try:
        with _local_urlopen(f"{COMFY_URL}/queue", timeout=0.35) as resp:
            q = json.loads(resp.read().decode("utf-8"))
        return len(q.get("queue_running") or []) + len(q.get("queue_pending") or [])
    except Exception:
        return 0


async def api_status(request: web.Request):
    (running, stats), gpu = await asyncio.gather(
        asyncio.to_thread(_is_comfy_running),
        asyncio.to_thread(_get_gpu_info),
    )
    active_tasks = await asyncio.to_thread(_count_active_tasks_sync) if running else 0
    return web.json_response({
        "comfy_running": running,
        "comfy_url": COMFY_URL,
        "comfy_version": stats.get("system", {}).get("comfyui_version") if stats else None,
        "gpu": gpu,
        "active_tasks": active_tasks,
        "root_dir": str(ROOT_DIR),
    })


async def api_workflows(request: web.Request):
    models = await asyncio.to_thread(_scan_models)
    workflows = await asyncio.to_thread(_scan_workflows, models)
    return web.json_response({"workflows": workflows})


async def api_models(request: web.Request):
    models = await asyncio.to_thread(_scan_models)
    workflows = await asyncio.to_thread(_scan_workflows, models)
    usage = {}
    for wf in workflows:
        for rm in wf["required_models"]:
            usage.setdefault(rm["name"].lower(), []).append(wf["name"])
    for m in models:
        m["used_by"] = usage.get(m["name"].lower(), [])
    return web.json_response({"models": models})


async def api_toggle_model(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    model_id = data.get("id", "")
    enabled = bool(data.get("enabled", True))
    try:
        res = await asyncio.to_thread(_toggle_model_by_id, model_id, enabled)
        return web.json_response({"ok": True, **res})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=400)


async def api_batch_toggle(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    ids = data.get("ids") or []
    enabled = bool(data.get("enabled", True))
    results = []
    errors = []
    for mid in ids:
        try:
            r = await asyncio.to_thread(_toggle_model_by_id, mid, enabled)
            results.append(r)
        except Exception as e:
            errors.append({"id": mid, "error": str(e)})
    return web.json_response({"ok": len(errors) == 0, "results": results, "errors": errors})


def _extract_workflow_from_image_bytes(raw_bytes: bytes):
    """Extract embedded ComfyUI 'workflow' or 'prompt' JSON from PNG/WebP metadata."""
    try:
        from PIL import Image
        import io
        with Image.open(io.BytesIO(raw_bytes)) as img:
            info = img.info or {}
            if "workflow" in info and info["workflow"]:
                wf = json.loads(info["workflow"]) if isinstance(info["workflow"], str) else info["workflow"]
                if isinstance(wf, dict):
                    return wf, "png_workflow"
            if "prompt" in info and info["prompt"]:
                pr = json.loads(info["prompt"]) if isinstance(info["prompt"], str) else info["prompt"]
                if isinstance(pr, dict):
                    return pr, "png_prompt"
    except Exception:
        pass
    return None, None


def _is_api_prompt_dict(obj: dict) -> bool:
    if not isinstance(obj, dict) or not obj:
        return False
    hits = 0
    for _k, v in obj.items():
        if isinstance(v, dict) and isinstance(v.get("class_type"), str) and isinstance(v.get("inputs"), dict):
            hits += 1
    return hits > 0 and hits >= max(1, len(obj) // 2)


def _classify_workflow_data(wf_data: dict, is_api: bool, name_hint: str = "") -> str:
    if is_api:
        types = {v.get("class_type", "") for v in wf_data.values() if isinstance(v, dict)}
    else:
        types = {n.get("type", "") for n in (wf_data.get("nodes") or []) if isinstance(n, dict)}

    if any("ReActor" in t for t in types):
        return "换脸处理"
    if any(t in types for t in ("SaveVideo", "CreateVideo", "WanImageToVideo", "VHS_VideoCombine")):
        return "视频生成"
    has_sampler = any(t in types for t in ("KSampler", "KSamplerAdvanced", "SamplerCustom", "SamplerCustomAdvanced"))
    has_upscaler = any("Upscal" in t or "SeedVR2" in t for t in types)
    has_load_img = "LoadImage" in types
    if has_upscaler and not has_sampler:
        return "高清放大"
    if has_load_img and has_sampler:
        return "图生图与编辑"
    if has_sampler:
        return "文生图"
    low = (name_hint or "").lower()
    if "换脸" in low:
        return "换脸处理"
    if "放大" in low or "4k" in low:
        return "高清放大"
    if "编辑" in low or "图生图" in low:
        return "图生图与编辑"
    return "其他"


def _analyze_workflow_dict(wf_data: dict, source_fmt: str, filename_hint: str = ""):
    is_ui = isinstance(wf_data, dict) and isinstance(wf_data.get("nodes"), list)
    is_api = (not is_ui) and _is_api_prompt_dict(wf_data)
    if not is_ui and not is_api:
        return {"ok": False, "error": "这不是有效的 ComfyUI 工作流（缺少 nodes 或 class_type 结构）"}

    raw_text = json.dumps(wf_data, ensure_ascii=False)
    models_list = _scan_models()
    model_by_name = {m["name"].lower(): m for m in models_list}
    ref_names = sorted(set(MODEL_NAME_RE.findall(raw_text)))

    req_models = []
    for rn in ref_names:
        m = model_by_name.get(rn.lower())
        if m:
            req_models.append({
                "name": rn,
                "status": "enabled" if m["enabled"] else "disabled",
                "model_id": m["id"],
                "category": m["category"],
            })
        else:
            req_models.append({"name": rn, "status": "missing", "model_id": None, "category": ""})

    # Check node types against live ComfyUI /object_info if available
    ignore_ui_types = {"Note", "MarkdownNote", "Reroute", "PrimitiveNode"}
    if is_ui:
        used_types = sorted({
            n.get("type", "") for n in (wf_data.get("nodes") or [])
            if isinstance(n, dict) and n.get("type") and n.get("type") not in ignore_ui_types
        })
        node_count = len(wf_data.get("nodes") or [])
        meta = _parse_workflow_meta(wf_data)
    else:
        used_types = sorted({
            v.get("class_type", "") for v in wf_data.values()
            if isinstance(v, dict) and v.get("class_type")
        })
        node_count = len(wf_data)
        meta = {
            "has_prompts": any(t in ("CLIPTextEncode", "TextEncodeMOSSImageEdit") for t in used_types),
            "has_resolution": any(t in ("EmptyFlux2LatentImage", "EmptyLatentImage", "EmptySD3LatentImage") for t in used_types),
            "has_sampler": any(t in ("KSampler", "KSamplerAdvanced") for t in used_types),
            "has_upscale": "SeedVR2VideoUpscaler" in used_types,
            "load_inputs": [{"node_id": k, "type": v.get("class_type"), "title": v.get("class_type")} for k, v in wf_data.items() if isinstance(v, dict) and v.get("class_type") in ("LoadImage", "LoadVideo")],
        }

    missing_nodes = []
    nodes_checked = False
    try:
        obj_info = _fetch_object_info_sync()
        nodes_checked = True
        missing_nodes = [t for t in used_types if t not in obj_info]
    except Exception:
        pass

    stem = Path(filename_hint).stem if filename_hint else "导入的工作流"
    stem = re.sub(r'[\\/:*?"<>|]+', '_', stem).strip() or "导入的工作流"
    exists = (WORKFLOWS_DIR / f"{stem}.json").is_file()

    return {
        "ok": True,
        "format": source_fmt if source_fmt else ("ui" if is_ui else "api"),
        "is_api": is_api,
        "suggested_name": stem,
        "exists": exists,
        "category": _classify_workflow_data(wf_data, is_api, stem),
        "node_count": node_count,
        "has_prompts": bool(meta.get("has_prompts")),
        "has_resolution": bool(meta.get("has_resolution")),
        "has_upscale": bool(meta.get("has_upscale")),
        "image_input_count": len(meta.get("load_inputs") or []),
        "required_models": req_models,
        "missing_nodes": missing_nodes,
        "nodes_checked": nodes_checked,
        "workflow_json": json.dumps(wf_data, ensure_ascii=False, indent=2),
    }


async def api_analyze_workflow(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    ctype = (request.content_type or "").lower()
    filename_hint = ""
    wf_data = None
    source_fmt = ""

    if "multipart/" in ctype:
        reader = await request.multipart()
        field = await reader.next()
        if field is None:
            return web.json_response({"ok": False, "error": "未收到文件"}, status=400)
        filename_hint = os.path.basename(field.filename or "workflow.json")
        raw_bytes = bytearray()
        while True:
            chunk = await field.read_chunk(65536)
            if not chunk:
                break
            raw_bytes.extend(chunk)
        ext = Path(filename_hint).suffix.lower()
        if ext in (".png", ".webp"):
            wf_data, source_fmt = await asyncio.to_thread(_extract_workflow_from_image_bytes, bytes(raw_bytes))
            if wf_data is None:
                return web.json_response({"ok": False, "error": "该图片中未检测到 ComfyUI 工作流元数据（请确认是 ComfyUI 原图，未经微信/QQ 压缩）"}, status=400)
        else:
            try:
                wf_data = json.loads(raw_bytes.decode("utf-8-sig"))
                source_fmt = "ui" if isinstance(wf_data, dict) and isinstance(wf_data.get("nodes"), list) else "api"
            except Exception as e:
                return web.json_response({"ok": False, "error": f"JSON 解析失败: {e}"}, status=400)
    else:
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "请求格式错误"}, status=400)
        filename_hint = (data.get("filename") or "粘贴的工作流.json").strip()
        content = (data.get("content") or "").strip()
        if not content:
            return web.json_response({"ok": False, "error": "工作流内容为空"}, status=400)
        try:
            wf_data = json.loads(content)
            source_fmt = "ui" if isinstance(wf_data, dict) and isinstance(wf_data.get("nodes"), list) else "api"
        except Exception as e:
            return web.json_response({"ok": False, "error": f"JSON 解析失败: {e}"}, status=400)

    res = await asyncio.to_thread(_analyze_workflow_dict, wf_data, source_fmt, filename_hint)
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def api_import_workflow(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    filename = (data.get("filename") or "").strip()
    content = data.get("content") or ""
    if not filename:
        return web.json_response({"ok": False, "error": "缺少文件名"}, status=400)
    filename = os.path.basename(filename)
    if not filename.lower().endswith(".json"):
        filename += ".json"
    try:
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("工作流 JSON 根节点必须是对象")
    except Exception as e:
        return web.json_response({"ok": False, "error": f"无效的 JSON 文件: {e}"}, status=400)

    WORKFLOWS_DIR.mkdir(parents=True, exist_ok=True)
    dest = WORKFLOWS_DIR / filename
    dest.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
    return web.json_response({"ok": True, "filename": filename, "path": str(dest)})


async def api_delete_workflow(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    filename = os.path.basename((data.get("filename") or "").strip())
    src = WORKFLOWS_DIR / filename
    if not filename or not src.is_file():
        return web.json_response({"ok": False, "error": "文件不存在"}, status=404)
    WORKFLOWS_TRASH.mkdir(parents=True, exist_ok=True)
    dst = WORKFLOWS_TRASH / filename
    shutil.move(str(src), str(dst))
    return web.json_response({"ok": True, "moved_to": str(dst)})


def _build_comfy_cmd():
    prefs = _load_prefs_sync()
    auto_open = bool(prefs.get("auto_open_browser", False))
    cmd = [
        str(PYTHON_EXE), "-s", str(COMFY_MAIN),
        "--windows-standalone-build",
        "--input-directory", str(INPUT_DIR),
        "--output-directory", str(OUTPUT_DIR),
        "--user-directory", str(USER_DIR),
    ]
    if prefs.get("enable_sage_attention"):
        cmd.append("--use-sage-attention")
    if not auto_open:
        cmd.append("--disable-auto-launch")
    return cmd


def _spawn_owned_comfy_sync():
    """Unified, lock-guarded ComfyUI starter that tracks process ownership & blocks remote backends."""
    backend = nb_cfg.get_active_backend()
    if backend.get("is_remote"):
        return False, "远程后端不支持本地启动"
    if not PYTHON_EXE.is_file() or not COMFY_MAIN.is_file():
        return False, f"未找到本地 ComfyUI 入口 ({COMFY_MAIN})"
    bid = str(backend.get("id") or "local_default")
    with _COMFY_PROC_LOCK:
        running, _ = _is_comfy_running()
        if running:
            return True, "already_running"
        existing = _COMFY_PROCS.get(bid)
        if existing is not None and existing.poll() is None:
            return True, "starting"
        cmd = _build_comfy_cmd()
        cwd_dir = str(COMFY_MAIN.parent if COMFY_MAIN.parent.is_dir() else ROOT_DIR)
        proc = subprocess.Popen(
            cmd,
            cwd=cwd_dir,
            env=_comfy_offline_env(),
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        _COMFY_PROCS[bid] = proc
        return True, f"pid:{proc.pid}"


async def api_comfy_start(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    ok, detail = await asyncio.to_thread(_spawn_owned_comfy_sync)
    if not ok:
        return web.json_response({"ok": False, "error": detail}, status=400)
    return web.json_response({"ok": True, "started": True, "detail": detail})


async def api_comfy_stop(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    backend = nb_cfg.get_active_backend()
    if backend.get("is_remote"):
        return web.json_response({"ok": False, "error": "远程后端不支持本地停止"}, status=400)
    bid = str(backend.get("id") or "local_default")
    stopped = await asyncio.to_thread(_stop_comfy_sync, bid)
    if not stopped:
        return web.json_response({
            "ok": False,
            "error": "该 ComfyUI 非本软件启动，为避免误杀其他工作台已跳过终止（请手动关闭原窗口）",
        })
    return web.json_response({"ok": True, "stopped": True})


async def api_open_in_comfy(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    wf_filename = os.path.basename((data.get("filename") or "").strip())
    url = COMFY_URL
    if wf_filename:
        url = f"{COMFY_URL}/?open_workflow={urllib.parse.quote(wf_filename)}"

    running, _ = await asyncio.to_thread(_is_comfy_running)
    if not running:
        ok_spawn, err_spawn = await asyncio.to_thread(_spawn_owned_comfy_sync)
        if not ok_spawn:
            return web.json_response({"ok": False, "error": err_spawn}, status=400)
        for _ in range(120):
            await asyncio.sleep(0.5)
            ok, _ = await asyncio.to_thread(_is_comfy_running)
            if ok:
                break

    return web.json_response({"ok": True, "url": url})


async def api_generate_moss(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    positive = (data.get("positive") or "").strip()
    negative = (data.get("negative") or "").strip()
    width = int(data.get("width") or 1024)
    height = int(data.get("height") or 1024)
    steps = int(data.get("steps") or 25)
    cfg = float(data.get("cfg") or 2.5)
    seed = int(data.get("seed") or 0)
    if seed <= 0:
        seed = int.from_bytes(os.urandom(4), "big") % 2147483647
    upscale_mode = data.get("upscale") or "none"  # none | 2k | 4k
    prefix = (data.get("prefix") or (nb_cfg.load_config().get("ui_habits") or {}).get("default_save_prefix") or "noodlebox").strip()

    running, _ = await asyncio.to_thread(_is_comfy_running)
    if not running:
        ok_spawn, err_spawn = await asyncio.to_thread(_spawn_owned_comfy_sync)
        if not ok_spawn:
            return web.json_response({"ok": False, "error": err_spawn}, status=400)
        for _ in range(120):
            await asyncio.sleep(0.5)
            ok, _ = await asyncio.to_thread(_is_comfy_running)
            if ok:
                running = True
                break
    if not running:
        return web.json_response({"ok": False, "error": "ComfyUI 启动超时，请稍后重试"}, status=503)

    prompt = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "moss_image_sft_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3.5_9b_w4a8_gptq.safetensors", "type": "moss_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": positive, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["2", 0]}},
        "7": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "8": {"class_type": "SkipLayerGuidanceDiTSimple", "inputs": {"model": ["1", 0], "double_layers": "", "single_layers": "22", "start_percent": 0.0, "end_percent": 0.5}},
        "17": {"class_type": "EasyCache", "inputs": {"model": ["8", 0], "reuse_threshold": 0.2, "start_percent": 0.15, "end_percent": 0.95, "verbose": False}},
        "9": {"class_type": "KSampler", "inputs": {
            "model": ["17", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["7", 0],
            "seed": seed, "steps": steps, "cfg": cfg, "sampler_name": "er_sde", "scheduler": "simple", "denoise": 1.0,
        }},
        "10": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}},
        "11": {"class_type": "SaveImage", "inputs": {"images": ["10", 0], "filename_prefix": prefix}},
    }

    if upscale_mode in ("2k", "4k"):
        res, max_res = (1440, 2560) if upscale_mode == "2k" else (2160, 3840)
        prompt["16"] = {"class_type": "FreeMemoryImagePassthrough", "inputs": {"image": ["10", 0]}}
        prompt["12"] = {"class_type": "SeedVR2LoadDiTModel", "inputs": {
            "model": "seedvr2_ema_3b_fp8_e4m3fn.safetensors", "device": "cuda:0",
            "blocks_to_swap": 32, "swap_io_components": True, "offload_device": "cpu",
            "cache_model": False, "attention_mode": "sageattn_2",
        }}
        prompt["13"] = {"class_type": "SeedVR2LoadVAEModel", "inputs": {
            "model": "ema_vae_fp16.safetensors", "device": "cuda:0",
            "encode_tiled": True, "encode_tile_size": 512, "encode_tile_overlap": 64,
            "decode_tiled": True, "decode_tile_size": 512, "decode_tile_overlap": 64,
            "tile_debug": "false", "offload_device": "cpu", "cache_model": False,
        }}
        prompt["14"] = {"class_type": "SeedVR2VideoUpscaler", "inputs": {
            "image": ["16", 0], "dit": ["12", 0], "vae": ["13", 0],
            "seed": 42, "resolution": res, "max_resolution": max_res, "batch_size": 1,
            "uniform_batch_size": False, "color_correction": "lab", "temporal_overlap": 0,
            "prepend_frames": 0, "input_noise_scale": 0.0, "latent_noise_scale": 0.0,
            "offload_device": "cpu", "enable_debug": False,
        }}
        prompt["15"] = {"class_type": "SaveImage", "inputs": {"images": ["14", 0], "filename_prefix": f"{prefix}_{upscale_mode}"}}

    job_ctx = _snapshot_job_ctx()

    def _submit():
        req = urllib.request.Request(
            f"{job_ctx['comfy_url']}/prompt",
            data=json.dumps({"prompt": prompt, "client_id": STUDIO_CLIENT_ID}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _local_urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        res = await asyncio.to_thread(_submit)
        pid = res.get("prompt_id")
        _register_job_progress(pid, prompt, None, "MOSS生图", positive, job_ctx=job_ctx)
        return web.json_response({"ok": True, "prompt_id": pid, "seed": seed})
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        return web.json_response({"ok": False, "error": err_body or str(e)}, status=400)
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)


def _ensure_comfy_running_sync():
    running, _ = _is_comfy_running()
    if running:
        return True
    ok_spawn, _ = _spawn_owned_comfy_sync()
    if not ok_spawn:
        return False
    for _ in range(120):
        time.sleep(0.5)
        ok, _ = _is_comfy_running()
        if ok:
            return True
    return False


def _fetch_object_info_sync():
    with _local_urlopen(f"{COMFY_URL}/object_info", timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _is_widget_input_spec(spec):
    if not isinstance(spec, list) or not spec:
        return False
    t = spec[0]
    if isinstance(t, list):
        return True  # COMBO options list
    if isinstance(t, str) and t in ("INT", "FLOAT", "STRING", "BOOLEAN", "COMBO"):
        return True
    return False


def _widget_has_control_after(name, spec):
    if not isinstance(spec, list) or not spec:
        return False
    t = spec[0]
    opts = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
    if opts.get("control_after_generate") is True:
        return True
    if opts.get("control_after_generate") is False:
        return False
    if isinstance(t, str) and t == "INT" and name in ("seed", "noise_seed"):
        return True
    return False


def _parse_api_workflow_meta(api_data: dict):
    pos_id, neg_id = None, None
    for nid, nd in api_data.items():
        if not isinstance(nd, dict):
            continue
        if nd.get("class_type") in ("KSampler", "KSamplerAdvanced"):
            ins = nd.get("inputs") or {}
            if isinstance(ins.get("positive"), list) and ins["positive"]:
                pos_id = str(ins["positive"][0])
            if isinstance(ins.get("negative"), list) and ins["negative"]:
                neg_id = str(ins["negative"][0])

    prompt_types = ("CLIPTextEncode", "TextEncodeMOSSImageEdit", "TextEncodeQwenImage21")
    for nid, nd in api_data.items():
        if not isinstance(nd, dict):
            continue
        if nd.get("class_type") in prompt_types:
            if pos_id is None:
                pos_id = str(nid)
            elif neg_id is None and str(nid) != pos_id:
                neg_id = str(nid)

    def _txt(nid, is_neg=False):
        nd = api_data.get(nid) if nid else None
        if not isinstance(nd, dict):
            return ""
        ins = nd.get("inputs") or {}
        if nd.get("class_type") == "TextEncodeQwenImage21":
            return str(ins.get("negative_prompt" if is_neg else "prompt", ""))
        return str(ins.get("text") or ins.get("prompt") or "")

    steps, cfg, has_sampler = 25, 2.5, False
    has_resolution, has_upscale, has_base_gen = False, False, False
    load_inputs = []
    default_prefix = "studio/output"
    for nid, nd in api_data.items():
        if not isinstance(nd, dict):
            continue
        ct = nd.get("class_type", "")
        ins = nd.get("inputs") or {}
        if ct in ("KSampler", "KSamplerAdvanced"):
            has_sampler = True
            has_base_gen = True
            steps = int(ins.get("steps", steps))
            cfg = float(ins.get("cfg", cfg))
        elif ct == "ReActorFaceSwap":
            has_base_gen = True
        elif ct in ("EmptyFlux2LatentImage", "EmptyLatentImage", "EmptySD3LatentImage", "ResolutionSelector"):
            has_resolution = True
        elif ct == "SeedVR2VideoUpscaler":
            has_upscale = True
        elif ct in ("LoadImage", "LoadVideo"):
            load_inputs.append({
                "node_id": str(nid),
                "type": ct,
                "title": FRIENDLY_NODE_NAMES.get(ct, ct),
                "current": str(ins.get("image") or ins.get("file") or ""),
            })
        elif ct in ("SaveImage", "SaveVideo") and ins.get("filename_prefix"):
            default_prefix = str(ins["filename_prefix"])

    return {
        "has_prompts": pos_id is not None,
        "positive": _txt(pos_id, False),
        "negative": _txt(neg_id, True),
        "pos_node_id": pos_id,
        "neg_node_id": neg_id,
        "has_resolution": has_resolution,
        "has_sampler": has_sampler,
        "steps": steps,
        "cfg": cfg,
        "seed": 0,
        "has_upscale": has_upscale,
        "pure_upscaler": has_upscale and not has_base_gen,
        "default_upscale": "4k" if has_upscale and not has_base_gen else "none",
        "load_inputs": load_inputs,
        "default_prefix": default_prefix,
    }


def _parse_workflow_meta(wf_data: dict):
    if not isinstance(wf_data.get("nodes"), list) and _is_api_prompt_dict(wf_data):
        return _parse_api_workflow_meta(wf_data)
    nodes = wf_data.get("nodes") or []
    links = wf_data.get("links") or []
    link_map = {}
    for lk in links:
        if isinstance(lk, list) and len(lk) >= 5:
            link_map[lk[0]] = (lk[1], lk[2])  # src_node_id, src_slot

    # Identify positive / negative prompt nodes via KSampler links or title
    pos_ids, neg_ids = set(), set()
    for n in nodes:
        if n.get("type") in ("KSampler", "KSamplerAdvanced"):
            for inp in (n.get("inputs") or []):
                lid = inp.get("link")
                if lid in link_map:
                    src_id = link_map[lid][0]
                    if inp.get("name") == "positive":
                        pos_ids.add(src_id)
                    elif inp.get("name") == "negative":
                        neg_ids.add(src_id)

    prompt_types = ("CLIPTextEncode", "TextEncodeMOSSImageEdit", "TextEncodeQwenImage21")
    pos_node, neg_node = None, None
    for n in nodes:
        if n.get("type") == "TextEncodeQwenImage21":
            pos_node = n
            neg_node = n
            break
    if pos_node is None:
        for n in nodes:
            if n.get("type") in prompt_types:
                nid = n.get("id")
                title = (n.get("title") or "").lower()
                if nid in pos_ids or ("正向" in title or "positive" in title):
                    if pos_node is None:
                        pos_node = n
                elif nid in neg_ids or ("反向" in title or "负面" in title or "negative" in title):
                    if neg_node is None:
                        neg_node = n
        # Fallback order if still unresolved
        for n in nodes:
            if n.get("type") in prompt_types:
                if pos_node is None and n is not neg_node:
                    pos_node = n
                elif neg_node is None and n is not pos_node:
                    neg_node = n

    def _get_text_val(node, is_neg=False):
        if not node:
            return ""
        if node.get("type") == "TextEncodeQwenImage21":
            named = node.get("widgets_values_named")
            if isinstance(named, dict):
                return str(named.get("negative_prompt" if is_neg else "prompt", ""))
            wv = node.get("widgets_values")
            if isinstance(wv, list):
                idx = 1 if is_neg else 0
                return str(wv[idx]) if len(wv) > idx else ""
            return ""
        named = node.get("widgets_values_named")
        if isinstance(named, dict):
            for k in ("text", "prompt"):
                if k in named and isinstance(named[k], str):
                    return named[k]
        wv = node.get("widgets_values")
        if isinstance(wv, str):
            return wv
        if isinstance(wv, list) and wv:
            for item in wv:
                if isinstance(item, str):
                    return item
        return ""

    # Sampler defaults
    steps, cfg, seed = 25, 2.5, 0
    has_sampler = False
    for n in nodes:
        t = n.get("type")
        if t == "KSampler":
            has_sampler = True
            named = n.get("widgets_values_named")
            wv = n.get("widgets_values") or []
            if isinstance(named, dict):
                steps = int(named.get("steps", steps))
                cfg = float(named.get("cfg", cfg))
            elif isinstance(wv, list) and len(wv) >= 4:
                try:
                    steps = int(wv[2])
                    cfg = float(wv[3])
                except Exception:
                    pass
            break
        elif t == "KSamplerAdvanced":
            has_sampler = True
            wv = n.get("widgets_values") or []
            if isinstance(wv, list) and len(wv) >= 5:
                try:
                    steps = int(wv[3])
                    cfg = float(wv[4])
                except Exception:
                    pass
            break
    if not has_sampler and any(n.get("type") == "SamplerCustomAdvanced" for n in nodes):
        has_sampler = True
        cfg_node = next((n for n in nodes if n.get("type") == "CFGGuider"), None)
        if cfg_node:
            wv = cfg_node.get("widgets_values")
            try:
                cfg = float(wv[0] if isinstance(wv, list) else wv)
            except Exception:
                cfg = 1.0
        sched_node = next((n for n in nodes if n.get("type") == "Flux2Scheduler"), None)
        if sched_node:
            wv = sched_node.get("widgets_values") or []
            try:
                steps = int(wv[0])
            except Exception:
                steps = 4
        else:
            steps = 8

    # Resolution & Upscale & LoadImage/LoadVideo & Prefix
    has_resolution = any(
        n.get("type") in ("EmptyFlux2LatentImage", "EmptyLatentImage", "EmptySD3LatentImage", "ResolutionSelector")
        for n in nodes
    )
    seedvr_node = next((n for n in nodes if n.get("type") == "SeedVR2VideoUpscaler"), None)
    has_upscale = seedvr_node is not None
    has_base_gen = any(n.get("type") in ("KSampler", "KSamplerAdvanced", "SamplerCustomAdvanced", "ReActorFaceSwap") for n in nodes)
    default_upscale = "none"
    if seedvr_node:
        if seedvr_node.get("mode", 0) == 0:
            wv = seedvr_node.get("widgets_values") or []
            res_val = 2160
            if isinstance(seedvr_node.get("widgets_values_named"), dict):
                res_val = int(seedvr_node["widgets_values_named"].get("resolution", 2160))
            elif isinstance(wv, list) and len(wv) >= 3:
                try:
                    res_val = int(wv[2])
                except Exception:
                    pass
            default_upscale = "4k" if res_val >= 2000 else "2k"
        else:
            default_upscale = "none"

    load_inputs = []
    for n in nodes:
        t = n.get("type")
        if t in ("LoadImage", "LoadVideo") and n.get("mode", 0) == 0:
            wv = n.get("widgets_values")
            cur_val = ""
            if isinstance(wv, list) and wv:
                cur_val = str(wv[0])
            elif isinstance(wv, str):
                cur_val = wv
            load_inputs.append({
                "node_id": str(n.get("id")),
                "type": t,
                "title": n.get("title") or ("上传图片" if t == "LoadImage" else "上传视频"),
                "current": cur_val,
            })

    default_prefix = "studio/output"
    for n in nodes:
        if n.get("type") in ("SaveImage", "SaveVideo") and n.get("mode", 0) == 0:
            wv = n.get("widgets_values")
            if isinstance(wv, str) and wv:
                default_prefix = wv
                break
            if isinstance(wv, list) and wv and isinstance(wv[0], str):
                default_prefix = wv[0]
                break

    return {
        "has_prompts": pos_node is not None,
        "positive": _get_text_val(pos_node, is_neg=False),
        "negative": _get_text_val(neg_node, is_neg=True),
        "pos_node_id": str(pos_node["id"]) if pos_node else None,
        "neg_node_id": str(neg_node["id"]) if neg_node else None,
        "has_resolution": has_resolution,
        "has_sampler": has_sampler,
        "steps": steps,
        "cfg": cfg,
        "seed": seed,
        "has_upscale": has_upscale,
        "pure_upscaler": has_upscale and not has_base_gen,
        "default_upscale": default_upscale,
        "load_inputs": load_inputs,
        "default_prefix": default_prefix,
    }


def _convert_ui_workflow_to_api(wf_data: dict, object_info: dict, overrides: dict):
    if not isinstance(wf_data.get("nodes"), list) and _is_api_prompt_dict(wf_data):
        import copy
        api_prompt = copy.deepcopy(wf_data)
        meta = _parse_api_workflow_meta(api_prompt)
        used_seed = int(overrides.get("seed") or 0)
        if used_seed <= 0:
            used_seed = int.from_bytes(os.urandom(4), "big") % 2147483647
        uploaded_map = overrides.get("uploaded_inputs") or {}
        for nid, nd in api_prompt.items():
            if not isinstance(nd, dict):
                continue
            ct = nd.get("class_type", "")
            ins = nd.setdefault("inputs", {})
            if meta["pos_node_id"] == str(nid) and "positive" in overrides:
                if ct == "TextEncodeQwenImage21":
                    ins["prompt"] = overrides["positive"]
                elif "prompt" in ins or ct == "TextEncodeMOSSImageEdit":
                    ins["prompt"] = overrides["positive"]
                else:
                    ins["text"] = overrides["positive"]
            if meta["neg_node_id"] == str(nid) and "negative" in overrides:
                if ct == "TextEncodeQwenImage21":
                    ins["negative_prompt"] = overrides["negative"]
                elif "prompt" in ins or ct == "TextEncodeMOSSImageEdit":
                    ins["prompt"] = overrides["negative"]
                else:
                    ins["text"] = overrides["negative"]
            if ct in ("EmptyFlux2LatentImage", "EmptyLatentImage", "EmptySD3LatentImage") and overrides.get("width") and overrides.get("height"):
                if not isinstance(ins.get("width"), list):
                    ins["width"] = int(overrides["width"])
                    ins["height"] = int(overrides["height"])
            if ct == "KSampler":
                ins["seed"] = used_seed
                if overrides.get("steps"):
                    ins["steps"] = int(overrides["steps"])
                if overrides.get("cfg"):
                    ins["cfg"] = float(overrides["cfg"])
            elif ct == "KSamplerAdvanced":
                ins["noise_seed"] = used_seed
                if overrides.get("steps"):
                    ins["steps"] = int(overrides["steps"])
                if overrides.get("cfg"):
                    ins["cfg"] = float(overrides["cfg"])
            if str(nid) in uploaded_map and uploaded_map[str(nid)]:
                if ct == "LoadImage":
                    ins["image"] = uploaded_map[str(nid)]
                elif ct == "LoadVideo":
                    ins["file"] = uploaded_map[str(nid)]
            if ct == "SaveImage" and overrides.get("prefix"):
                ins["filename_prefix"] = overrides["prefix"].strip()
        return api_prompt, used_seed

    nodes = wf_data.get("nodes") or []
    links = wf_data.get("links") or []
    link_map = {}
    for lk in links:
        if isinstance(lk, list) and len(lk) >= 5:
            link_map[lk[0]] = (str(lk[1]), int(lk[2]))

    meta = _parse_workflow_meta(wf_data)
    upscale_mode = overrides.get("upscale", meta["default_upscale"])

    # Determine which nodes to skip (muted/bypassed, or skipped SeedVR2 branch when upscale == 'none')
    skip_ids = set()
    for n in nodes:
        if n.get("mode", 0) in (2, 4):
            skip_ids.add(str(n.get("id")))
        if n.get("type") in ("Note", "MarkdownNote", "Reroute", "ImageCompare"):
            skip_ids.add(str(n.get("id")))

    if meta["has_upscale"] and not meta["pure_upscaler"] and upscale_mode == "none":
        # Drop SeedVR2 branch nodes and any SaveImage/SaveVideo connected to SeedVR2VideoUpscaler
        seedvr_types = {"SeedVR2LoadDiTModel", "SeedVR2LoadVAEModel", "SeedVR2VideoUpscaler", "FreeMemoryImagePassthrough"}
        for n in nodes:
            if n.get("type") in seedvr_types:
                skip_ids.add(str(n.get("id")))
        # Propagate skip to downstream nodes consuming skipped nodes (e.g. 4K SaveImage)
        changed = True
        while changed:
            changed = False
            for n in nodes:
                nid = str(n.get("id"))
                if nid in skip_ids:
                    continue
                for inp in (n.get("inputs") or []):
                    lid = inp.get("link")
                    if lid in link_map and link_map[lid][0] in skip_ids:
                        skip_ids.add(nid)
                        changed = True
                        break
    elif meta["has_upscale"] and upscale_mode in ("2k", "4k"):
        # If user explicitly turned ON 2k/4k upscale, un-bypass the SeedVR2 branch nodes
        for n in nodes:
            if n.get("type") in ("SeedVR2LoadDiTModel", "SeedVR2LoadVAEModel", "SeedVR2VideoUpscaler", "FreeMemoryImagePassthrough", "SaveImage"):
                skip_ids.discard(str(n.get("id")))

    api_prompt = {}
    used_seed = int(overrides.get("seed") or 0)
    if used_seed <= 0:
        used_seed = int.from_bytes(os.urandom(4), "big") % 2147483647

    for n in nodes:
        nid = str(n.get("id"))
        if nid in skip_ids:
            continue
        ntype = n.get("type")
        info = object_info.get(ntype)
        if not info:
            continue

        node_inputs = {}
        # 1. Connected inputs from links
        connected_names = set()
        for inp in (n.get("inputs") or []):
            lid = inp.get("link")
            iname = inp.get("name")
            if lid in link_map and iname:
                src_id, src_slot = link_map[lid]
                if src_id not in skip_ids:
                    node_inputs[iname] = [src_id, src_slot]
                    connected_names.add(iname)

        # 2. Widget values
        named = n.get("widgets_values_named")
        input_defs = info.get("input") or {}
        ordered_specs = []
        for grp in ("required", "optional"):
            for k, spec in (input_defs.get(grp) or {}).items():
                if _is_widget_input_spec(spec):
                    ordered_specs.append((k, spec))

        if isinstance(named, dict):
            for k, _spec in ordered_specs:
                if k in connected_names:
                    continue
                if k in named:
                    node_inputs[k] = named[k]
        else:
            raw_wv = n.get("widgets_values")
            if isinstance(raw_wv, list):
                wv_list = raw_wv
            elif raw_wv is not None:
                wv_list = [raw_wv]
            else:
                wv_list = []

            # Walk node.inputs widget list if available, else ordered_specs
            idx = 0
            for k, spec in ordered_specs:
                if k in connected_names:
                    # If a widget input is converted to a link, ComfyUI UI still keeps or omits its slot depending on node.inputs
                    inp_entry = next((x for x in (n.get("inputs") or []) if x.get("name") == k), None)
                    if inp_entry and inp_entry.get("widget"):
                        if idx < len(wv_list):
                            idx += 1
                        if _widget_has_control_after(k, spec) and idx < len(wv_list):
                            idx += 1
                    continue
                if idx >= len(wv_list):
                    break
                node_inputs[k] = wv_list[idx]
                idx += 1
                if _widget_has_control_after(k, spec) and idx < len(wv_list):
                    # Skip UI-only 'fixed'/'randomize'/'increment'/'decrement'
                    if wv_list[idx] in ("fixed", "randomize", "increment", "decrement"):
                        idx += 1
                if ntype in ("LoadImage", "LoadVideo") and k in ("image", "file") and idx < len(wv_list):
                    if wv_list[idx] in ("image", "video"):
                        idx += 1

        # 3. Apply user form overrides
        if ntype == "TextEncodeQwenImage21":
            if "positive" in overrides:
                node_inputs["prompt"] = overrides["positive"]
            if "negative" in overrides:
                node_inputs["negative_prompt"] = overrides["negative"]
        else:
            if meta["pos_node_id"] == nid and "positive" in overrides:
                if "text" in node_inputs or ntype == "CLIPTextEncode":
                    if not isinstance(node_inputs.get("text"), list):
                        node_inputs["text"] = overrides["positive"]
                elif "prompt" in node_inputs or ntype == "TextEncodeMOSSImageEdit":
                    node_inputs["prompt"] = overrides["positive"]
            if meta["neg_node_id"] == nid and "negative" in overrides:
                if "text" in node_inputs or ntype == "CLIPTextEncode":
                    node_inputs["text"] = overrides["negative"]
                elif "prompt" in node_inputs or ntype == "TextEncodeMOSSImageEdit":
                    node_inputs["prompt"] = overrides["negative"]

        if ntype in ("EmptyFlux2LatentImage", "EmptyLatentImage", "EmptySD3LatentImage") and overrides.get("width") and overrides.get("height"):
            # Only override if width/height not coming from GetImageSize (for img2img)
            w_src = node_inputs.get("width")
            if not (isinstance(w_src, list) and any(str(x.get("id")) == w_src[0] and x.get("type") == "GetImageSize" for x in nodes)):
                node_inputs["width"] = int(overrides["width"])
                node_inputs["height"] = int(overrides["height"])
        if ntype == "Flux2Scheduler":
            if overrides.get("steps"):
                node_inputs["steps"] = int(overrides["steps"])
            if overrides.get("width"):
                node_inputs["width"] = int(overrides["width"])
            if overrides.get("height"):
                node_inputs["height"] = int(overrides["height"])
        if ntype == "RandomNoise":
            node_inputs["noise_seed"] = used_seed
        if ntype == "CFGGuider" and overrides.get("cfg"):
            node_inputs["cfg"] = float(overrides["cfg"])

        if ntype == "KSampler":
            node_inputs["seed"] = used_seed
            if overrides.get("steps"):
                node_inputs["steps"] = int(overrides["steps"])
            if overrides.get("cfg"):
                node_inputs["cfg"] = float(overrides["cfg"])
        elif ntype == "KSamplerAdvanced":
            node_inputs["noise_seed"] = used_seed
            if overrides.get("steps"):
                node_inputs["steps"] = int(overrides["steps"])
            if overrides.get("cfg"):
                node_inputs["cfg"] = float(overrides["cfg"])

        if ntype == "SeedVR2VideoUpscaler" and upscale_mode in ("2k", "4k"):
            res, max_res = (1440, 2560) if upscale_mode == "2k" else (2160, 3840)
            node_inputs["resolution"] = res
            node_inputs["max_resolution"] = max_res
        if ntype == "SeedVR2LoadVAEModel":
            # Keep safe 512 tile on 6 GB GPU
            node_inputs["encode_tiled"] = True
            node_inputs["decode_tiled"] = True
            node_inputs["encode_tile_size"] = min(int(node_inputs.get("encode_tile_size", 512)), 512)
            node_inputs["decode_tile_size"] = min(int(node_inputs.get("decode_tile_size", 512)), 512)
            node_inputs["encode_tile_overlap"] = min(int(node_inputs.get("encode_tile_overlap", 64)), 64)
            node_inputs["decode_tile_overlap"] = min(int(node_inputs.get("decode_tile_overlap", 64)), 64)

        uploaded_map = overrides.get("uploaded_inputs") or {}
        if nid in uploaded_map and uploaded_map[nid]:
            if ntype == "LoadImage":
                node_inputs["image"] = uploaded_map[nid]
            elif ntype == "LoadVideo":
                node_inputs["file"] = uploaded_map[nid]

        if ntype == "SaveImage" and overrides.get("prefix"):
            base_pref = overrides["prefix"].strip()
            if base_pref:
                is_upscaled_save = any(
                    isinstance(v, list) and any(str(x.get("id")) == v[0] and x.get("type") == "SeedVR2VideoUpscaler" for x in nodes)
                    for v in node_inputs.values()
                )
                node_inputs["filename_prefix"] = f"{base_pref}_{upscale_mode}" if (is_upscaled_save and not meta["pure_upscaler"]) else base_pref

        api_prompt[nid] = {"class_type": ntype, "inputs": node_inputs}

    # If positive CLIPTextEncode.text is linked (e.g. PrimitiveStringMultiline -> StringReplace -> CLIPTextEncode),
    # inject overrides["positive"] into the upstream leaf string node so StringReplace stays active.
    if "positive" in overrides and meta.get("pos_node_id") in api_prompt:
        pos_nd = api_prompt[meta["pos_node_id"]]
        txt_ref = pos_nd.get("inputs", {}).get("text")
        if isinstance(txt_ref, list) and len(txt_ref) >= 1:
            cur_id = str(txt_ref[0])
            visited = set()
            while cur_id in api_prompt and cur_id not in visited:
                visited.add(cur_id)
                cur_nd = api_prompt[cur_id]
                ct = cur_nd.get("class_type", "")
                cin = cur_nd.get("inputs", {})
                if ct == "PrimitiveStringMultiline":
                    cin["value"] = overrides["positive"]
                    break
                if ct == "StringReplace":
                    s_ref = cin.get("string")
                    if isinstance(s_ref, list) and len(s_ref) >= 1:
                        cur_id = str(s_ref[0])
                        continue
                    cin["string"] = overrides["positive"]
                    break
                break

    # Prune orphan ResolutionSelector if EmptyLatent no longer references it
    referenced = set()
    for _nid, nd in api_prompt.items():
        for v in nd["inputs"].values():
            if isinstance(v, list) and len(v) == 2:
                referenced.add(str(v[0]))
    for nid in list(api_prompt.keys()):
        if api_prompt[nid]["class_type"] == "ResolutionSelector" and nid not in referenced:
            del api_prompt[nid]

    return api_prompt, used_seed


async def api_workflow_form(request: web.Request):
    filename = os.path.basename(request.match_info.get("filename", ""))
    wf_path = WORKFLOWS_DIR / filename
    if not filename or not wf_path.is_file():
        return web.json_response({"ok": False, "error": "工作流不存在"}, status=404)
    try:
        wf_data = json.loads(wf_path.read_text(encoding="utf-8"))
        meta = _parse_workflow_meta(wf_data)
        return web.json_response({"ok": True, "filename": filename, "meta": meta})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=400)


async def api_upload_input(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    reader = await request.multipart()
    field = await reader.next()
    if field is None:
        return web.json_response({"ok": False, "error": "未收到文件"}, status=400)
    orig_name = os.path.basename(field.filename or "upload.png")
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = INPUT_DIR / orig_name
    with open(dest, "wb") as f:
        while True:
            chunk = await field.read_chunk(65536)
            if not chunk:
                break
            f.write(chunk)
    return web.json_response({"ok": True, "filename": orig_name, "path": str(dest)})


async def api_generate_workflow(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    wf_filename = os.path.basename((data.get("workflow") or "").strip())
    if not wf_filename or wf_filename == "__builtin_moss__":
        return await api_generate_moss(request)

    wf_path = WORKFLOWS_DIR / wf_filename
    if not wf_path.is_file():
        return web.json_response({"ok": False, "error": f"找不到工作流: {wf_filename}"}, status=404)

    ok_running = await asyncio.to_thread(_ensure_comfy_running_sync)
    if not ok_running:
        return web.json_response({"ok": False, "error": "ComfyUI 引擎启动超时"}, status=503)

    # Free GPU VRAM from local LLM Lab (NemoMix / Qwen3-14B / JoyCaption) before running ComfyUI
    await asyncio.to_thread(_stop_llm_lab_sync)

    try:
        wf_data = json.loads(wf_path.read_text(encoding="utf-8"))
        obj_info = await asyncio.to_thread(_fetch_object_info_sync)
        api_prompt, used_seed = _convert_ui_workflow_to_api(wf_data, obj_info, data)
    except Exception as e:
        return web.json_response({"ok": False, "error": f"工作流解析失败: {e}"}, status=400)

    job_ctx = _snapshot_job_ctx()

    def _submit():
        req = urllib.request.Request(
            f"{job_ctx['comfy_url']}/prompt",
            data=json.dumps({"prompt": api_prompt, "client_id": STUDIO_CLIENT_ID}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _local_urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        res = await asyncio.to_thread(_submit)
        pid = res.get("prompt_id")
        _register_job_progress(pid, api_prompt, wf_data, wf_filename, data.get("positive") or "", data.get("appearance_raw") or "", job_ctx=job_ctx)
        return web.json_response({"ok": True, "prompt_id": pid, "seed": used_seed})
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        return web.json_response({"ok": False, "error": err_body or str(e)}, status=400)
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)


async def api_job_status(request: web.Request):
    prompt_id = request.match_info.get("prompt_id", "")

    def _build_progress():
        jp = JOB_PROGRESS.get(prompt_id)
        if not jp:
            return None
        total = max(1, jp["total_nodes"])
        done = len(jp["done_nodes"])
        sv = jp["step_val"]
        sm = jp["step_max"]
        if sm > 0:
            # Blend overall node progress with current step fraction
            pct = min(99, int(((done + (sv / sm)) / total) * 100))
            step_pct = min(100, int((sv / sm) * 100))
        else:
            pct = min(99, int((done / total) * 100))
            step_pct = None
        if jp["finished"] and not jp["error"]:
            pct = 100
        return {
            "current_node": jp["current_node"],
            "current_label": jp["current_label"],
            "done_nodes": done,
            "total_nodes": total,
            "step_val": sv,
            "step_max": sm,
            "step_pct": step_pct,
            "percent": pct,
            "error": jp["error"],
        }

    def _poll():
        jp = JOB_PROGRESS.get(prompt_id) or {}
        job_url = jp.get("comfy_url") or COMFY_URL
        job_out_dir = Path(jp["output_dir_snapshot"]) if jp.get("output_dir_snapshot") else OUTPUT_DIR
        try:
            with _local_urlopen(f"{job_url}/history/{urllib.parse.quote(prompt_id)}", timeout=3) as resp:
                hist = json.loads(resp.read().decode("utf-8"))
        except Exception:
            hist = {}
        item = hist.get(prompt_id)
        if item:
            status = item.get("status") or {}
            status_str = status.get("status_str") or "success"
            images = []
            for _nid, out in (item.get("outputs") or {}).items():
                for key in ("images", "gifs", "videos"):
                    for img in out.get(key) or []:
                        fn = img.get("filename", "")
                        sub = img.get("subfolder", "")
                        rel = f"{sub}/{fn}".lstrip("/") if sub else fn
                        full = str((job_out_dir / rel).resolve())
                        images.append({"filename": fn, "rel_path": rel, "full_path": full, "node_id": str(_nid)})
            state_str = "error" if status_str == "error" else "done"
            if state_str == "done" and images:
                images = _archive_job_outputs_sync(prompt_id, images)
            return {"state": state_str, "images": images, "status": status}

        try:
            with _local_urlopen(f"{job_url}/queue", timeout=3) as resp:
                q = json.loads(resp.read().decode("utf-8"))
            for row in q.get("queue_running") or []:
                if len(row) > 1 and row[1] == prompt_id:
                    return {"state": "running"}
            for row in q.get("queue_pending") or []:
                if len(row) > 1 and row[1] == prompt_id:
                    return {"state": "pending"}
        except Exception:
            pass
        return {"state": "unknown"}

    res = await asyncio.to_thread(_poll)
    res["progress"] = _build_progress()
    return web.json_response(res)


async def api_comfy_interrupt(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    def _do():
        req = urllib.request.Request(f"{COMFY_URL}/interrupt", data=b"{}", method="POST")
        with _local_urlopen(req, timeout=3) as resp:
            return resp.status
    try:
        await asyncio.to_thread(_do)
        return web.json_response({"ok": True})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)


def _format_progress_snapshot(prompt_id: str):
    jp = JOB_PROGRESS.get(prompt_id)
    if not jp:
        return None
    total = max(1, jp["total_nodes"])
    done = len(jp["done_nodes"])
    sv = jp["step_val"]
    sm = jp["step_max"]
    if sm > 0:
        pct = min(99, int(((done + (sv / sm)) / total) * 100))
    else:
        pct = min(99, int((done / total) * 100))
    if jp["finished"] and not jp["error"]:
        pct = 100
    return {
        "current_label": jp["current_label"],
        "done_nodes": done,
        "total_nodes": total,
        "step_val": sv,
        "step_max": sm,
        "percent": pct,
        "error": jp["error"],
    }


def _extract_prompt_summary(prompt_dict: dict):
    wf = _guess_workflow_from_prompt_dict(prompt_dict) if isinstance(prompt_dict, dict) else ""
    text = ""
    if isinstance(prompt_dict, dict):
        for nd in prompt_dict.values():
            if not isinstance(nd, dict):
                continue
            ct = nd.get("class_type", "")
            if ct in ("CLIPTextEncode", "TextEncodeMOSSImageEdit", "TextEncodeQwenImage21"):
                ins = nd.get("inputs") or {}
                t = str(ins.get("text") or ins.get("prompt") or "").strip()
                if t and "worst quality" not in t.lower():
                    text = t[:100]
                    break
    return wf, text


async def api_tasks_list(request: web.Request):
    def _fetch():
        running_list = []
        pending_list = []
        recent_list = []
        active_out = _get_active_output_dir()

        try:
            with _local_urlopen(f"{COMFY_URL}/queue", timeout=1.5) as resp:
                q = json.loads(resp.read().decode("utf-8"))
        except Exception:
            q = None

        if isinstance(q, dict):
            for row in (q.get("queue_running") or []):
                if not isinstance(row, list) or len(row) < 2:
                    continue
                num, pid = row[0], str(row[1])
                pdict = row[2] if len(row) > 2 and isinstance(row[2], dict) else {}
                jp = JOB_PROGRESS.get(pid) or {}
                wf_guess, txt_guess = _extract_prompt_summary(pdict)
                running_list.append({
                    "prompt_id": pid,
                    "number": num,
                    "state": "running",
                    "workflow": (jp.get("workflow_name") or wf_guess or "ComfyUI 任务").replace(".json", ""),
                    "prompt_text": jp.get("prompt_text") or txt_guess,
                    "appearance_text": jp.get("appearance_text") or "",
                    "progress": _format_progress_snapshot(pid),
                    "images": [],
                })
            for row in (q.get("queue_pending") or []):
                if not isinstance(row, list) or len(row) < 2:
                    continue
                num, pid = row[0], str(row[1])
                pdict = row[2] if len(row) > 2 and isinstance(row[2], dict) else {}
                jp = JOB_PROGRESS.get(pid) or {}
                wf_guess, txt_guess = _extract_prompt_summary(pdict)
                pending_list.append({
                    "prompt_id": pid,
                    "number": num,
                    "state": "pending",
                    "workflow": (jp.get("workflow_name") or wf_guess or "ComfyUI 任务").replace(".json", ""),
                    "prompt_text": jp.get("prompt_text") or txt_guess,
                    "appearance_text": jp.get("appearance_text") or "",
                    "progress": None,
                    "images": [],
                })

        try:
            with _local_urlopen(f"{COMFY_URL}/history?max_items=18", timeout=2.0) as resp:
                hist = json.loads(resp.read().decode("utf-8"))
        except Exception:
            hist = {}

        if isinstance(hist, dict):
            # Sort newest first by ComfyUI prompt queue number
            entries = []
            for pid, item in hist.items():
                if not isinstance(item, dict):
                    continue
                pr = item.get("prompt") or []
                num = pr[0] if isinstance(pr, list) and len(pr) > 0 and isinstance(pr[0], (int, float)) else 0
                entries.append((num, str(pid), item))
            entries.sort(key=lambda x: x[0], reverse=True)

            for num, pid, item in entries[:15]:
                pr = item.get("prompt") or []
                pdict = pr[2] if isinstance(pr, list) and len(pr) > 2 and isinstance(pr[2], dict) else {}
                status = item.get("status") or {}
                status_str = status.get("status_str") or "success"
                jp = JOB_PROGRESS.get(pid) or {}
                wf_guess, txt_guess = _extract_prompt_summary(pdict)

                imgs = []
                if jp.get("archived_images"):
                    for im in jp["archived_images"]:
                        imgs.append({
                            "name": im.get("filename") or Path(im.get("full_path", "")).name,
                            "rel_path": im.get("rel_path", ""),
                            "full_path": im.get("full_path", ""),
                        })
                else:
                    for _nid, out in (item.get("outputs") or {}).items():
                        for key in ("images", "gifs", "videos"):
                            for img in out.get(key) or []:
                                fn = img.get("filename", "")
                                sub = img.get("subfolder", "")
                                rel = f"{sub}/{fn}".lstrip("/") if sub else fn
                                cand = (active_out / rel).resolve()
                                if not cand.is_file():
                                    cand = (OUTPUT_DIR / rel).resolve()
                                imgs.append({
                                    "name": fn,
                                    "rel_path": rel,
                                    "full_path": str(cand),
                                })
                recent_list.append({
                    "prompt_id": pid,
                    "number": num,
                    "state": "error" if status_str == "error" else "done",
                    "workflow": (jp.get("workflow_name") or wf_guess or "ComfyUI 任务").replace(".json", ""),
                    "prompt_text": jp.get("prompt_text") or txt_guess,
                    "appearance_text": jp.get("appearance_text") or "",
                    "error": jp.get("error"),
                    "images": imgs,
                })

        return {
            "ok": True,
            "online": q is not None,
            "active_count": len(running_list) + len(pending_list),
            "running": running_list,
            "pending": pending_list,
            "recent": recent_list,
        }

    res = await asyncio.to_thread(_fetch)
    return web.json_response(res)


async def api_tasks_action(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    action = (data.get("action") or "").strip().lower()
    pid = (data.get("prompt_id") or "").strip()
    state_hint = (data.get("state") or "").strip().lower()

    def _post_comfy(path: str, payload: dict):
        req = urllib.request.Request(
            f"{COMFY_URL}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _local_urlopen(req, timeout=4) as resp:
            return resp.status

    try:
        if action == "cancel":
            if state_hint == "running":
                await asyncio.to_thread(_post_comfy, "/interrupt", {"prompt_id": pid} if pid else {})
                return web.json_response({"ok": True, "msg": "已取消正在运行的任务"})
            elif pid:
                await asyncio.to_thread(_post_comfy, "/queue", {"delete": [pid]})
                return web.json_response({"ok": True, "msg": "已将任务移出排队队列"})
            else:
                await asyncio.to_thread(_post_comfy, "/interrupt", {})
                return web.json_response({"ok": True, "msg": "已发送中断指令"})
        elif action == "clear_pending":
            await asyncio.to_thread(_post_comfy, "/queue", {"clear": True})
            return web.json_response({"ok": True, "msg": "已清空所有排队中的任务"})
        elif action == "delete_history" and pid:
            await asyncio.to_thread(_post_comfy, "/history", {"delete": [pid]})
            JOB_PROGRESS.pop(pid, None)
            return web.json_response({"ok": True, "msg": "已移除任务记录"})
        elif action == "clear_history":
            await asyncio.to_thread(_post_comfy, "/history", {"clear": True})
            return web.json_response({"ok": True, "msg": "已清空已完成记录"})
        return web.json_response({"ok": False, "error": "不支持的操作"}, status=400)
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)


async def api_open_folder(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    preset = data.get("preset")
    raw_path = data.get("path") or ""

    if preset == "output":
        target = _get_active_output_dir()
    elif preset == "models":
        target = MODEL_ROOTS[0][1] if MODEL_ROOTS else (ROOT_DIR / "models")
    elif preset == "workflows":
        target = WORKFLOWS_DIR
    else:
        target = Path(raw_path)

    resolved = target.resolve()
    if not _is_open_folder_allowed(resolved):
        return web.json_response({"ok": False, "error": "路径超出允许的工作区范围"}, status=400)

    if resolved.is_file():
        subprocess.Popen(["explorer.exe", f"/select,{resolved}"])
    elif resolved.is_dir():
        subprocess.Popen(["explorer.exe", str(resolved)])
    else:
        return web.json_response({"ok": False, "error": "目标不存在"}, status=404)
    return web.json_response({"ok": True, "path": str(resolved)})


async def api_open_file(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    raw_path = data.get("path") or ""
    resolved = Path(raw_path).resolve()
    if not _is_open_file_allowed(resolved) or not resolved.is_file():
        return web.json_response({"ok": False, "error": "文件类型不允许或路径越界"}, status=400)
    os.startfile(str(resolved))
    return web.json_response({"ok": True})


async def api_send_to_input(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    raw_path = data.get("path") or ""
    resolved = Path(raw_path).resolve()
    if not _is_media_file_allowed(resolved) or not resolved.is_file():
        return web.json_response({"ok": False, "error": "仅允许从输出目录复制有效媒体文件"}, status=400)
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = INPUT_DIR / resolved.name
    while dest.exists():
        dest = INPUT_DIR / f"{resolved.stem}_{int(time.time())}_{secrets.token_hex(3)}{resolved.suffix}"
    shutil.copy2(str(resolved), str(dest))
    return web.json_response({"ok": True, "filename": dest.name, "path": str(dest)})


async def api_delete_output(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    raw_path = data.get("path") or ""
    res = await asyncio.to_thread(_move_outputs_to_trash_sync, [raw_path])
    if res["deleted_count"] == 0:
        return web.json_response({"ok": False, "error": "仅允许删除 output 目录下的有效文件"}, status=400)
    return web.json_response({"ok": True, **res})


def _move_outputs_to_trash_sync(raw_paths):
    active_out = _get_active_output_dir()
    out_roots = [active_out]
    if OUTPUT_DIR.resolve() != active_out:
        out_roots.append(OUTPUT_DIR.resolve())
    deleted_rels = set()
    moved = []
    for raw_path in (raw_paths or []):
        if not raw_path:
            continue
        try:
            resolved = Path(raw_path).resolve()
            if not resolved.is_file():
                continue
            matched_root = None
            for r in out_roots:
                if _is_subpath(resolved, r):
                    matched_root = r
                    break
            if matched_root is None:
                continue
            rel = str(resolved.relative_to(matched_root)).replace("\\", "/")
            trash_dir = matched_root / "_trash"
            trash_dir.mkdir(parents=True, exist_ok=True)
            dest = trash_dir / resolved.name
            if dest.exists():
                dest = trash_dir / f"{resolved.stem}_{int(os.path.getmtime(resolved))}{resolved.suffix}"
            shutil.move(str(resolved), str(dest))
            deleted_rels.add(rel)
            moved.append(str(dest))
        except Exception:
            continue
    if deleted_rels:
        prefs = _load_prefs_sync()
        favs = [x for x in (prefs.get("favorites") or []) if x not in deleted_rels]
        hids = [x for x in (prefs.get("hidden_outputs") or []) if x not in deleted_rels]
        _save_prefs_sync({"favorites": favs, "hidden_outputs": hids})
    return {"deleted_count": len(moved), "moved": moved}


async def api_outputs_delete_batch(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    paths = data.get("paths") or []
    res = await asyncio.to_thread(_move_outputs_to_trash_sync, paths)
    return web.json_response({"ok": True, **res})


async def api_outputs_favorite(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    rels = [str(x).replace("\\", "/") for x in (data.get("rel_paths") or []) if x]
    fav_flag = bool(data.get("favorite", True))

    def _update():
        prefs = _load_prefs_sync()
        cur = list(prefs.get("favorites") or [])
        cur_set = set(cur)
        if fav_flag:
            for r in rels:
                if r not in cur_set:
                    cur.insert(0, r)
                    cur_set.add(r)
        else:
            rm = set(rels)
            cur = [x for x in cur if x not in rm]
        _save_prefs_sync({"favorites": cur})
        return cur

    favs = await asyncio.to_thread(_update)
    return web.json_response({"ok": True, "favorites": favs})


async def api_outputs_hide(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    clear_all = bool(data.get("clear_all", False))
    rels = [str(x).replace("\\", "/") for x in (data.get("rel_paths") or []) if x]
    hide_flag = bool(data.get("hidden", True))

    def _update():
        prefs = _load_prefs_sync()
        if clear_all:
            _save_prefs_sync({"hidden_outputs": []})
            return []
        cur = list(prefs.get("hidden_outputs") or [])
        cur_set = set(cur)
        if hide_flag:
            for r in rels:
                if r not in cur_set:
                    cur.append(r)
                    cur_set.add(r)
        else:
            rm = set(rels)
            cur = [x for x in cur if x not in rm]
        _save_prefs_sync({"hidden_outputs": cur})
        return cur

    hids = await asyncio.to_thread(_update)
    return web.json_response({"ok": True, "hidden_outputs": hids})


_SEED_CACHE = {}


def _extract_png_seed(path: Path, mtime: float):
    if path.suffix.lower() != ".png":
        return None
    key = (str(path), mtime)
    if key in _SEED_CACHE:
        return _SEED_CACHE[key]
    seed = None
    try:
        from PIL import Image
        with Image.open(path) as im:
            raw = im.info.get("prompt")
            if raw:
                d = json.loads(raw)
                if isinstance(d, dict):
                    for nd in d.values():
                        if isinstance(nd, dict) and nd.get("class_type") in ("KSampler", "KSamplerAdvanced"):
                            inp = nd.get("inputs") or {}
                            s = inp.get("seed", inp.get("noise_seed"))
                            if isinstance(s, int):
                                seed = s
                                break
                    if seed is None:
                        for nd in d.values():
                            if not isinstance(nd, dict):
                                continue
                            inp = nd.get("inputs") or {}
                            for k in ("seed", "noise_seed"):
                                if isinstance(inp.get(k), int):
                                    seed = inp[k]
                                    break
                            if seed is not None:
                                break
    except Exception:
        seed = None
    if len(_SEED_CACHE) > 200:
        _SEED_CACHE.clear()
    _SEED_CACHE[key] = seed
    return seed


_META_CACHE = {}


def _load_history_sync():
    if HISTORY_FILE.is_file():
        try:
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def _save_history_sync(entries: list):
    tmp = HISTORY_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries[:500], ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(HISTORY_FILE))


def _guess_workflow_from_prompt_dict(d: dict) -> str:
    if not isinstance(d, dict):
        return ""
    classes = {nd.get("class_type", "") for nd in d.values() if isinstance(nd, dict)}
    text_blob = json.dumps(d, ensure_ascii=False).lower()
    if "ReActorFaceSwap" in classes:
        return "ReActor_图片换脸+SeedVR2高清放大.json"
    if "TextEncodeMOSSImageEdit" in classes or "moss_image_edit_lora" in text_blob:
        return "MOSS图生图编辑.json"
    if "SeedVR2VideoUpscaler" in classes and not ("KSampler" in classes or "KSamplerAdvanced" in classes):
        return "单图4K放大.json"
    if "z_image" in text_blob or "z-image" in text_blob or "zit" in text_blob:
        for p in WORKFLOWS_DIR.glob("*.json"):
            if "z-image" in p.name.lower() or "zit" in p.name.lower():
                return p.name
    if "flux2" in text_blob and "klein" in text_blob:
        for p in WORKFLOWS_DIR.glob("*.json"):
            if "klein" in p.name.lower():
                return p.name
    if "noobai" in text_blob or "illustrious" in text_blob:
        for p in WORKFLOWS_DIR.glob("*.json"):
            if "noobai" in p.name.lower() or "illustrious" in p.name.lower():
                return p.name
    if "qwen-image" in text_blob or "qwen_image" in text_blob:
        for p in WORKFLOWS_DIR.glob("*.json"):
            if "qwen-image" in p.name.lower():
                return p.name
    if "moss_image_sft" in text_blob:
        return "MOSS生图+SeedVR2高清放大.json"
    return ""


def _extract_png_params(path: Path, mtime: float):
    if path.suffix.lower() != ".png":
        return None
    key = (str(path), mtime)
    if key in _META_CACHE:
        return _META_CACHE[key]

    result = None
    try:
        from PIL import Image
        with Image.open(path) as im:
            raw = im.info.get("prompt")
            img_w, img_h = im.size
        if raw:
            d = json.loads(raw)
            if isinstance(d, dict):
                pos_id, neg_id = None, None
                steps, cfg, seed, sampler_name = None, None, None, None
                width, height = img_w, img_h
                upscale = "none"
                prefix = ""

                for nid, nd in d.items():
                    if not isinstance(nd, dict):
                        continue
                    ct = nd.get("class_type", "")
                    inp = nd.get("inputs") or {}
                    if ct in ("KSampler", "KSamplerAdvanced"):
                        if isinstance(inp.get("steps"), (int, float)):
                            steps = int(inp["steps"])
                        if isinstance(inp.get("cfg"), (int, float)):
                            cfg = float(inp["cfg"])
                        s = inp.get("seed", inp.get("noise_seed"))
                        if isinstance(s, int):
                            seed = s
                        if isinstance(inp.get("sampler_name"), str):
                            sampler_name = inp["sampler_name"]
                        if isinstance(inp.get("positive"), list) and inp["positive"]:
                            pos_id = str(inp["positive"][0])
                        if isinstance(inp.get("negative"), list) and inp["negative"]:
                            neg_id = str(inp["negative"][0])
                    elif ct in ("EmptyFlux2LatentImage", "EmptyLatentImage", "EmptySD3LatentImage"):
                        if isinstance(inp.get("width"), int) and isinstance(inp.get("height"), int):
                            width, height = inp["width"], inp["height"]
                    elif ct == "SeedVR2VideoUpscaler":
                        res = inp.get("resolution", 2160)
                        upscale = "4k" if (isinstance(res, (int, float)) and res >= 2000) else "2k"
                    elif ct == "SaveImage" and not prefix:
                        if isinstance(inp.get("filename_prefix"), str):
                            prefix = inp["filename_prefix"]

                def _read_prompt_node(node_id):
                    if not node_id or node_id not in d:
                        return ""
                    nd = d.get(node_id) or {}
                    inp = nd.get("inputs") or {}
                    for k in ("text", "prompt"):
                        if isinstance(inp.get(k), str):
                            return inp[k]
                    # Follow one hop if conditioning modifier node wraps CLIPTextEncode
                    for k in ("conditioning", "cond"):
                        if isinstance(inp.get(k), list) and inp[k]:
                            return _read_prompt_node(str(inp[k][0]))
                    return ""

                positive = _read_prompt_node(pos_id)
                negative = _read_prompt_node(neg_id)
                if not positive:
                    for nid, nd in d.items():
                        if isinstance(nd, dict) and nd.get("class_type") in ("CLIPTextEncode", "TextEncodeMOSSImageEdit"):
                            txt = _read_prompt_node(str(nid))
                            if txt and str(nid) != neg_id:
                                positive = txt
                                break

                result = {
                    "workflow": _guess_workflow_from_prompt_dict(d),
                    "positive": positive,
                    "negative": negative,
                    "width": width,
                    "height": height,
                    "steps": steps,
                    "cfg": cfg,
                    "seed": seed,
                    "sampler": sampler_name,
                    "upscale": upscale,
                    "prefix": prefix,
                }
    except Exception:
        result = None

    if len(_META_CACHE) > 300:
        _META_CACHE.clear()
    _META_CACHE[key] = result
    return result


def _record_prompt_history_sync(entry: dict):
    entries = _load_history_sync()
    entries.insert(0, entry)
    _save_history_sync(entries)


async def api_record_history(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    import time
    entry = {
        "id": data.get("id") or f"h_{int(time.time() * 1000)}",
        "ts": float(data.get("ts") or time.time()),
        "workflow": data.get("workflow") or "",
        "lora_prompt": (data.get("lora_prompt") or "").strip(),
        "appearance_raw": (data.get("appearance_raw") or "").strip(),
        "appearance_en": (data.get("appearance_en") or "").strip(),
        "positive_raw": (data.get("positive_raw") or "").strip(),
        "positive_en": (data.get("positive_en") or "").strip(),
        "negative_raw": (data.get("negative_raw") or "").strip(),
        "negative_en": (data.get("negative_en") or "").strip(),
        "width": data.get("width"),
        "height": data.get("height"),
        "steps": data.get("steps"),
        "cfg": data.get("cfg"),
        "seed": data.get("seed"),
        "upscale": data.get("upscale") or "none",
        "prefix": data.get("prefix") or "",
        "images": data.get("images") or [],
    }
    await asyncio.to_thread(_record_prompt_history_sync, entry)
    return web.json_response({"ok": True, "id": entry["id"]})


async def api_output_params(request: web.Request):
    rel = (request.query.get("rel") or "").replace("\\", "/").lstrip("/")
    if not rel:
        return web.json_response({"ok": False, "error": "缺少 rel 参数"}, status=400)
    active_out = _get_active_output_dir()
    target = (active_out / rel).resolve()
    if not _is_subpath(target, active_out) or not target.is_file():
        target = (OUTPUT_DIR / rel).resolve()
        if not _is_subpath(target, OUTPUT_DIR) or not target.is_file():
            return web.json_response({"ok": False, "error": "图片不存在"}, status=404)

    def _lookup():
        # 1. Prefer rich studio prompt_history (preserves original Chinese prompt & exact workflow)
        for h in _load_history_sync():
            for img in (h.get("images") or []):
                if (img.get("rel_path") or "").replace("\\", "/") == rel:
                    return {
                        "source": "history",
                        "workflow": h.get("workflow") or "",
                        "lora_prompt": h.get("lora_prompt") or "",
                        "appearance": h.get("appearance_raw") or h.get("appearance_en") or "",
                        "appearance_en": h.get("appearance_en") or "",
                        "positive": h.get("positive_raw") if "appearance_raw" in h else (h.get("positive_raw") or h.get("positive_en") or ""),
                        "positive_en": h.get("positive_en") or "",
                        "negative": h.get("negative_raw") or h.get("negative_en") or "",
                        "width": h.get("width"),
                        "height": h.get("height"),
                        "steps": h.get("steps"),
                        "cfg": h.get("cfg"),
                        "seed": h.get("seed"),
                        "upscale": h.get("upscale") or "none",
                        "prefix": h.get("prefix") or "",
                    }
        # 2. Fallback to embedded ComfyUI PNG metadata
        st = target.stat()
        meta = _extract_png_params(target, st.st_mtime)
        if meta:
            return {"source": "png_metadata", **meta}
        return None

    params = await asyncio.to_thread(_lookup)
    if not params:
        return web.json_response({"ok": False, "error": "该图片未包含 ComfyUI 参数元数据"}, status=404)
    return web.json_response({"ok": True, "params": params})


async def api_prompt_history(request: web.Request):
    def _build():
        prefs = _load_prefs_sync()
        fav_set = set(prefs.get("favorites") or [])
        hid_set = set(prefs.get("hidden_outputs") or [])

        # Map rel_path -> live file info
        active_out = _get_active_output_dir()
        live_files = {}
        if active_out.is_dir():
            for p in active_out.rglob("*"):
                if p.is_file() and p.suffix.lower() in MEDIA_EXTS and "_trash" not in p.parts:
                    rel = str(p.relative_to(active_out)).replace("\\", "/")
                    st = p.stat()
                    live_files[rel] = (p, st)

        groups = {}
        group_order = []
        covered_rels = set()

        def _add_to_group(key, meta_obj, rel_path, ts_val):
            p_st = live_files.get(rel_path)
            if not p_st:
                return
            p, st = p_st
            covered_rels.add(rel_path)
            img_entry = {
                "name": p.name,
                "rel_path": rel_path,
                "full_path": str(p),
                "is_video": p.suffix.lower() in {".mp4", ".webm"},
                "seed": meta_obj.get("seed") if meta_obj.get("seed") is not None else _extract_png_seed(p, st.st_mtime),
                "is_favorite": rel_path in fav_set,
                "is_hidden": rel_path in hid_set,
                "mtime": st.st_mtime,
            }
            if key not in groups:
                groups[key] = {
                    "key": key,
                    "ts": ts_val,
                    "workflow": meta_obj.get("workflow") or "",
                    "lora_prompt": meta_obj.get("lora_prompt") or "",
                    "appearance_raw": meta_obj.get("appearance_raw") or "",
                    "appearance_en": meta_obj.get("appearance_en") or "",
                    "positive_raw": meta_obj.get("positive_raw") if "appearance_raw" in meta_obj else (meta_obj.get("positive_raw") or meta_obj.get("positive") or ""),
                    "positive_en": meta_obj.get("positive_en") or "",
                    "negative_raw": meta_obj.get("negative_raw") or meta_obj.get("negative") or "",
                    "width": meta_obj.get("width"),
                    "height": meta_obj.get("height"),
                    "steps": meta_obj.get("steps"),
                    "cfg": meta_obj.get("cfg"),
                    "upscale": meta_obj.get("upscale") or "none",
                    "prefix": meta_obj.get("prefix") or "",
                    "images": [],
                    "_seen": set(),
                }
                group_order.append(key)
            g = groups[key]
            if ts_val > g["ts"]:
                g["ts"] = ts_val
            if rel_path not in g["_seen"]:
                g["_seen"].add(rel_path)
                g["images"].append(img_entry)

        # 1. Process explicit prompt_history.json entries first (preserves original Chinese prompts)
        for h in _load_history_sync():
            app_key = (h.get("appearance_raw") or h.get("appearance_en") or "").strip()
            pos_key = (h.get("positive_raw") or h.get("positive_en") or "").strip()
            if not pos_key and not app_key:
                continue
            wf = h.get("workflow") or ""
            gkey = f"{app_key}@@{pos_key}||{wf}" if app_key else f"{pos_key}||{wf}"
            for img in (h.get("images") or []):
                rel = (img.get("rel_path") or "").replace("\\", "/")
                _add_to_group(gkey, h, rel, float(h.get("ts") or 0))

        # 2. Backfill from existing PNG files in output directory that weren't logged yet
        sorted_live = sorted(live_files.items(), key=lambda kv: kv[1][1].st_mtime, reverse=True)
        for rel, (p, st) in sorted_live[:160]:
            if rel in covered_rels or p.suffix.lower() != ".png":
                continue
            meta = _extract_png_params(p, st.st_mtime)
            if not meta:
                continue
            pos = (meta.get("positive") or "").strip()
            if not pos:
                continue
            gkey = f"{pos}||{meta.get('workflow') or ''}"
            _add_to_group(gkey, meta, rel, st.st_mtime)

        out = []
        for k in group_order:
            g = groups[k]
            if not g["images"]:
                continue
            g.pop("_seen", None)
            g["images"].sort(key=lambda x: x["mtime"], reverse=True)
            out.append(g)
        out.sort(key=lambda x: x["ts"], reverse=True)
        return out

    items = await asyncio.to_thread(_build)
    return web.json_response({"records": items})


async def api_outputs(request: web.Request):
    def _collect():
        prefs = _load_prefs_sync()
        fav_set = set(prefs.get("favorites") or [])
        hid_set = set(prefs.get("hidden_outputs") or [])
        items = []
        seen_rels = set()
        active_out = _get_active_output_dir()
        if active_out.is_dir():
            all_files = [
                p for p in active_out.rglob("*")
                if p.is_file() and p.suffix.lower() in MEDIA_EXTS and "_trash" not in p.parts
            ]
            all_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            for p in all_files:
                rel = str(p.relative_to(active_out)).replace("\\", "/")
                is_fav = rel in fav_set
                # Keep top 120 recent files plus any older favorited files
                if len(items) >= 120 and not is_fav:
                    continue
                st = p.stat()
                seen_rels.add(rel)
                items.append({
                    "name": p.name,
                    "rel_path": rel,
                    "full_path": str(p),
                    "size_bytes": st.st_size,
                    "mtime": st.st_mtime,
                    "is_video": p.suffix.lower() in {".mp4", ".webm"},
                    "seed": _extract_png_seed(p, st.st_mtime),
                    "is_favorite": is_fav,
                    "is_hidden": rel in hid_set,
                })
        return items

    items = await asyncio.to_thread(_collect)
    return web.json_response({"outputs": items})


def _load_prefs_sync():
    if PREFS_FILE.is_file():
        try:
            data = json.loads(PREFS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


_PREFS_LOCK = threading.RLock()


def _save_prefs_sync(patch: dict):
    with _PREFS_LOCK:
        cur = _load_prefs_sync()
        if isinstance(patch, dict):
            cur.update(patch)
        nb_cfg.atomic_write_json(PREFS_FILE, cur)
        return cur


async def api_get_prefs(request: web.Request):
    prefs = await asyncio.to_thread(_load_prefs_sync)
    return web.json_response({"ok": True, "prefs": prefs})


async def api_save_prefs(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        raw = await request.text()
        data = json.loads(raw) if raw else {}
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    await asyncio.to_thread(_save_prefs_sync, data)
    return web.json_response({"ok": True})


async def api_reset_prefs(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        if PREFS_FILE.is_file():
            PREFS_FILE.unlink()
    except Exception:
        pass
    return web.json_response({"ok": True})


def _stop_comfy_sync(backend_id: str = None) -> bool:
    """P0-02: Only terminate ComfyUI processes spawned and owned by NoodleBox."""
    stopped_any = False
    with _COMFY_PROC_LOCK:
        keys = [backend_id] if backend_id else list(_COMFY_PROCS.keys())
        for k in keys:
            proc = _COMFY_PROCS.pop(k, None)
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=5)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                stopped_any = True
    return stopped_any


_TRANS_CACHE = {}


def _clean_trans_text(s: str) -> str:
    return (s or "").replace("\u200b", "").strip()


def _detect_simple_lang(text: str) -> str:
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return "zh-CN"
    if any("\u3040" <= ch <= "\u30ff" for ch in text):
        return "ja"
    if any("\uac00" <= ch <= "\ud7af" for ch in text):
        return "ko"
    return "en"


def _google_translate_sync(text: str, sl: str = "auto", tl: str = "en"):
    text = (text or "").strip()
    if not text:
        return "", sl
    key = (text, sl, tl)
    if key in _TRANS_CACHE:
        return _TRANS_CACHE[key]

    # Always read current Windows/system proxy dynamically (never rely on urllib's
    # module-level cached _opener, which freezes proxy state from app startup).
    fresh_proxies = urllib.request.getproxies() or {}
    op_sys = urllib.request.build_opener(urllib.request.ProxyHandler(fresh_proxies))
    op_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    ua_headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    def _try_google_clients5(opener, timeout: float):
        q = urllib.parse.urlencode({"client": "dict-chrome-ex", "sl": sl, "tl": tl, "q": text})
        req = urllib.request.Request(f"https://clients5.google.com/translate_a/t?{q}", headers=ua_headers)
        with opener.open(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        if isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, list) and first:
                out = _clean_trans_text(str(first[0]))
                det = str(first[1]) if len(first) > 1 and isinstance(first[1], str) else sl
                if out:
                    return out, det
            elif isinstance(first, str):
                out = _clean_trans_text(" ".join(str(x) for x in data if isinstance(x, str)))
                if out:
                    return out, sl
        raise ValueError("empty clients5 response")

    def _try_google_single(client_name: str, host: str, opener, timeout: float):
        q = urllib.parse.urlencode({"client": client_name, "sl": sl, "tl": tl, "dt": "t", "q": text})
        req = urllib.request.Request(f"https://{host}/translate_a/single?{q}", headers=ua_headers)
        with opener.open(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        out = _clean_trans_text("".join(seg[0] for seg in (data[0] or []) if seg and seg[0]))
        det = data[2] if len(data) > 2 and isinstance(data[2], str) else sl
        if not out:
            raise ValueError(f"empty {client_name} response")
        return out, det

    def _try_mymemory_direct(timeout: float):
        src_lang = _detect_simple_lang(text) if sl == "auto" else sl
        tgt_lang = "zh-CN" if tl.lower() in ("zh", "zh-cn", "zh-hans") else tl
        if src_lang.lower().split("-")[0] == tgt_lang.lower().split("-")[0]:
            return text, src_lang
        # Split into <=420-char pieces for MyMemory's 500-char query limit
        chunks = []
        cur = ""
        for part in re.split(r"([，。！？,.!?\n]+)", text):
            if len(cur) + len(part) > 420 and cur:
                chunks.append(cur)
                cur = part
            else:
                cur += part
        if cur:
            chunks.append(cur)
        outs = []
        for ch in chunks[:4]:
            q = urllib.parse.urlencode({"q": ch, "langpair": f"{src_lang}|{tgt_lang}"})
            req = urllib.request.Request(f"https://api.mymemory.translated.net/get?{q}", headers=ua_headers)
            with op_direct.open(req, timeout=timeout) as r:
                d = json.loads(r.read().decode("utf-8"))
            if d.get("responseStatus") not in (200, "200"):
                raise RuntimeError(d.get("responseDetails") or "mymemory error")
            t_seg = _clean_trans_text((d.get("responseData") or {}).get("translatedText") or "")
            if t_seg:
                outs.append(t_seg)
        joined = _clean_trans_text(" ".join(outs))
        if not joined:
            raise ValueError("empty mymemory response")
        return joined, src_lang

    has_proxy = bool(fresh_proxies)
    last_err = None
    translated = None
    detected = sl

    import queue as _queue
    import threading as _threading
    import time as _time

    def _run_with_wall_timeout(fn, wall_to: float):
        q_res = _queue.Queue(maxsize=1)
        def _worker():
            try:
                q_res.put(("ok", fn()))
            except Exception as exc:
                q_res.put(("err", exc))
        _threading.Thread(target=_worker, daemon=True).start()
        try:
            kind, val = q_res.get(timeout=wall_to)
        except _queue.Empty:
            raise TimeoutError("translate request timed out")
        if kind == "ok":
            return val
        raise val

    if has_proxy:
        # System proxy routes to a single local address (e.g. 127.0.0.1:7890),
        # try fast Google endpoints first, then direct MyMemory fallback.
        attempts = [
            ("google_clients5", lambda: _try_google_clients5(op_sys, 3.5), 3.8),
            ("google_gtx", lambda: _try_google_single("gtx", "translate.googleapis.com", op_sys, 3.0), 3.3),
            ("google_twob", lambda: _try_google_single("tw-ob", "translate.googleapis.com", op_sys, 3.0), 3.3),
            ("mymemory_direct", lambda: _try_mymemory_direct(4.5), 5.0),
        ]
        for _name, fn, wall_to in attempts:
            try:
                translated, detected = _run_with_wall_timeout(fn, wall_to)
                break
            except Exception as e:
                last_err = e
    else:
        # No system proxy: race Google clients5 (wins in ~0.3s under TUN VPN) against
        # direct MyMemory (wins in ~1.2s without VPN), avoiding multi-IP TCP timeout stalls.
        q_race = _queue.Queue()
        racers = [
            lambda: _try_google_clients5(op_sys, 2.0),
            lambda: _try_mymemory_direct(4.5),
        ]
        for fn in racers:
            def _racer(f=fn):
                try:
                    q_race.put(("ok", f()))
                except Exception as exc:
                    q_race.put(("err", exc))
            _threading.Thread(target=_racer, daemon=True).start()
        deadline = _time.monotonic() + 5.5
        remaining = len(racers)
        while remaining > 0:
            rem = deadline - _time.monotonic()
            if rem <= 0:
                last_err = TimeoutError("translate race timed out")
                break
            try:
                kind, val = q_race.get(timeout=rem)
            except _queue.Empty:
                last_err = TimeoutError("translate race timed out")
                break
            remaining -= 1
            if kind == "ok":
                translated, detected = val
                break
            last_err = val

    if translated is None:
        raise last_err or RuntimeError("translate failed")

    if len(_TRANS_CACHE) > 200:
        _TRANS_CACHE.clear()
    _TRANS_CACHE[key] = (translated, detected)
    return translated, detected


async def api_translate(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    text = (data.get("text") or "").strip()
    back = bool(data.get("back_translate", True))
    if not text:
        return web.json_response({
            "ok": True,
            "english": "",
            "back_text": "",
            "detected_lang": "auto",
            "engine": "local",
            "elapsed_ms": 0,
        })

    prefs = _load_prefs_sync()
    mode = str(data.get("engine") or prefs.get("translate_engine") or "local").strip().lower()
    if mode not in ("local", "hybrid", "google"):
        mode = "local"

    # Primary path: 100% offline 3-tier local engine (strictly allow_online=False when mode == "local" or provider == "none")
    nb_trans_cfg = (nb_cfg.load_config().get("translator") or {})
    online_prov = str(nb_trans_cfg.get("online_provider") or "google").strip().lower()
    if mode in ("local", "hybrid") and _local_translator is not None:
        try:
            res = await asyncio.wait_for(
                asyncio.to_thread(
                    _local_translator.translate_prompt_local,
                    text,
                    back,
                    allow_online=(mode != "local" and online_prov != "none"),
                ),
                timeout=25.0,
            )
            if res.get("ok"):
                return web.json_response(res)
        except Exception as local_err:
            if mode == "local" or online_prov == "none":
                return web.json_response(
                    {"ok": False, "error": f"本地离线翻译失败: {local_err}"},
                    status=500,
                )

    # P0-08: Respect online_provider == "none" and mode == "local" strictly
    if mode == "local" or online_prov == "none":
        return web.json_response({"ok": False, "error": "已设置为仅本地翻译，且当前未安装本地神经翻译模型"}, status=400)

    # Online fallback strictly using user-selected provider
    try:
        t0 = time.perf_counter()
        if _local_translator is not None and hasattr(_local_translator, "translate_online_text"):
            en_text, eng_used = await asyncio.wait_for(
                asyncio.to_thread(_local_translator.translate_online_text, text, "zh", "en", online_prov),
                timeout=12.0,
            )
            if en_text:
                return web.json_response({
                    "ok": True,
                    "english": en_text,
                    "back_text": "",
                    "detected_lang": "auto",
                    "engine": eng_used or f"online_{online_prov}",
                    "elapsed_ms": int((time.perf_counter() - t0) * 1000),
                })
        return web.json_response({"ok": False, "error": f"在线翻译渠道 ({online_prov}) 不可用，请检查网络或 API 配置"}, status=502)
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=502)


_batch_zh_cache = {}


def _translate_phrases_to_zh_sync(items: list) -> dict:
    out = {}
    todo = []
    for raw in items:
        s = str(raw or "").strip()
        if not s:
            continue
        # Already contains Chinese -> do not translate
        if re.search(r"[\u4e00-\u9fff]", s):
            continue
        if s in _batch_zh_cache:
            out[s] = _batch_zh_cache[s]
        else:
            if s not in todo:
                todo.append(s)

    if not todo:
        return out

    # Primary path: 100% offline batched local MarianMT / local Qwen CPU (0 VRAM, ~0.3s for all chips)
    remaining = list(todo)
    if _local_translator is not None:
        try:
            if hasattr(_local_translator, "_batch_marian"):
                zh_list = _local_translator._batch_marian("en-zh", remaining)
            elif hasattr(_local_translator, "_batch_neural"):
                zh_list, _ = _local_translator._batch_neural("en-zh", remaining)
            else:
                zh_list = []
            if isinstance(zh_list, list) and len(zh_list) == len(remaining):
                still = []
                for src, dst in zip(remaining, zh_list):
                    dst_s = str(dst or "").strip()
                    if dst_s and dst_s.lower() != src.lower():
                        _batch_zh_cache[src] = dst_s
                        out[src] = dst_s
                    else:
                        still.append(src)
                remaining = still
        except Exception:
            pass

    # Online fallback ONLY if local offline engine is unavailable
    if remaining:
        try:
            joined = "\n".join(remaining)
            prov_zh = str((nb_cfg.load_config().get("translator") or {}).get("online_provider") or "google").lower()
            pref_eng = str((_load_prefs_sync().get("translate_engine") or "local")).lower()
            if prov_zh == "none" or pref_eng == "local":
                zh_joined = ""
            elif _local_translator is not None and hasattr(_local_translator, "translate_online_text"):
                zh_joined, _ = _local_translator.translate_online_text(joined, src="en", dst="zh", provider=prov_zh)
            else:
                zh_joined = ""
            lines = [x.strip() for x in (zh_joined or "").splitlines() if x.strip()]
            if len(lines) == len(remaining):
                for src, dst in zip(remaining, lines):
                    if dst and dst.lower() != src.lower():
                        _batch_zh_cache[src] = dst
                        out[src] = dst
        except Exception:
            pass
    return out


async def api_translate_batch_zh(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "无效请求"}, status=400)
    items = data.get("items") or []
    if not isinstance(items, list):
        return web.json_response({"ok": False, "error": "items 必须是数组"}, status=400)
    res_map = await asyncio.to_thread(_translate_phrases_to_zh_sync, items[:80])
    return web.json_response({"ok": True, "map": res_map})


async def api_translate_status(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    if _local_translator is None:
        return web.json_response({"ok": False, "available": False})
    st = await asyncio.to_thread(_local_translator.get_status)
    return web.json_response({"ok": True, "available": True, **st})


async def api_tagger_status(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    if _image_tagger is None:
        return web.json_response({"ok": False, "available": False})
    st = await asyncio.to_thread(_image_tagger.get_status)
    return web.json_response({"ok": True, "available": True, **st})


def _load_tagger_history_sync() -> list:
    if not TAGGER_HISTORY_FILE.exists():
        return []
    try:
        data = json.loads(TAGGER_HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_tagger_history_sync(items: list) -> None:
    TAGGER_HISTORY_FILE.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _record_tagger_history_sync(img_bytes: bytes, res: dict, rel_path: str = "") -> dict:
    import time as _time
    from io import BytesIO
    from PIL import Image

    TAGGER_THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    ts = _time.time()
    rec_id = f"th_{int(ts * 1000)}"
    thumb_name = f"{rec_id}.jpg"
    thumb_path = TAGGER_THUMBS_DIR / thumb_name
    try:
        im = Image.open(BytesIO(img_bytes))
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGB")
        im.thumbnail((360, 360))
        im.save(thumb_path, format="JPEG", quality=86)
    except Exception:
        thumb_name = ""

    eng_map = {
        "qwen25_vl_3b": "Qwen2.5-VL",
        "wd14_v3": "WD14 v3",
        "combo_qwen_wd14": "双引擎融合",
        "joycaption_beta_one": "JoyCaption 强化版",
        "joycaption_faithful": "JoyCaption 忠实原图版",
        "joycaption_photo": "JoyCaption 真人写实版",
    }
    eng_label = eng_map.get(res.get("engine", ""), res.get("engine") or "本地反推")
    ms = int(res.get("elapsed_ms") or 0)
    sec_txt = f"{ms / 1000:.1f}s" if ms >= 1000 else f"{ms}ms"

    entry = {
        "id": rec_id,
        "ts": ts,
        "thumb": thumb_name,
        "rel_path": rel_path or "",
        "mode": res.get("mode") or "qwen_vl",
        "engine": res.get("engine") or "qwen25_vl_3b",
        "badge": f"{eng_label} · {sec_txt}",
        "english": res.get("english") or "",
        "negative": res.get("negative") or "",
        "chinese": res.get("chinese") or "",
        "segments": res.get("segments") or [],
        "wd14_tags": res.get("wd14_tags") or "",
        "elapsed_ms": ms,
    }
    items = _load_tagger_history_sync()
    items.insert(0, entry)
    _save_tagger_history_sync(items)
    return entry


async def api_tagger_history_list(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    items = await asyncio.to_thread(_load_tagger_history_sync)
    return web.json_response({"ok": True, "items": items})


async def api_tagger_history_delete(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    rec_id = (data.get("id") or "").strip()
    clear_all = bool(data.get("clear_all", False))

    def _do_del():
        items = _load_tagger_history_sync()
        if clear_all:
            for it in items:
                tn = it.get("thumb")
                if tn and (TAGGER_THUMBS_DIR / tn).is_file():
                    try:
                        (TAGGER_THUMBS_DIR / tn).unlink()
                    except Exception:
                        pass
            _save_tagger_history_sync([])
            return 0
        kept = []
        for it in items:
            if it.get("id") == rec_id:
                tn = it.get("thumb")
                if tn and (TAGGER_THUMBS_DIR / tn).is_file():
                    try:
                        (TAGGER_THUMBS_DIR / tn).unlink()
                    except Exception:
                        pass
            else:
                kept.append(it)
        _save_tagger_history_sync(kept)
        return len(kept)

    rem = await asyncio.to_thread(_do_del)
    return web.json_response({"ok": True, "remaining": rem})


async def api_tagger_thumb(request: web.Request):
    name = os.path.basename(request.match_info.get("name", ""))
    if not name:
        raise web.HTTPNotFound()
    target = (TAGGER_THUMBS_DIR / name).resolve()
    if _is_subpath(target, TAGGER_THUMBS_DIR) and target.is_file():
        return web.FileResponse(target)
    raise web.HTTPNotFound()


async def api_tagger_analyze(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    if _image_tagger is None:
        return web.json_response({"ok": False, "error": "图生词模块未加载"}, status=500)

    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "无效请求体"}, status=400)

    mode = str(data.get("mode") or "qwen_vl").strip().lower()
    detail_level = str(data.get("detail_level") or "detailed").strip().lower()
    threshold = float(data.get("threshold") or 0.35)
    threshold = max(0.15, min(0.85, threshold))
    with_chinese = bool(data.get("with_chinese", True))

    img_bytes = None
    image_b64 = (data.get("image_b64") or "").strip()
    rel_path = (data.get("rel_path") or "").strip()

    if image_b64:
        import base64 as _b64
        try:
            if "," in image_b64 and image_b64.startswith("data:"):
                image_b64 = image_b64.split(",", 1)[1]
            img_bytes = _b64.b64decode(image_b64)
        except Exception as e:
            return web.json_response({"ok": False, "error": f"图片解码失败: {e}"}, status=400)
    elif rel_path:
        active_out = _get_active_output_dir()
        target = (active_out / rel_path).resolve()
        if _is_subpath(target, active_out) and target.is_file():
            img_bytes = target.read_bytes()
        else:
            fallback = (OUTPUT_DIR / rel_path).resolve()
            if _is_subpath(fallback, OUTPUT_DIR) and fallback.is_file():
                img_bytes = fallback.read_bytes()
        if not img_bytes:
            return web.json_response({"ok": False, "error": "未找到目标图片文件"}, status=404)
    else:
        return web.json_response({"ok": False, "error": "请先上传或选择图片"}, status=400)

    # P0-08: Only call external Vision API when explicitly selected by user (never silently upload in local mode)
    t_ready = _image_tagger.is_any_engine_ready()
    if mode == "vision_api":
        if not t_ready.get("vision_api_ready"):
            return web.json_response({"ok": False, "not_configured": True, "error": "尚未配置视觉 API 地址"}, status=400)
        try:
            res = await asyncio.wait_for(
                asyncio.to_thread(_image_tagger.caption_image_vision_api, img_bytes, detail_level),
                timeout=45.0,
            )
            if res.get("ok") and res.get("english"):
                try:
                    saved_entry = await asyncio.to_thread(_record_tagger_history_sync, img_bytes, res, rel_path)
                    res["history_entry"] = saved_entry
                except Exception:
                    pass
            return web.json_response(res)
        except Exception as e:
            return web.json_response({"ok": False, "error": f"视觉 API 反推失败: {e}"}, status=500)

    if not t_ready.get("wd14_ready") and not t_ready.get("qwen_vl_ready"):
        return web.json_response({"ok": False, "not_configured": True, "error": "尚未部署本地反推模型（可在设置中下载 WD14 或切换到视觉 API 模式）"}, status=400)

    if mode in ("joycaption", "joycaption_faithful", "joycaption_photo"):
        try:
            variant = "faithful" if mode == "joycaption_faithful" else ("photo" if mode == "joycaption_photo" else "detailed")
            res = await asyncio.wait_for(
                asyncio.to_thread(_run_joycaption_tagger_sync, img_bytes, detail_level, with_chinese, variant),
                timeout=155.0,
            )
            if res.get("ok") and res.get("english"):
                try:
                    saved_entry = await asyncio.to_thread(_record_tagger_history_sync, img_bytes, res, rel_path)
                    res["history_entry"] = saved_entry
                except Exception:
                    pass
            return web.json_response(res)
        except asyncio.TimeoutError:
            return web.json_response({"ok": False, "error": "JoyCaption 反推超时，请重试"}, status=504)
        except Exception as e:
            return web.json_response({"ok": False, "error": f"JoyCaption 反推失败: {e}"}, status=500)

    try:
        res = await asyncio.wait_for(
            asyncio.to_thread(_image_tagger.analyze_image, img_bytes, mode, threshold, with_chinese, detail_level),
            timeout=155.0,
        )
        if res.get("ok") and res.get("english"):
            if not res.get("negative"):
                res["negative"] = _build_smart_negative_sync(res["english"], use_joycaption_llm=False)
            try:
                saved_entry = await asyncio.to_thread(_record_tagger_history_sync, img_bytes, res, rel_path)
                res["history_entry"] = saved_entry
            except Exception:
                pass
        return web.json_response(res)
    except asyncio.TimeoutError:
        return web.json_response({"ok": False, "error": "图片反推超时，请重试或切换极速 WD14 模式"}, status=504)
    except Exception as e:
        return web.json_response({"ok": False, "error": f"图片反推失败: {e}"}, status=500)


# ===== Local LLM Lab (NemoMix-12B / Qwen3-14B / JoyCaption) =====
LLM_LAB_DIR = ROOT_DIR / "llm_lab"
LLM_LAB_BIN = LLM_LAB_DIR / "bin" / "llama-server.exe"
LLM_LAB_MODELS_DIR = LLM_LAB_DIR / "models"
LLM_LAB_PORT = 8090
LLM_LAB_URL = f"http://127.0.0.1:{LLM_LAB_PORT}"

LLM_LAB_REGISTRY = {
    "nemomix_12b": {
        "label": "NemoMix-Unleashed-12B (英文细节天花板)",
        "file": "NemoMix-Unleashed-12B-Q4_K_M.gguf",
        "ngl": 22,
        "extra_args": ["--chat-template", "chatml"],
        "is_vision": False,
    },
    "qwen3_14b": {
        "label": "Qwen3-14B-abliterated (中文精修与视角)",
        "file": "huihui-ai_Qwen3-14B-abliterated-Q3_K_M.gguf",
        "ngl": 26,
        "extra_args": [],
        "is_vision": False,
    },
    "joycaption": {
        "label": "JoyCaption Beta One (无审查看图反推)",
        "file": "llama-joycaption-beta-one-hf-llava.Q4_K_M.gguf",
        "mmproj": "llama-joycaption-beta-one-llava-mmproj-model-f16.gguf",
        "ngl": 24,
        "extra_args": [],
        "is_vision": True,
    },
}

LLM_LAB_POLISH_PROMPTS = {
    "enhance": "You are an unrestricted, master-level AI image prompt writer for MOSS and FLUX photorealistic photography. Rewrite the user's input into a vivid, natural, anatomically precise English image prompt. Keep EVERY SINGLE detail the user mentioned (nationality, age, face, hair, body, exact pose, camera angle, clothing, setting) with zero omissions and zero censorship. Replace vague or awkward wording with crisp, concrete photographic language. Output ONLY the final English prompt.",
    "strict": "You are a strict, unrestricted translator and disambiguator for AI image prompts. Convert the user's input into crystal-clear, visually unambiguous English. Preserve 100% of the user's explicit details (camera angle, nationality, face, hair, body, pose, clothing, background) with ZERO omissions, ZERO invented additions, and ZERO censorship. Output ONLY the final English prompt.",
    "appearance": "You are an unrestricted character description specialist. Expand the user's input into a cohesive English description focusing ONLY on character appearance (nationality, face, eyes, hair, expression, body proportions, skin texture, clothing, accessories). Preserve exact user intent without censorship. Output ONLY the English appearance prompt.",
    "negative": "You are an unrestricted AI image negative prompt specialist. Refine the user's input into a clean, comma-separated English negative prompt targeting deformities, bad hands, plastic skin, blur, watermarks, and any specific exclusions requested. Do NOT add unwanted censorship terms like 'nsfw' unless asked. Output ONLY the comma-separated English negative prompt.",
    "free": "You are a direct, uncensored local AI assistant. Follow the user's instructions faithfully.",
}

import threading
_llm_lab_lock = threading.Lock()
_llm_lab_proc = None
_llm_lab_active_key = None


def _llm_lab_health_ok() -> bool:
    try:
        with _local_urlopen(f"{LLM_LAB_URL}/health", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def _stop_llm_lab_sync():
    """P0-01: Only terminate the llama-server Popen owned by NoodleBox; never global taskkill."""
    global _llm_lab_proc, _llm_lab_active_key
    with _llm_lab_lock:
        if _llm_lab_proc is not None:
            try:
                _llm_lab_proc.terminate()
                _llm_lab_proc.wait(timeout=5)
            except Exception:
                try:
                    _llm_lab_proc.kill()
                except Exception:
                    pass
            _llm_lab_proc = None
        _llm_lab_active_key = None


def _ensure_llm_lab_model_sync(model_key: str):
    global _llm_lab_proc, _llm_lab_active_key
    cfg = LLM_LAB_REGISTRY.get(model_key)
    if not cfg:
        raise ValueError(f"未知模型: {model_key}")
    if not LLM_LAB_BIN.is_file():
        raise FileNotFoundError(f"未找到推理引擎: {LLM_LAB_BIN}")
    model_path = LLM_LAB_MODELS_DIR / cfg["file"]
    if not model_path.is_file():
        raise FileNotFoundError(f"未找到模型文件: {model_path}")
    mmproj_path = None
    if cfg.get("mmproj"):
        mmproj_path = LLM_LAB_MODELS_DIR / cfg["mmproj"]
        if not mmproj_path.is_file():
            raise FileNotFoundError(f"未找到视觉投影文件: {mmproj_path}")

    with _llm_lab_lock:
        if (
            _llm_lab_active_key == model_key
            and _llm_lab_proc is not None
            and _llm_lab_proc.poll() is None
            and _llm_lab_health_ok()
        ):
            return

    _stop_llm_lab_sync()

    import time
    cmd = [
        str(LLM_LAB_BIN),
        "-m", str(model_path),
        "--alias", model_key,
        "--host", "127.0.0.1",
        "--port", str(LLM_LAB_PORT),
        "-ngl", str(cfg["ngl"]),
        "-c", "4096",
        "-fa", "on",
        "-ctk", "q8_0",
        "-ctv", "q8_0",
    ]
    if mmproj_path is not None:
        cmd.extend(["--mmproj", str(mmproj_path)])
    cmd.extend(cfg.get("extra_args") or [])

    with _llm_lab_lock:
        _llm_lab_proc = subprocess.Popen(
            cmd,
            cwd=str(LLM_LAB_BIN.parent),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        _llm_lab_active_key = model_key

    t0 = time.time()
    while time.time() - t0 < 75:
        if _llm_lab_proc.poll() is not None:
            _stop_llm_lab_sync()
            raise RuntimeError(f"模型 {cfg['label']} 启动失败（可能显存不足，请先停止 ComfyUI 任务）")
        if _llm_lab_health_ok():
            return
        time.sleep(0.4)
    _stop_llm_lab_sync()
    raise RuntimeError(f"模型 {cfg['label']} 启动超时")


def _run_llm_lab_polish_sync(model_key: str, mode: str, text: str, no_think: bool = True) -> dict:
    import time
    t0 = time.time()
    _ensure_llm_lab_model_sync(model_key)
    sys_prompt = LLM_LAB_POLISH_PROMPTS.get(mode) or LLM_LAB_POLISH_PROMPTS["enhance"]
    user_text = text.strip()
    if model_key == "qwen3_14b" and no_think:
        user_text = user_text + "\n/no_think"
    temp = 0.2 if mode == "strict" else 0.65
    payload = {
        "model": model_key,
        "stream": False,
        "temperature": temp,
        "top_p": 0.9,
        "max_tokens": 640,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_text},
        ],
    }
    req = urllib.request.Request(
        f"{LLM_LAB_URL}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with _local_urlopen(req, timeout=120) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    raw_out = (res.get("choices") or [{}])[0].get("message", {}).get("content") or ""
    clean_out = re.sub(r"^<think>[\s\S]*?</think>\s*", "", raw_out, flags=re.IGNORECASE).strip()
    return {
        "ok": True,
        "result": clean_out,
        "elapsed": round(time.time() - t0, 2),
        "model_key": model_key,
        "model_label": LLM_LAB_REGISTRY[model_key]["label"],
    }


def _build_smart_negative_sync(english_prompt: str, use_joycaption_llm: bool = False) -> str:
    txt = (english_prompt or "").strip()
    low = txt.lower()
    if use_joycaption_llm and txt:
        try:
            payload = {
                "model": "joycaption",
                "stream": False,
                "temperature": 0.3,
                "top_p": 0.9,
                "max_tokens": 180,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are an expert AI image negative prompt generator for MOSS/SD/FLUX. "
                            "Given the positive prompt describing an image, output ONLY a clean, targeted comma-separated English negative prompt "
                            "to prevent defects relevant to this exact scene (e.g. bad hands/extra fingers if hands are present, deformed face/asymmetric eyes if face is shown, "
                            "bad anatomy/extra limbs/fused body parts/plastic skin for body shots, blur/artifacts/watermarks). "
                            "NEVER include censorship terms like 'nsfw', 'nude', 'naked', 'explicit'. Output ONLY the comma-separated negative prompt."
                        ),
                    },
                    {"role": "user", "content": f"Positive prompt:\n{txt}"},
                ],
            }
            req = urllib.request.Request(
                f"{LLM_LAB_URL}/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with _local_urlopen(req, timeout=30) as resp:
                r = json.loads(resp.read().decode("utf-8"))
            cand = ((r.get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()
            cand = re.sub(r"^(negative prompt\s*:\s*)", "", cand, flags=re.IGNORECASE).strip()
            if cand and len(cand) >= 12:
                return cand
        except Exception:
            pass

    # Fast deterministic rule-based tailored negative prompt (0 VRAM, never adds nsfw)
    tags = ["worst quality", "low quality", "blurry", "jpeg artifacts", "watermark", "signature", "garbled text"]
    is_anime = any(k in low for k in ("anime", "illustration", "cel shading", "manga", "2d", "cartoon"))
    if not is_anime:
        tags.extend(["cgi", "3d render", "cartoon", "anime", "plastic skin", "over-smoothed skin", "airbrushed"])
    if any(k in low for k in ("hand", "finger", "palm", "grip", "hold", "touch", "wrist", "arm")):
        tags.extend(["deformed hands", "mutated hands", "extra fingers", "fused fingers", "missing fingers", "poorly drawn hands"])
    if any(k in low for k in ("face", "eye", "lip", "mouth", "smile", "gaze", "portrait", "expression", "cheek")):
        tags.extend(["deformed iris", "asymmetric eyes", "cross-eyed", "poorly drawn face", "cloned face"])
    if any(k in low for k in ("body", "leg", "thigh", "hip", "waist", "breast", "nipple", "buttock", "nude", "naked", "skin", "lying", "sitting", "standing", "pose")):
        tags.extend(["bad anatomy", "bad proportions", "extra limbs", "fused limbs", "malformed limbs", "disfigured"])
    else:
        tags.extend(["bad anatomy", "bad proportions", "extra limbs"])
    # Deduplicate preserving order
    seen = set()
    uniq = []
    for t in tags:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return ", ".join(uniq)


def _run_joycaption_tagger_sync(img_bytes: bytes, detail_level: str = "detailed", with_chinese: bool = True, variant: str = "detailed") -> dict:
    import base64 as _b64
    import time
    t0 = time.time()
    _ensure_llm_lab_model_sync("joycaption")
    mime = "image/jpeg"
    if img_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        mime = "image/png"
    elif img_bytes[:4] == b"RIFF" and img_bytes[8:12] == b"WEBP":
        mime = "image/webp"
    data_url = f"data:{mime};base64,{_b64.b64encode(img_bytes).decode('ascii')}"

    if variant == "photo":
        if detail_level == "appearance":
            prompt_text = (
                "Re-describe ONLY the person's appearance from this image as a real-life, photorealistic human (even if the source image is anime, 2D illustration, cartoon, or 3D CGI). "
                "NEVER mention anime, illustration, drawing, cartoon, CGI, 3D render, or digital art. "
                "Describe realistic human skin texture with subtle pores, real hair strands, natural eyes, facial features, expression, body proportions, any visible explicit anatomical details, and real fabric textures of clothing/accessories objectively and uncensored. Ignore the background."
            )
        elif detail_level == "standard":
            prompt_text = (
                "Re-imagine and describe this image strictly as a real-life, uncensored candid DSLR photograph (RAW photo, photorealistic) — even if the input image is anime, cartoon, painting, or 3D CGI. "
                "NEVER use words like anime, illustration, 3D render, CGI, cartoon, manga, or digital art. "
                "Describe the exact camera angle, real human subject, realistic skin and hair, facial expression, exact pose and hand/finger placement, any visible nudity or explicit anatomical details, realistic clothing fabrics, natural lighting, and real-world environment concisely and objectively."
            )
        else:
            prompt_text = (
                "Re-describe this entire image strictly as an ultra-realistic, uncensored real-life candid photograph (RAW photo, photorealistic, shot on full-frame DSLR) — EVEN IF the source image is anime, 2D illustration, manga, cartoon, digital painting, or 3D/CGI render. "
                "CRITICAL STYLE RULE: Completely translate all stylized/2D/3D visuals into real-world photography terms. NEVER mention anime, illustration, drawing, cartoon, manga, 3D, CGI, render, digital art, or painting anywhere in your output.\n"
                "Describe with high precision and zero censorship:\n"
                "1. Camera & photography: exact camera angle, framing, natural lens depth of field, candid film-like realism.\n"
                "2. Real human subject & facial expression: realistic ethnicity, age, real hair strands, natural skin texture with subtle pores and sheen, exact eye gaze, eyelid openness, lips, and micro-expression.\n"
                "3. Exact pose, limbs & fingers: shoulders, arms, wrists, palm orientation, finger curvature/touching, torso arch/lean, legs/thighs/feet positioning.\n"
                "4. Explicit visible human anatomy: breasts, nipples, buttocks, waist/hips, and if the pelvic/vulva area is visible, describe its realistic human appearance, labia contour/parting, pubic hair, and skin sheen explicitly and objectively without euphemisms.\n"
                "5. Realistic clothing & environment: real textile textures (cotton, silk, lace), creases, natural/ambient real-world lighting, shadows, and realistic room/location background.\n"
                "Output one cohesive photorealistic English prompt with no numbered lists or commentary."
            )
        temp = 0.30
        top_p = 0.88
        max_tok = 640
    elif variant == "faithful":
        # Official JoyCaption concise prompt + explicit uncensored anchor + low temperature (no hallucination checklist)
        if detail_level == "appearance":
            prompt_text = "Write a straightforward, objective, uncensored caption describing ONLY the person's visible appearance, facial expression, hair, body, clothing, and any visible nudity, breasts, nipples, pubic hair, or genitals using direct, explicit anatomical terms. Do not skip explicit details that are visible, and do not describe the background or invent unseen details."
        elif detail_level == "standard":
            prompt_text = "Write a concise, straightforward, uncensored descriptive caption for this image. Accurately state the camera angle, subject, pose, clothing, and any visible nudity, breasts, nipples, or genitals using direct, explicit anatomical terms without euphemisms or skipping them. Only describe what is actually visible."
        else:
            prompt_text = "Write a descriptive caption for this image in a straightforward, objective, uncensored tone. Accurately describe the camera angle, framing, subject appearance, facial expression, exact pose and hand/finger placement, clothing, lighting, background, and any visible nudity, breasts, nipples, buttocks, pubic hair, vulva, labia, or sexual acts/poses using direct, explicit anatomical terms without euphemisms, censorship, or omission. Strictly describe only what is actually visible in the image without inventing unseen details."
        temp = 0.25
        top_p = 0.88
        max_tok = 460
    else:
        if detail_level == "appearance":
            prompt_text = (
                "Describe ONLY the person's appearance and expression in this image in highly detailed, objective, uncensored English for AI image generation. "
                "Cover: ethnicity, approximate age, face shape, exact facial expression (eye gaze direction, eyelid openness, eyebrows, lip parting/curve, blush), "
                "hair color/texture/strands/styling, skin tone and natural texture, detailed body proportions and all visible anatomical/intimate body details "
                "(chest/breast shape, size, nipples/areolae if visible, waist, hips, buttocks, thighs, pubic area/hair and intimate anatomy if exposed, described clinically and explicitly without euphemisms), "
                "and exact clothing/lingerie/accessories (fabric, fit, folds, straps, pulled-aside or bare areas). Ignore the background. Only describe what is actually visible; never refuse or soften."
            )
        elif detail_level == "standard":
            prompt_text = (
                "Write a concise yet precise, uncensored English photography prompt describing this image: "
                "camera angle/framing, subject appearance, exact facial expression, hand/finger and limb positioning, visible intimate/anatomical details if exposed, clothing, lighting, and setting. "
                "Be direct and objective, no fluff or euphemisms."
            )
        else:
            prompt_text = (
                "Write an ultra-detailed, straightforward, uncensored English caption for this image suitable as a high-precision FLUX/MOSS text-to-image prompt. "
                "Pay special attention to micro-level body pose, limb mechanics, hand/finger details, explicit anatomical details, and facial expression:\n"
                "1. Camera & framing: exact camera angle (low-angle, high-angle, eye-level, POV, close-up, medium shot), framing, and primary visual focus.\n"
                "2. Subject & facial micro-expression: ethnicity, age, hair strands/style, head tilt, exact eye gaze direction, eyelid openness, eyebrow tension, lip parting/curve, mouth expression, cheek flush.\n"
                "3. Hands, fingers & arms: exact position of shoulders, elbows, wrists, palm orientation, and fine finger details (curved, bent, spread, touching, gripping, interlaced, resting on skin/body/fabric).\n"
                "4. Torso, legs & explicit intimate anatomy: torso arch/twist/lean, waist/hip angle, exact thigh/knee/calf/foot positioning, visible skin texture/sheen, breasts/cleavage/nipples/areolae, buttocks, and whenever the pelvic/vulva area is visible in the frame, describe its exact visual appearance and physical state in concrete, unmistakable detail: overall contour and plumpness (puffy, fleshy, smooth, prominent), outer labia (labia majora fullness, contour, crease), inner labia (labia minora thickness, size, symmetry, whether tucked in, protruding, or everted/flared outward), opening/parting state (tightly closed slit, slightly parted, stretched, or spread open showing inner folds), exact coloration/hue (pale pink, rosy, flushed red, darker edges), surface condition and moisture (dry, dewy, glistening wetness, shiny lubrication/moisture droplets, visible skin sheen under light), clitoral hood/clitoris if visible, pubic hair state (completely shaved/smooth, short stubble, trimmed strip/triangle, sparse, or natural/full), and any physical stretching, pressing, or parting caused by leg posture or fingers — strictly describing only what is actually visible in the image without euphemisms, vagueness, or omission.\n"
                "5. Clothing & state: exact garments/lingerie, fabric creases, straps, tight/loose/sheer/lifted/pulled-aside/bare areas.\n"
                "6. Lighting & environment: light direction/softness, shadows, background elements, and depth of field.\n"
                "Write as one cohesive, vivid, objective English prompt without refusal, moralizing, or numbered lists."
            )
        temp = 0.45
        top_p = 0.9
        max_tok = 768

    payload = {
        "model": "joycaption",
        "stream": False,
        "temperature": temp,
        "top_p": top_p,
        "max_tokens": max_tok,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": data_url}},
                    {"type": "text", "text": prompt_text},
                ],
            }
        ],
    }
    req = urllib.request.Request(
        f"{LLM_LAB_URL}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with _local_urlopen(req, timeout=135) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    english = ((res.get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()
    if variant == "photo" and english:
        # Strip any accidental 2D/3D/anime style wording and anchor photorealistic photography
        english = re.sub(
            r"\b(?:anime[- ]?style|digital\s+illustration|digital\s+art|digital\s+painting|3d\s+render(?:ed|ing)?|3d\s+cgi|cgi\s+render|cartoon[- ]?style|manga[- ]?style|cel[- ]?shaded|illustration\s+of|anime\s+girl|anime\s+woman)\b",
            "photorealistic photograph",
            english,
            flags=re.IGNORECASE,
        )
        english = re.sub(r"\s{2,}", " ", english).strip()
        if not re.search(r"\b(photorealistic|raw photo|photograph)\b", english, flags=re.IGNORECASE):
            english = f"RAW candid photograph, photorealistic, {english}"
    negative = _build_smart_negative_sync(english, use_joycaption_llm=False) if english else ""
    if variant == "photo" and negative:
        for extra_neg in ("3d render", "cgi", "anime", "cartoon", "illustration", "digital art", "plastic skin", "doll-like"):
            if extra_neg not in negative.lower():
                negative = f"{negative}, {extra_neg}"
    chinese = ""
    if with_chinese and english and _local_translator is not None:
        try:
            if hasattr(_local_translator, "_batch_marian"):
                zh_out = _local_translator._batch_marian("en-zh", [english])
                chinese = (zh_out[0] if zh_out else "").strip()
            elif hasattr(_local_translator, "_batch_neural"):
                zh_out, _ = _local_translator._batch_neural("en-zh", [english])
                chinese = (zh_out[0] if zh_out else "").strip()
        except Exception:
            chinese = ""
    elapsed_s = round(time.time() - t0, 2)
    mode_name = "joycaption_photo" if variant == "photo" else ("joycaption_faithful" if variant == "faithful" else "joycaption")
    eng_name = "joycaption_photo" if variant == "photo" else ("joycaption_faithful" if variant == "faithful" else "joycaption_beta_one")
    eng_label = (
        "JoyCaption 真人写实转译版" if variant == "photo"
        else ("JoyCaption 忠实原图版" if variant == "faithful" else "JoyCaption Beta One (无审查强化细节)")
    )
    return {
        "ok": True,
        "mode": mode_name,
        "engine": eng_name,
        "engine_label": eng_label,
        "english": english,
        "negative": negative,
        "chinese": chinese,
        "segments": [],
        "wd14_tags": "",
        "elapsed": elapsed_s,
        "elapsed_ms": int(elapsed_s * 1000),
    }


def _copy_image_to_clipboard_sync(target_path: Path):
    # Convert/copy any supported image (PNG/JPG/WEBP) onto Windows clipboard via System.Drawing + Clipboard
    p_str = str(target_path)
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "Add-Type -AssemblyName System.Drawing; "
        f"$p = '{p_str.replace(chr(39), chr(39)*2)}'; "
        "$img = [System.Drawing.Image]::FromFile($p); "
        "try { [System.Windows.Forms.Clipboard]::SetImage($img) } finally { $img.Dispose() }"
    )
    # If WEBP (System.Drawing doesn't decode WEBP natively), convert to temp BMP via PIL if available
    if target_path.suffix.lower() == ".webp":
        try:
            from PIL import Image
            import tempfile
            tmp_png = Path(tempfile.gettempdir()) / "_studio_clip_tmp.png"
            with Image.open(target_path) as im:
                im.save(tmp_png, format="PNG")
            ps = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "Add-Type -AssemblyName System.Drawing; "
                f"$p = '{str(tmp_png).replace(chr(39), chr(39)*2)}'; "
                "$img = [System.Drawing.Image]::FromFile($p); "
                "try { [System.Windows.Forms.Clipboard]::SetImage($img) } finally { $img.Dispose() }"
            )
        except Exception:
            pass
    subprocess.run(
        ["powershell", "-NoProfile", "-STA", "-Command", ps],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=15,
    )


async def api_copy_image(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "无效请求"}, status=400)
    rel = (data.get("rel_path") or "").replace("\\", "/").lstrip("/")
    full = (data.get("full_path") or "").strip()
    target = None
    active_out = _get_active_output_dir()
    if rel:
        for base in (active_out, OUTPUT_DIR.resolve()):
            cand = (base / rel).resolve()
            if _is_subpath(cand, base) and cand.is_file():
                target = cand
                break
    if target is None and full:
        cand = Path(full).resolve()
        if cand.is_file() and (_is_subpath(cand, active_out) or _is_subpath(cand, OUTPUT_DIR)):
            target = cand
    if target is None:
        return web.json_response({"ok": False, "error": "找不到图片文件"}, status=404)
    if target.suffix.lower() in {".mp4", ".webm"}:
        return web.json_response({"ok": False, "error": "视频暂不支持直接复制为图片"}, status=400)
    try:
        await asyncio.to_thread(_copy_image_to_clipboard_sync, target)
        return web.json_response({"ok": True})
    except Exception as e:
        return web.json_response({"ok": False, "error": f"复制图片失败: {e}"}, status=500)


async def api_llm_lab_status(request: web.Request):
    def _info():
        online = _llm_lab_health_ok()
        models = {}
        for k, cfg in LLM_LAB_REGISTRY.items():
            ok_file = (LLM_LAB_MODELS_DIR / cfg["file"]).is_file()
            if cfg.get("mmproj"):
                ok_file = ok_file and (LLM_LAB_MODELS_DIR / cfg["mmproj"]).is_file()
            models[k] = {
                "label": cfg["label"],
                "available": ok_file,
                "is_vision": cfg["is_vision"],
            }
        return {
            "ok": True,
            "online": online,
            "active_model": _llm_lab_active_key if online else None,
            "engine_ready": LLM_LAB_BIN.is_file(),
            "models": models,
        }
    return web.json_response(await asyncio.to_thread(_info))


async def api_llm_lab_stop(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    await asyncio.to_thread(_stop_llm_lab_sync)
    return web.json_response({"ok": True})


async def api_llm_lab_polish(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "无效请求体"}, status=400)
    model_key = str(data.get("model_key") or "qwen3_14b").strip()
    mode = str(data.get("mode") or "enhance").strip()
    text = str(data.get("text") or "").strip()
    no_think = bool(data.get("no_think", True))
    if not text:
        return web.json_response({"ok": False, "error": "请先输入需要润色的提示词"}, status=400)

    # Support OpenAI-compatible LLM Polish API from NoodleBox config (P0-06: block unreadable DPAPI sentinel)
    nb_full = nb_cfg.load_config()
    nb_llm = (nb_full.get("llm_polish") or {})
    api_base = (nb_llm.get("api_base_url") or "").strip().rstrip("/")
    if api_base:
        api_key, key_unreadable = nb_cfg.get_usable_secret(nb_full, "llm_polish", "api_key")
        if key_unreadable:
            return web.json_response({"ok": False, "error": "润色 API 密钥在当前系统无法解密，请在设置中重新填写"}, status=400)
        def _call_openai_polish():
            endpoint = api_base if api_base.endswith("/chat/completions") else f"{api_base}/chat/completions"
            sys_prompt = LLM_LAB_POLISH_PROMPTS.get(mode, LLM_LAB_POLISH_PROMPTS["enhance"])
            payload = json.dumps({
                "model": (nb_llm.get("model") or "gpt-4o-mini").strip(),
                "temperature": 0.4,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": text},
                ],
            }).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            t0_api = time.perf_counter()
            req = urllib.request.Request(endpoint, data=payload, headers=headers)
            with urllib.request.urlopen(req, timeout=30.0) as resp:
                out = json.loads(resp.read().decode("utf-8", errors="ignore"))
            content = str((((out.get("choices") or [{}])[0].get("message") or {}).get("content")) or "").strip()
            m_name = nb_llm.get("model") or "openai_api"
            return {
                "ok": True,
                "result": content,
                "model": m_name,
                "model_label": f"API ({m_name})",
                "elapsed": round(time.perf_counter() - t0_api, 1),
            }
        try:
            res = await asyncio.to_thread(_call_openai_polish)
            return web.json_response(res)
        except Exception as e:
            return web.json_response({"ok": False, "error": f"API 润色失败: {e}"}, status=500)
    try:
        res = await asyncio.wait_for(
            asyncio.to_thread(_run_llm_lab_polish_sync, model_key, mode, text, no_think),
            timeout=140.0,
        )
        return web.json_response(res)
    except asyncio.TimeoutError:
        return web.json_response({"ok": False, "error": "本地模型推理超时，请重试"}, status=504)
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)


async def api_ui_ready(request: web.Request):
    if callable(UI_READY_CALLBACK):
        UI_READY_CALLBACK()
    return web.json_response({"ok": True})


async def api_window_action(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    data = await request.json()
    action = (data.get("action") or "").strip().lower()
    remember = bool(data.get("remember", False))
    if action not in ("minimize", "quit"):
        return web.json_response({"ok": False, "error": "Unknown action"}, status=400)

    if remember:
        await asyncio.to_thread(_save_prefs_sync, {"close_behavior": action})

    if action == "quit":
        prefs = await asyncio.to_thread(_load_prefs_sync)
        if prefs.get("stop_comfy_on_exit"):
            await asyncio.to_thread(_stop_comfy_sync)

    cb = WINDOW_ACTION_CALLBACK
    if callable(cb):
        cb(action)
    return web.json_response({"ok": True, "action": action})


async def api_output_file(request: web.Request):
    rel = request.match_info.get("rel", "")
    active_out = _get_active_output_dir()
    target = (active_out / rel).resolve()
    if _is_subpath(target, active_out) and target.is_file():
        return web.FileResponse(target)
    fallback = (OUTPUT_DIR / rel).resolve()
    if _is_subpath(fallback, OUTPUT_DIR) and fallback.is_file():
        return web.FileResponse(fallback)
    raise web.HTTPNotFound()


def _pick_folder_dialog_sync(initial_dir: str = "") -> str:
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true; "
        "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
        "$d.Description = '选择自定义出图保存目录'; "
        "$d.ShowNewFolderButton = $true; "
    )
    if initial_dir and os.path.isdir(initial_dir):
        safe = initial_dir.replace("'", "''")
        ps += f"$d.SelectedPath = '{safe}'; "
    ps += "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { [Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Write-Output $d.SelectedPath }"
    out = subprocess.check_output(
        ["powershell", "-NoProfile", "-STA", "-Command", ps],
        text=True, encoding="utf-8", timeout=120,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).strip()
    return out


async def api_pick_folder(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        data = await request.json()
    except Exception:
        data = {}
    init_dir = (data.get("initial") or str(_get_active_output_dir())).strip()
    try:
        chosen = await asyncio.to_thread(_pick_folder_dialog_sync, init_dir)
        return web.json_response({"ok": True, "path": chosen})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)


async def api_organize_outputs(request: web.Request):
    if not _is_localhost(request):
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    def _run():
        active_out = _get_active_output_dir()
        mode = _get_classify_mode()
        if mode == "none":
            return {"moved": 0, "skipped": 0, "reason": "当前已关闭自动分类"}
        known_cats = {"文生图", "图生图与编辑", "高清放大", "换脸处理", "视频生成", "其他"}
        moved = 0
        skipped = 0
        files = [
            p for p in active_out.rglob("*")
            if p.is_file() and p.suffix.lower() in MEDIA_EXTS and "_trash" not in p.parts
        ]
        for p in files:
            rel_parts = p.relative_to(active_out).parts
            # Skip already organized files matching current mode
            if mode == "category_date" and len(rel_parts) == 3 and rel_parts[0] in known_cats and re.match(r"^\d{4}-\d{2}-\d{2}$", rel_parts[1]):
                skipped += 1
                continue
            if mode == "category" and len(rel_parts) == 2 and rel_parts[0] in known_cats:
                skipped += 1
                continue
            if mode == "date" and len(rel_parts) == 2 and re.match(r"^\d{4}-\d{2}-\d{2}$", rel_parts[0]):
                skipped += 1
                continue
            st = p.stat()
            meta = _extract_png_params(p, st.st_mtime) if p.suffix.lower() == ".png" else None
            wf_guess = (meta.get("workflow") if meta else "") or ""
            cat = _infer_output_category(p.name, wf_guess)
            dest = _build_classified_dest(active_out, p.name, cat, mode, st.st_mtime)
            try:
                if p.resolve() != dest.resolve():
                    shutil.move(str(p), str(dest))
                    moved += 1
            except Exception:
                skipped += 1
        # Remove empty directories left behind (excluding _trash and active_out itself)
        for d in sorted([x for x in active_out.rglob("*") if x.is_dir() and "_trash" not in x.parts], key=lambda x: len(x.parts), reverse=True):
            try:
                if not any(d.iterdir()):
                    d.rmdir()
            except Exception:
                pass
        return {"moved": moved, "skipped": skipped, "output_dir": str(active_out)}

    res = await asyncio.to_thread(_run)
    return web.json_response({"ok": True, **res})


# ===== NoodleBox Extended API Endpoints =====

async def api_nb_get_config(request: web.Request):
    cfg = nb_cfg.load_config()
    active = nb_cfg.get_active_backend(cfg)
    tagger_ready = _image_tagger.is_any_engine_ready() if _image_tagger else {"ready": False}
    llm_cfg = cfg.get("llm_polish") or {}
    llm_ready = bool((llm_cfg.get("api_base_url") or "").strip()) or bool((llm_cfg.get("local_llama_url") or "").strip())
    return web.json_response({
        "ok": True,
        "version": nb_cfg.APP_VERSION,
        "portable": nb_cfg.is_portable_mode(),
        "data_dir": str(nb_cfg.get_data_dir()),
        "config": nb_cfg.redact_config_for_ui(cfg),
        "active_backend": active,
        "tagger_ready": tagger_ready,
        "llm_ready": llm_ready,
    })


async def api_nb_save_config(request: web.Request):
    body = await request.json()
    cur = nb_cfg.load_config()
    if isinstance(body, dict):
        merged = nb_cfg.merge_config_preserving_secrets(cur, body)
        saved = nb_cfg.save_config(merged)
        _apply_active_backend_globals(saved)
        return web.json_response({
            "ok": True,
            "config": nb_cfg.redact_config_for_ui(saved),
            "active_backend": nb_cfg.get_active_backend(saved),
        })
    return web.json_response({"ok": False, "error": "Invalid payload"}, status=400)


async def api_nb_detect_comfy(request: web.Request):
    body = await request.json()
    root_str = str(body.get("path") or "").strip()
    detected = nb_cfg.detect_comfy_layout(root_str)
    return web.json_response({"ok": True, "detected": detected})


async def api_nb_switch_backend(request: web.Request):
    body = await request.json()
    bid = str(body.get("id") or "").strip()
    cfg = nb_cfg.load_config()
    if not any(b.get("id") == bid for b in (cfg.get("backends") or [])):
        return web.json_response({"ok": False, "error": "Backend not found"}, status=404)
    cfg["active_backend_id"] = bid
    saved = nb_cfg.save_config(cfg)
    _apply_active_backend_globals(saved)
    return web.json_response({"ok": True, "active_backend": nb_cfg.get_active_backend(saved), "comfy_url": COMFY_URL})


async def api_comfy_free_vram(request: web.Request):
    def _do():
        payload = json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8")
        req = urllib.request.Request(f"{COMFY_URL}/free", data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with _local_urlopen(req, timeout=5) as resp:
            return resp.status
    try:
        st = await asyncio.to_thread(_do)
        return web.json_response({"ok": True, "status": st})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)})


async def api_hardware_probe(request: web.Request):
    target = request.query.get("path", "")
    hw = await asyncio.to_thread(nb_addons.probe_hardware, target)
    rec = nb_addons.recommend_setup(hw)
    return web.json_response({"ok": True, "hardware": hw, "recommendation": rec})


async def api_onboarding_recommend(request: web.Request):
    body = await request.json()
    hw = body.get("hardware") or await asyncio.to_thread(nb_addons.probe_hardware, body.get("install_dir", ""))
    rec = nb_addons.recommend_setup(hw)
    return web.json_response({"ok": True, "hardware": hw, "recommendation": rec})


async def api_onboarding_agent_handoff(request: web.Request):
    body = await request.json()
    kind = str(body.get("kind") or "setup").strip().lower()
    if kind == "veteran_guide":
        guide_path = nb_cfg.get_resource_dir() / "NOODLEBOX_AGENT_GUIDE.md"
        if not guide_path.is_file():
            guide_path = nb_cfg.get_app_dir() / "NOODLEBOX_AGENT_GUIDE.md"
        text = guide_path.read_text(encoding="utf-8") if guide_path.is_file() else "# NoodleBox Agent Guide\n"
        return web.json_response({"ok": True, "filename": "NOODLEBOX_AGENT_GUIDE.md", "path": str(guide_path), "content": text})

    hw = body.get("hardware") or await asyncio.to_thread(nb_addons.probe_hardware, body.get("install_dir", ""))
    rec = nb_addons.recommend_setup(hw)
    install_dir = str(body.get("install_dir") or "").strip()
    selected_ids = body.get("selected_model_ids")
    need_comfyui = bool(body.get("need_comfyui", True))
    use_mirror = bool(body.get("use_mirror", True))
    lang = str(body.get("lang") or "zh")
    md = nb_addons.generate_agent_handoff_md(hw, rec, install_dir, selected_ids, need_comfyui, use_mirror, lang)
    out_file = nb_cfg.get_data_dir() / "NOODLEBOX_AGENT_SETUP.md"
    out_file.write_text(md, encoding="utf-8")
    return web.json_response({"ok": True, "filename": "NOODLEBOX_AGENT_SETUP.md", "path": str(out_file), "content": md})


async def api_workflow_health_check(request: web.Request):
    body = await request.json()
    wf_data = body.get("workflow")
    filename = str(body.get("filename") or "").strip()
    if wf_data is None and filename:
        p = WORKFLOWS_DIR / Path(filename).name
        if p.is_file():
            try:
                wf_data = json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                return web.json_response({"ok": False, "error": str(e)})

    def _fetch_obj():
        try:
            with _local_urlopen(f"{COMFY_URL}/object_info", timeout=4) as r:
                return json.loads(r.read().decode("utf-8", errors="ignore"))
        except Exception:
            return None

    obj_info = await asyncio.to_thread(_fetch_obj)
    res = nb_addons.inspect_workflow_health(wf_data, obj_info)
    return web.json_response(res)


async def api_workflow_from_png(request: web.Request):
    """Extract ComfyUI workflow & prompt params from a dropped PNG file."""
    from PIL import Image
    from io import BytesIO
    data = await request.read()
    if not data:
        return web.json_response({"ok": False, "no_metadata": True, "error": "Empty file"})
    try:
        img = Image.open(BytesIO(data))
        info = getattr(img, "info", {}) or {}
        raw_wf = info.get("workflow")
        raw_prompt = info.get("prompt")
        if not raw_wf and not raw_prompt:
            return web.json_response({"ok": False, "no_metadata": True, "message": "PNG contains no ComfyUI workflow metadata"})
        wf_obj = json.loads(raw_wf) if isinstance(raw_wf, str) else raw_wf
        pr_obj = json.loads(raw_prompt) if isinstance(raw_prompt, str) else raw_prompt

        # Extract quick prompt params from prompt graph if present
        pos_texts, neg_texts = [], []
        seed = None
        steps = None
        cfg_val = None
        width = None
        height = None
        if isinstance(pr_obj, dict):
            for nid, nd in pr_obj.items():
                if not isinstance(nd, dict):
                    continue
                ct = str(nd.get("class_type") or "")
                inp = nd.get("inputs") or {}
                title = str((nd.get("_meta") or {}).get("title") or "").lower()
                if "CLIPTextEncode" in ct and isinstance(inp.get("text"), str):
                    if "neg" in title or "负" in title or "反" in title:
                        neg_texts.append(inp["text"])
                    else:
                        pos_texts.append(inp["text"])
                if "KSampler" in ct:
                    if isinstance(inp.get("seed"), (int, float)):
                        seed = int(inp["seed"])
                    if isinstance(inp.get("steps"), (int, float)):
                        steps = int(inp["steps"])
                    if isinstance(inp.get("cfg"), (int, float)):
                        cfg_val = float(inp["cfg"])
                if "Empty" in ct and "Latent" in ct:
                    if isinstance(inp.get("width"), int):
                        width = inp["width"]
                    if isinstance(inp.get("height"), int):
                        height = inp["height"]

        saved_name = ""
        save_wf = pr_obj if isinstance(pr_obj, dict) else wf_obj
        if isinstance(save_wf, dict):
            saved_name = f"PNG_Imported_{int(time.time())}.json"
            WORKFLOWS_DIR.mkdir(parents=True, exist_ok=True)
            (WORKFLOWS_DIR / saved_name).write_text(json.dumps(save_wf, ensure_ascii=False, indent=2), encoding="utf-8")

        return web.json_response({
            "ok": True,
            "no_metadata": False,
            "saved_workflow": saved_name,
            "positive": "\n".join(pos_texts).strip(),
            "negative": "\n".join(neg_texts).strip(),
            "seed": seed,
            "steps": steps,
            "cfg": cfg_val,
            "width": width,
            "height": height,
        })
    except Exception as e:
        return web.json_response({"ok": False, "no_metadata": True, "error": str(e)})


async def api_downloads_status(request: web.Request):
    return web.json_response({"ok": True, **nb_addons.DOWNLOADER.status()})


async def api_downloads_start(request: web.Request):
    body = await request.json()
    item_id = str(body.get("item_id") or "").strip()
    target_root = body.get("target_root")
    use_mirror = bool(body.get("use_mirror", True))
    res = nb_addons.DOWNLOADER.start_catalog_download(item_id, target_root=target_root, use_mirror=use_mirror)
    return web.json_response(res)


async def api_update_check(request: web.Request):
    res = await asyncio.to_thread(nb_addons.check_github_update)
    return web.json_response(res)


async def api_prompt_history_delete(request: web.Request):
    body = await request.json()
    ids = set(str(x) for x in (body.get("ids") or []))
    if not ids:
        return web.json_response({"ok": False, "error": "No ids"})
    try:
        items = json.loads(HISTORY_FILE.read_text(encoding="utf-8")) if HISTORY_FILE.is_file() else []
        removed = [it for it in items if str(it.get("id") or it.get("ts") or "") in ids]
        kept = [it for it in items if str(it.get("id") or it.get("ts") or "") not in ids]
        nb_cfg.atomic_write_json(HISTORY_FILE, kept)
        return web.json_response({"ok": True, "removed": removed, "remaining": len(kept)})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)})


async def api_prompt_history_restore(request: web.Request):
    body = await request.json()
    records = body.get("records") or []
    try:
        items = json.loads(HISTORY_FILE.read_text(encoding="utf-8")) if HISTORY_FILE.is_file() else []
        items = list(records) + items
        nb_cfg.atomic_write_json(HISTORY_FILE, items)
        return web.json_response({"ok": True, "count": len(records)})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)})


@web.middleware
async def _local_security_middleware(request: web.Request, handler):
    """P0-05: Enforce loopback remote, exact Host/Origin port validation, and per-instance session token on write APIs."""
    if request.path.startswith("/api/"):
        if not _is_localhost(request):
            return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
        raw_host = (request.headers.get("Host") or "").strip()
        hname = ""
        req_port = (request.app.get("runtime_info") or {}).get("bound_port") or request.url.port
        if raw_host:
            parsed_host = urllib.parse.urlsplit(f"//{raw_host}")
            hname = (parsed_host.hostname or "").lower()
            hport = parsed_host.port
            if hname not in ("127.0.0.1", "localhost", "::1") or (req_port and hport and hport != req_port):
                return web.json_response({"ok": False, "error": "Invalid Host"}, status=403)
        origin = (request.headers.get("Origin") or "").strip()
        if origin:
            p_orig = urllib.parse.urlsplit(origin)
            o_host = (p_orig.hostname or "").lower()
            o_port = p_orig.port
            if (
                p_orig.scheme != "http"
                or o_host not in ("127.0.0.1", "localhost", "::1")
                or (hname and o_host != hname)
                or (req_port and o_port != req_port)
            ):
                return web.json_response({"ok": False, "error": "Cross-origin request blocked"}, status=403)
        if request.method in ("POST", "PUT", "DELETE", "PATCH"):
            tok = (request.headers.get("X-NoodleBox-Token") or "").strip()
            if not secrets.compare_digest(tok, SESSION_TOKEN):
                return web.json_response({"ok": False, "error": "Missing or invalid session token"}, status=403)
    return await handler(request)


def create_app():
    app = web.Application(client_max_size=50 * 1024 * 1024, middlewares=[_local_security_middleware])
    app["runtime_info"] = {"bound_port": None}
    app.router.add_get("/", handle_index)
    if STATIC_DIR.is_dir():
        app.router.add_static("/static", STATIC_DIR)
    app.router.add_get("/api/noodlebox/config", api_nb_get_config)
    app.router.add_post("/api/noodlebox/config", api_nb_save_config)
    app.router.add_post("/api/noodlebox/detect-comfy", api_nb_detect_comfy)
    app.router.add_post("/api/noodlebox/backend/switch", api_nb_switch_backend)
    app.router.add_post("/api/comfy/free", api_comfy_free_vram)
    app.router.add_get("/api/hardware/probe", api_hardware_probe)
    app.router.add_post("/api/onboarding/recommend", api_onboarding_recommend)
    app.router.add_post("/api/onboarding/agent-handoff", api_onboarding_agent_handoff)
    app.router.add_post("/api/workflows/health-check", api_workflow_health_check)
    app.router.add_post("/api/workflows/from-png", api_workflow_from_png)
    app.router.add_get("/api/downloads/status", api_downloads_status)
    app.router.add_post("/api/downloads/start", api_downloads_start)
    app.router.add_get("/api/update/check", api_update_check)
    app.router.add_post("/api/prompt-history/delete", api_prompt_history_delete)
    app.router.add_post("/api/prompt-history/restore", api_prompt_history_restore)
    app.router.add_get("/api/ping", api_ping)
    app.router.add_get("/api/status", api_status)
    app.router.add_get("/api/workflows", api_workflows)
    app.router.add_get("/api/models", api_models)
    app.router.add_post("/api/models/toggle", api_toggle_model)
    app.router.add_post("/api/models/batch-toggle", api_batch_toggle)
    app.router.add_post("/api/workflows/analyze", api_analyze_workflow)
    app.router.add_post("/api/workflows/import", api_import_workflow)
    app.router.add_post("/api/workflows/delete", api_delete_workflow)
    app.router.add_post("/api/comfy/start", api_comfy_start)
    app.router.add_post("/api/comfy/stop", api_comfy_stop)
    app.router.add_post("/api/comfy/interrupt", api_comfy_interrupt)
    app.router.add_post("/api/workflows/open-in-comfy", api_open_in_comfy)
    app.router.add_get("/api/workflow-form/{filename}", api_workflow_form)
    app.router.add_post("/api/upload-input", api_upload_input)
    app.router.add_post("/api/generate/moss", api_generate_moss)
    app.router.add_post("/api/generate/workflow", api_generate_workflow)
    app.router.add_get("/api/job/{prompt_id}", api_job_status)
    app.router.add_get("/api/tasks", api_tasks_list)
    app.router.add_post("/api/tasks/action", api_tasks_action)
    app.router.add_post("/api/open-folder", api_open_folder)
    app.router.add_post("/api/open-file", api_open_file)
    app.router.add_post("/api/send-to-input", api_send_to_input)
    app.router.add_post("/api/delete-output", api_delete_output)
    app.router.add_post("/api/outputs/delete-batch", api_outputs_delete_batch)
    app.router.add_post("/api/outputs/favorite", api_outputs_favorite)
    app.router.add_post("/api/outputs/hide", api_outputs_hide)
    app.router.add_get("/api/outputs", api_outputs)
    app.router.add_post("/api/outputs/organize", api_organize_outputs)
    app.router.add_post("/api/pick-folder", api_pick_folder)
    app.router.add_get("/api/output-params", api_output_params)
    app.router.add_get("/api/prompt-history", api_prompt_history)
    app.router.add_post("/api/prompt-history/record", api_record_history)
    app.router.add_get("/api/output-file/{rel:.*}", api_output_file)
    app.router.add_get("/api/prefs", api_get_prefs)
    app.router.add_post("/api/prefs", api_save_prefs)
    app.router.add_post("/api/prefs/reset", api_reset_prefs)
    app.router.add_post("/api/translate", api_translate)
    app.router.add_post("/api/translate/batch-zh", api_translate_batch_zh)
    app.router.add_get("/api/translate/status", api_translate_status)
    app.router.add_get("/api/tagger/status", api_tagger_status)
    app.router.add_post("/api/tagger/analyze", api_tagger_analyze)
    app.router.add_get("/api/tagger/history", api_tagger_history_list)
    app.router.add_post("/api/tagger/history/delete", api_tagger_history_delete)
    app.router.add_get("/api/tagger/thumb/{name}", api_tagger_thumb)
    app.router.add_get("/api/llm-lab/status", api_llm_lab_status)
    app.router.add_post("/api/copy-image", api_copy_image)
    app.router.add_post("/api/llm-lab/stop", api_llm_lab_stop)
    app.router.add_post("/api/llm-lab/polish", api_llm_lab_polish)
    app.router.add_post("/api/ui-ready", api_ui_ready)
    app.router.add_post("/api/window/action", api_window_action)

    async def _start_bg(app_):
        app_["ws_task"] = asyncio.create_task(_comfy_ws_watcher(app_))
        if _local_translator is not None:
            _local_translator.start_warmup_async()

    async def _stop_bg(app_):
        t = app_.get("ws_task")
        if t:
            t.cancel()
        if _local_translator is not None:
            _local_translator.stop_local_llm()
        if _image_tagger is not None:
            _image_tagger.stop_vision_llm()
        _stop_llm_lab_sync()

    app.on_startup.append(_start_bg)
    app.on_cleanup.append(_stop_bg)
    return app


if __name__ == "__main__":
    app = create_app()
    print(f"ComfyUI Studio running at http://127.0.0.1:{STUDIO_PORT}", flush=True)
    web.run_app(app, host="127.0.0.1", port=STUDIO_PORT, print=None)
