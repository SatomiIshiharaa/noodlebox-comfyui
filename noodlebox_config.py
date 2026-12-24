"""NoodleBox · ComfyUI Desktop — Portable Configuration, Redaction & Safe Atomic Storage."""

from __future__ import annotations

import base64
import copy
import ctypes
import ctypes.wintypes
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

APP_VERSION = "0.1.1"
APP_NAME_ZH = "面条盒 · ComfyUI 桌面工作台"
APP_NAME_EN = "NoodleBox · ComfyUI Desktop"

_CONFIG_LOCK = threading.RLock()
_DPAPI_PREFIX = "enc:dpapi:"

SECRET_PATHS = [
    ("translator", "baidu_key", "baidu_appid"),
    ("translator", "openai_api_key", "openai_base_url"),
    ("tagger", "vision_api_key", "vision_api_url"),
    ("llm_polish", "api_key", "api_base_url"),
]


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_encrypt(plain: str) -> str:
    if not plain or plain.startswith(_DPAPI_PREFIX):
        return plain
    if os.name != "nt":
        return plain
    try:
        raw = plain.encode("utf-8")
        buf = ctypes.create_string_buffer(raw, len(raw))
        in_blob = _DATA_BLOB(len(raw), buf)
        out_blob = _DATA_BLOB()
        if ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(in_blob), "NoodleBoxSecret", None, None, None, 0, ctypes.byref(out_blob)
        ):
            try:
                enc = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                return _DPAPI_PREFIX + base64.b64encode(enc).decode("ascii")
            finally:
                ctypes.windll.kernel32.LocalFree(out_blob.pbData)
        raise RuntimeError("Windows DPAPI CryptProtectData failed")
    except Exception as e:
        raise RuntimeError(f"Failed to protect API secret via DPAPI: {e}") from e


_UNREADABLE_PREFIX = "enc:unreadable:"


def _dpapi_decrypt(val: str) -> str:
    if not val or not val.startswith(_DPAPI_PREFIX):
        return val
    if os.name != "nt":
        return _UNREADABLE_PREFIX + val
    try:
        raw = base64.b64decode(val[len(_DPAPI_PREFIX):])
        buf = ctypes.create_string_buffer(raw, len(raw))
        in_blob = _DATA_BLOB(len(raw), buf)
        out_blob = _DATA_BLOB()
        if ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
        ):
            try:
                return ctypes.string_at(out_blob.pbData, out_blob.cbData).decode("utf-8", errors="ignore")
            finally:
                ctypes.windll.kernel32.LocalFree(out_blob.pbData)
        # P0-06: Preserve original ciphertext on decrypt failure so unrelated edits never wipe it
        return _UNREADABLE_PREFIX + val
    except Exception:
        return _UNREADABLE_PREFIX + val


def _protect_secrets_for_disk(cfg: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(cfg)
    for sec, key, _ in SECRET_PATHS:
        block = out.get(sec)
        if isinstance(block, dict) and block.get(key):
            s = str(block[key])
            if s.startswith(_UNREADABLE_PREFIX):
                block[key] = s[len(_UNREADABLE_PREFIX):]
            else:
                block[key] = _dpapi_encrypt(s)
    return out


def _unprotect_secrets_from_disk(cfg: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(cfg)
    for sec, key, _ in SECRET_PATHS:
        block = out.get(sec)
        if isinstance(block, dict) and block.get(key):
            block[key] = _dpapi_decrypt(str(block[key]))
    return out


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_resource_dir() -> Path:
    """Bundled read-only resource root (handles PyInstaller _MEIPASS and source mode)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and meipass:
        return Path(meipass).resolve()
    return get_app_dir()


def is_portable_mode() -> bool:
    app_dir = get_app_dir()
    return (app_dir / "portable.flag").exists() or not getattr(sys, "frozen", False)


def get_data_dir() -> Path:
    if is_portable_mode():
        d = get_app_dir() / "data"
    else:
        base = os.environ.get("APPDATA") or str(Path.home())
        d = Path(base) / "NoodleBox"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_config_file() -> Path:
    return get_data_dir() / "config.json"


def detect_system_language() -> str:
    """Detect OS UI language on first launch: Simplified Chinese -> 'zh', all others -> 'en'."""
    if os.name == "nt":
        try:
            lcid = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
            # 0x0804 = zh-CN (Simplified Chinese PRC), 0x1004 = zh-SG (Simplified Chinese Singapore)
            return "zh" if lcid in (0x0804, 0x1004) else "en"
        except Exception:
            pass
    try:
        import locale
        loc = (locale.getlocale()[0] or "").lower().replace("-", "_")
        return "zh" if loc.startswith(("zh_cn", "zh_sg", "chinese (simplified)")) else "en"
    except Exception:
        return "en"


def default_config() -> Dict[str, Any]:
    return {
        "version": APP_VERSION,
        "language": detect_system_language(),
        "onboarding_completed": False,
        "active_backend_id": "local_default",
        "backends": [
            {
                "id": "local_default",
                "name": "本机 ComfyUI",
                "url": "http://127.0.0.1:8188",
                "is_remote": False,
                "comfy_root": "",
                "python_exe": "",
                "comfy_main": "",
                "workflows_dir": "",
                "output_dir": "",
                "input_dir": "",
                "models_dir": "",
            }
        ],
        "ui_habits": {
            "show_appearance_box": False,
            "show_lora_box": True,
            "show_seedvr2_upscale": False,
            "show_field_hints": True,
            "auto_classify_outputs": False,
            "default_save_prefix": "noodlebox",
            "hidden_tabs": [],
            "seen_context_tip": False,
        },
        "translator": {
            "online_provider": "google",  # google | free_direct | baidu | openai | none
            "baidu_appid": "",
            "baidu_key": "",
            "openai_base_url": "",
            "openai_api_key": "",
            "openai_model": "gpt-4o-mini",
            "prefer_offline_llm": True,
            "custom_models_dir": "",
        },
        "tagger": {
            "mode": "auto",  # auto | wd14 | vision_llm | vision_api
            "vision_api_url": "",
            "vision_api_key": "",
            "vision_api_model": "",
            "custom_models_dir": "",
        },
        "llm_polish": {
            "provider": "openai",  # openai | local_llama
            "api_base_url": "",
            "api_key": "",
            "model": "",
            "local_llama_url": "",
        },
        "updates": {
            "github_repo": "SatomiIshiharaa/noodlebox-comfyui",
            "auto_check": True,
            "use_mirror": True,
            "hf_mirror": "https://hf-mirror.com",
            "gh_mirror": "https://gh-proxy.com/",
        },
    }


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    if not isinstance(override, dict):
        return out
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def get_usable_secret(cfg: Optional[Dict[str, Any]], section: str, key: str):
    """P0-06: Return (secret_str, is_unreadable). Never leak enc:unreadable: sentinel into outgoing HTTP headers."""
    c = cfg or load_config()
    raw = str(((c.get(section) or {}).get(key)) or "").strip()
    if raw.startswith(_UNREADABLE_PREFIX):
        return "", True
    return raw, False


def redact_config_for_ui(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Strip secret keys before returning config to the frontend; expose has_* & unreadable flags."""
    safe = copy.deepcopy(cfg)
    for sec, key, _ in SECRET_PATHS:
        block = safe.get(sec)
        if isinstance(block, dict):
            val = str(block.get(key) or "").strip()
            block[f"unreadable_{key}"] = val.startswith(_UNREADABLE_PREFIX)
            block[f"has_{key}"] = bool(val) and not val.startswith(_UNREADABLE_PREFIX)
            block[key] = ""
    return safe


def merge_config_preserving_secrets(current: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    """Merge UI patch into current config.
    P0-06: Clear old secret if service endpoint/URL changed and no new key was supplied, or if clear_* is set.
    """
    clean_patch = copy.deepcopy(patch) if isinstance(patch, dict) else {}
    for sec, key, bind_field in SECRET_PATHS:
        p_block = clean_patch.get(sec)
        c_block = current.get(sec) if isinstance(current.get(sec), dict) else {}
        if isinstance(p_block, dict):
            clear_flag = bool(p_block.pop(f"clear_{key}", False))
            p_block.pop(f"has_{key}", None)
            old_bind = str(c_block.get(bind_field) or "").strip().rstrip("/")
            new_bind = str(p_block.get(bind_field) if bind_field in p_block else old_bind).strip().rstrip("/")
            # P0-06: Any change to the bound endpoint (including A -> "" unbind or "" -> B) clears old secret
            endpoint_changed = (old_bind != new_bind)
            if clear_flag:
                p_block[key] = ""
            elif key in p_block and not str(p_block.get(key) or "").strip():
                if endpoint_changed:
                    p_block[key] = ""
                else:
                    p_block.pop(key, None)
            elif endpoint_changed and key not in p_block:
                p_block[key] = ""
    return _deep_merge(current, clean_patch)


def atomic_write_json(path: Path, data: Any) -> None:
    """Thread-safe atomic JSON write using a unique temp file in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.stem + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def detect_comfy_layout(root_str: str) -> Dict[str, str]:
    """Auto-detect ComfyUI python, main.py, workflows, models, input, output from a folder."""
    res = {
        "comfy_root": "",
        "python_exe": "",
        "comfy_main": "",
        "workflows_dir": "",
        "output_dir": "",
        "input_dir": "",
        "models_dir": "",
    }
    if not root_str:
        return res
    root = Path(root_str).expanduser()
    if not root.exists():
        return res
    res["comfy_root"] = str(root)

    py_candidates = [
        root / "python_embeded" / "python.exe",
        root / "app" / "python_embeded" / "python.exe",
        root / "python" / "python.exe",
        root / "venv" / "Scripts" / "python.exe",
        root / ".venv" / "Scripts" / "python.exe",
    ]
    for p in py_candidates:
        if p.is_file():
            res["python_exe"] = str(p)
            break

    main_candidates = [
        root / "ComfyUI" / "main.py",
        root / "app" / "ComfyUI" / "main.py",
        root / "main.py",
    ]
    comfy_base = root
    for m in main_candidates:
        if m.is_file():
            res["comfy_main"] = str(m)
            comfy_base = m.parent
            break

    wf_candidates = [
        root / "user" / "default" / "workflows",
        comfy_base / "user" / "default" / "workflows",
        root / "workflows",
    ]
    for w in wf_candidates:
        if w.is_dir():
            res["workflows_dir"] = str(w)
            break
    if not res["workflows_dir"]:
        res["workflows_dir"] = str(comfy_base / "user" / "default" / "workflows")

    for key, name in (("output_dir", "output"), ("input_dir", "input"), ("models_dir", "models")):
        cands = [root / name, comfy_base / name]
        chosen = next((c for c in cands if c.is_dir()), comfy_base / name)
        res[key] = str(chosen)

    return res


def load_config() -> Dict[str, Any]:
    with _CONFIG_LOCK:
        cfg_file = get_config_file()
        base = default_config()
        if cfg_file.is_file():
            try:
                raw = json.loads(cfg_file.read_text(encoding="utf-8"))
                merged = _deep_merge(base, _unprotect_secrets_from_disk(raw))
                if not merged.get("backends"):
                    merged["backends"] = base["backends"]
                return merged
            except Exception:
                # Preserve corrupt config file instead of silently destroying it (P1-14)
                try:
                    bak = cfg_file.with_name(f"config.corrupt.{int(time.time())}.json")
                    cfg_file.replace(bak)
                except Exception:
                    return base
        atomic_write_json(cfg_file, _protect_secrets_for_disk(base))
        return base


def save_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    with _CONFIG_LOCK:
        merged = _deep_merge(default_config(), cfg)
        if not merged.get("backends"):
            merged["backends"] = default_config()["backends"]
        atomic_write_json(get_config_file(), _protect_secrets_for_disk(merged))
        return merged


def get_active_backend(cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    c = cfg or load_config()
    backends: List[Dict[str, Any]] = c.get("backends") or default_config()["backends"]
    active_id = c.get("active_backend_id") or ""
    for b in backends:
        if b.get("id") == active_id:
            return b
    return backends[0]


def get_translator_models_dir(cfg: Optional[Dict[str, Any]] = None) -> Path:
    c = cfg or load_config()
    custom = (c.get("translator") or {}).get("custom_models_dir") or ""
    if custom and Path(custom).exists():
        return Path(custom)
    d = get_data_dir() / "models" / "translator"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_tagger_models_dir(cfg: Optional[Dict[str, Any]] = None) -> Path:
    c = cfg or load_config()
    custom = (c.get("tagger") or {}).get("custom_models_dir") or ""
    if custom and Path(custom).exists():
        return Path(custom)
    d = get_data_dir() / "models" / "tagger"
    d.mkdir(parents=True, exist_ok=True)
    return d
