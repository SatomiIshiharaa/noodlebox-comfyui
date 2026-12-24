"""Hybrid offline-first prompt translator for ComfyUI Studio.

Architecture (Zero GPU VRAM, 100% offline capable):
  Layer 1: Structural prompt parser (preserves BREAK, newlines, commas, SD weights
           like (term:1.4), ((term)), [term], {term}, and <lora:...> tags verbatim).
  Layer 2: Local curated AI-art/photography/fashion dictionary (prompt_dict.json +
           optional custom_prompt_dict.json with hot-reload) + per-segment LRU cache.
  Layer 3A: Managed local CPU LLM daemon (llama-server.exe + qwen2.5-1.5b-instruct
            Q4_K_M, 0 MB GPU VRAM, ~50-80 tok/s on i9-12900H) using strict numbered
            batch prompting for 1-to-1 comma alignment and high fashion/photo accuracy.
  Layer 3B: Local CPU MarianMT fallback (opus-mt-zh-en / opus-mt-en-zh) so offline
            translation still works even while Layer 3A is starting up.
"""

from __future__ import annotations

import atexit
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
from collections import OrderedDict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import hashlib
import random
import urllib.parse
import noodlebox_config as nb_cfg

STUDIO_DIR = nb_cfg.get_resource_dir()
MODELS_ROOT = nb_cfg.get_translator_models_dir()
ZH_EN_DIR = MODELS_ROOT / "opus-mt-zh-en"
EN_ZH_DIR = MODELS_ROOT / "opus-mt-en-zh"
LLAMA_DIR = MODELS_ROOT / "llama_cpu"
LLAMA_GGUF_NAME = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
LLAMA_GGUF_PATH = MODELS_ROOT / LLAMA_GGUF_NAME
LLAMA_HOST = "127.0.0.1"
LLAMA_PORT = 18199
LLAMA_URL = f"http://{LLAMA_HOST}:{LLAMA_PORT}"

DICT_FILE = STUDIO_DIR / "prompt_dict.json"
CUSTOM_DICT_FILE = nb_cfg.get_data_dir() / "custom_prompt_dict.json"

_LOCK = threading.RLock()
_MODEL_LOCKS = {"zh-en": threading.Lock(), "en-zh": threading.Lock()}
_LLM_LOCK = threading.Lock()
_MODELS: Dict[str, dict] = {}
_LLM_PROC: Optional[subprocess.Popen] = None
_WARMUP_STATE = {
    "started": False,
    "llm_ready": False,
    "ready_zh_en": False,
    "ready_en_zh": False,
    "error": "",
}

_DICT_CACHE: dict = {
    "mtime_base": 0.0,
    "mtime_custom": 0.0,
    "zh_to_en": {},
    "en_to_zh": {},
    "pre_zh": [],
    "post_en": [],
}

_SEG_CACHE_MAX = 4096
_SEG_CACHE: "OrderedDict[Tuple[str, str], str]" = OrderedDict()

_RE_HAS_CJK = re.compile(r"[\u4e00-\u9fff]")
_RE_HAS_NON_ASCII = re.compile(r"[^\x00-\x7F]")
_RE_HAS_ALPHA = re.compile(r"[A-Za-z]")
_RE_LORA_OR_FLAG = re.compile(r"^(<[^>]+>|--[a-zA-Z0-9_-]+(?:\s+\S+)?)$")
_RE_WEIGHT_PAREN = re.compile(r"^(\(+)([^:()]+?)(:[0-9]+(?:\.[0-9]+)?)(\)+)$")
_RE_SPLIT_DELIMS = re.compile(r"([，,；;、。]+)")
_RE_LEADING_NUM = re.compile(r"^(?:\s*\d+\s*[.、:：)\]]\s*)+")


def _find_llama_server_exe() -> Optional[Path]:
    if not LLAMA_DIR.exists():
        return None
    direct = LLAMA_DIR / "llama-server.exe"
    if direct.exists():
        return direct
    for p in LLAMA_DIR.rglob("llama-server.exe"):
        return p
    return None


def _llm_health_ok(timeout: float = 0.8) -> bool:
    try:
        req = urllib.request.Request(f"{LLAMA_URL}/health", method="GET")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=timeout) as r:
            if r.status == 200:
                data = json.loads(r.read().decode("utf-8", errors="ignore"))
                return str(data.get("status", "")).lower() in ("ok", "ready")
    except Exception:
        pass
    return False


def _ensure_local_llm(wait_ready_sec: float = 0.0) -> bool:
    """Start local CPU llama-server.exe (0 MB GPU VRAM) if model + binary exist."""
    global _LLM_PROC
    if _llm_health_ok(timeout=0.35):
        _WARMUP_STATE["llm_ready"] = True
        return True

    exe = _find_llama_server_exe()
    if not exe or not LLAMA_GGUF_PATH.exists():
        return False

    with _LLM_LOCK:
        if _llm_health_ok(timeout=0.35):
            _WARMUP_STATE["llm_ready"] = True
            return True

        need_spawn = _LLM_PROC is None or (_LLM_PROC.poll() is not None)
        if need_spawn:
            cpu_count = os.cpu_count() or 8
            threads = max(4, min(10, cpu_count // 2))
            cmd = [
                str(exe),
                "-m", LLAMA_GGUF_NAME,  # Pure ASCII relative name (cwd=MODELS_ROOT avoids Windows Unicode path issues)
                "--host", LLAMA_HOST,
                "--port", str(LLAMA_PORT),
                "-ngl", "0",            # Strict CPU-only: 0 MB GPU VRAM!
                "-t", str(threads),
                "-tb", str(threads),
                "-c", "2048",
                "-np", "2",
                "--cache-reuse", "256",
                "--log-disable",
            ]
            creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
            try:
                _LLM_PROC = subprocess.Popen(
                    cmd,
                    cwd=str(MODELS_ROOT),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags,
                )
            except Exception as exc:
                _WARMUP_STATE["error"] = f"llama-server launch failed: {exc}"
                return False

    if wait_ready_sec > 0:
        deadline = time.monotonic() + wait_ready_sec
        while time.monotonic() < deadline:
            if _llm_health_ok(timeout=0.4):
                _WARMUP_STATE["llm_ready"] = True
                return True
            if _LLM_PROC is not None and _LLM_PROC.poll() is not None:
                return False
            time.sleep(0.15)
    return _llm_health_ok(timeout=0.35)


def stop_local_llm() -> None:
    global _LLM_PROC
    with _LLM_LOCK:
        proc = _LLM_PROC
        _LLM_PROC = None
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=2.0)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


atexit.register(stop_local_llm)


def _cache_get(direction: str, text: str) -> Optional[str]:
    key = (direction, text)
    with _LOCK:
        val = _SEG_CACHE.get(key)
        if val is not None:
            _SEG_CACHE.move_to_end(key)
        return val


def _cache_put(direction: str, text: str, val: str) -> None:
    key = (direction, text)
    with _LOCK:
        _SEG_CACHE[key] = val
        _SEG_CACHE.move_to_end(key)
        while len(_SEG_CACHE) > _SEG_CACHE_MAX:
            _SEG_CACHE.popitem(last=False)


def _normalize_zh_key(s: str) -> str:
    return re.sub(r"\s+", "", (s or "").strip()).strip("。！!？?.,，；;、")


def _normalize_en_key(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower()).strip(".,;!?")


def _load_dicts_if_needed() -> dict:
    m_base = DICT_FILE.stat().st_mtime if DICT_FILE.exists() else 0.0
    m_cust = CUSTOM_DICT_FILE.stat().st_mtime if CUSTOM_DICT_FILE.exists() else 0.0
    with _LOCK:
        if (
            _DICT_CACHE["zh_to_en"]
            and _DICT_CACHE["mtime_base"] == m_base
            and _DICT_CACHE["mtime_custom"] == m_cust
        ):
            return _DICT_CACHE

        zh_to_en: Dict[str, str] = {}
        en_to_zh: Dict[str, str] = {}
        pre_zh: List[Tuple[str, str]] = []
        post_en: List[Tuple[re.Pattern, str]] = []

        if DICT_FILE.exists():
            try:
                raw = json.loads(DICT_FILE.read_text(encoding="utf-8"))
                for k, v in (raw.get("exact_zh_to_en") or {}).items():
                    nk = _normalize_zh_key(k)
                    if nk and v:
                        val = str(v).strip()
                        zh_to_en[nk] = val
                        en_norm = _normalize_en_key(val)
                        if en_norm and en_norm not in en_to_zh:
                            en_to_zh[en_norm] = k.strip()
                        # Also index sub-tags if value has commas (e.g. "block heel, chunky heel")
                        if "," in val:
                            for sub in val.split(","):
                                sub_norm = _normalize_en_key(sub)
                                if sub_norm and sub_norm not in en_to_zh:
                                    en_to_zh[sub_norm] = k.strip()
                for pair in raw.get("pre_zh_phrase_replacements") or []:
                    if isinstance(pair, list) and len(pair) == 2 and pair[0]:
                        pre_zh.append((str(pair[0]), str(pair[1])))
                for pair in raw.get("post_en_regex_fixes") or []:
                    if isinstance(pair, list) and len(pair) == 2 and pair[0]:
                        post_en.append((re.compile(str(pair[0]), re.IGNORECASE), str(pair[1])))
            except Exception:
                pass

        pre_zh.sort(key=lambda x: len(x[0]), reverse=True)

        if CUSTOM_DICT_FILE.exists():
            try:
                cust = json.loads(CUSTOM_DICT_FILE.read_text(encoding="utf-8"))
                if isinstance(cust, dict):
                    entries = cust.get("exact_zh_to_en") if isinstance(cust.get("exact_zh_to_en"), dict) else cust
                    for k, v in entries.items():
                        if isinstance(v, str) and v.strip():
                            nk = _normalize_zh_key(k)
                            if nk:
                                val = v.strip()
                                zh_to_en[nk] = val
                                en_to_zh[_normalize_en_key(val)] = k.strip()
            except Exception:
                pass

        _DICT_CACHE.update({
            "mtime_base": m_base,
            "mtime_custom": m_cust,
            "zh_to_en": zh_to_en,
            "en_to_zh": en_to_zh,
            "pre_zh": pre_zh,
            "post_en": post_en,
        })
        return _DICT_CACHE


def _ensure_marian_model(direction: str) -> Optional[dict]:
    """Load Helsinki-NLP MarianMT fallback on CPU (0 MB GPU VRAM, 100% offline)."""
    if direction in _MODELS:
        return _MODELS[direction]

    model_dir = ZH_EN_DIR if direction == "zh-en" else EN_ZH_DIR
    if not (model_dir / "config.json").exists():
        return None

    lock = _MODEL_LOCKS[direction]
    with lock:
        if direction in _MODELS:
            return _MODELS[direction]
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        import sentencepiece as _spm_mod
        import torch
        from transformers import MarianMTModel, MarianTokenizer
        from transformers.models.marian import tokenization_marian as _tm

        def _unicode_safe_load_spm(path: str, sp_model_kwargs: dict):
            spm = _spm_mod.SentencePieceProcessor(**(sp_model_kwargs or {}))
            spm.LoadFromSerializedProto(Path(path).read_bytes())
            return spm

        _tm.load_spm = _unicode_safe_load_spm

        cpu_count = os.cpu_count() or 8
        torch.set_num_threads(max(4, min(8, cpu_count // 2)))

        tok = MarianTokenizer.from_pretrained(str(model_dir), local_files_only=True)
        mdl = MarianMTModel.from_pretrained(str(model_dir), local_files_only=True)
        mdl.eval()
        mdl.to("cpu")

        bundle = {"tokenizer": tok, "model": mdl}
        _MODELS[direction] = bundle
        if direction == "zh-en":
            _WARMUP_STATE["ready_zh_en"] = True
        else:
            _WARMUP_STATE["ready_en_zh"] = True
        return bundle


def start_warmup_async() -> None:
    """Pre-warm local CPU LLM daemon (and dict) in background right at Studio startup."""
    with _LOCK:
        if _WARMUP_STATE["started"]:
            return
        _WARMUP_STATE["started"] = True

    def _worker():
        try:
            _load_dicts_if_needed()
            if _find_llama_server_exe() and LLAMA_GGUF_PATH.exists():
                _ensure_local_llm(wait_ready_sec=12.0)
            else:
                if (ZH_EN_DIR / "config.json").exists():
                    _ensure_marian_model("zh-en")
                if (EN_ZH_DIR / "config.json").exists():
                    _ensure_marian_model("en-zh")
        except Exception as exc:
            _WARMUP_STATE["error"] = str(exc)

    threading.Thread(target=_worker, name="PromptTranslatorWarmup", daemon=True).start()


def get_status() -> dict:
    d = _load_dicts_if_needed()
    llm_installed = bool(_find_llama_server_exe() and LLAMA_GGUF_PATH.exists())
    llm_ready = _llm_health_ok(timeout=0.25) if llm_installed else False
    _WARMUP_STATE["llm_ready"] = llm_ready
    return {
        "llm_installed": llm_installed,
        "llm_ready": llm_ready,
        "llm_model": LLAMA_GGUF_NAME if llm_installed else "",
        "marian_zh_en_installed": (ZH_EN_DIR / "config.json").exists(),
        "marian_en_zh_installed": (EN_ZH_DIR / "config.json").exists(),
        "dict_entries": len(d["zh_to_en"]),
        "custom_dict_path": str(CUSTOM_DICT_FILE),
        "error": _WARMUP_STATE.get("error", ""),
    }


def _strip_wrapper(seg: str) -> Tuple[str, str, str]:
    """Extract SD weight/bracket wrappers around a segment: (prefix, inner, suffix)."""
    s = seg.strip()
    if not s:
        return "", "", ""
    m = _RE_WEIGHT_PAREN.match(s)
    if m:
        return m.group(1), m.group(2).strip(), m.group(3) + m.group(4)

    pairs = {"(": ")", "[": "]", "{": "}"}
    prefix = ""
    suffix = ""
    cur = s
    while len(cur) >= 2 and cur[0] in pairs and cur[-1] == pairs[cur[0]]:
        open_ch, close_ch = cur[0], cur[-1]
        depth = 0
        wraps_all = True
        for idx, ch in enumerate(cur):
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0 and idx < len(cur) - 1:
                    wraps_all = False
                    break
        if wraps_all and depth == 0:
            prefix += open_ch
            suffix = close_ch + suffix
            cur = cur[1:-1].strip()
        else:
            break
    if prefix.endswith("(") and suffix.startswith(")"):
        mw = re.match(r"^(.+?)(:[0-9]+(?:\.[0-9]+)?)$", cur)
        if mw:
            return prefix, mw.group(1).strip(), mw.group(2) + suffix
    return prefix, cur, suffix


def _clean_llm_item(val: str) -> str:
    s = (val or "").strip()
    s = _RE_LEADING_NUM.sub("", s).strip()
    s = s.strip('"').strip("'").strip("`").strip()
    # Strip again in case quotes wrapped a number like "1. foo"
    s = _RE_LEADING_NUM.sub("", s).strip()
    return s


def _call_llm_chat(messages: list, max_tokens: int) -> Optional[str]:
    payload = {
        "model": LLAMA_GGUF_NAME,
        "messages": messages,
        "temperature": 0.05,
        "top_p": 0.9,
        "max_tokens": max_tokens,
        "stream": False,
    }
    try:
        req = urllib.request.Request(
            f"{LLAMA_URL}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=20.0) as r:
            resp = json.loads(r.read().decode("utf-8"))
        return (((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    except Exception:
        return None


def _llm_translate_single(direction: str, item: str) -> Optional[str]:
    if direction == "zh-en":
        msgs = [
            {
                "role": "system",
                "content": (
                    "You are a Chinese-to-English translator for photorealistic AI image prompts. "
                    "Output ONLY the natural English translation. NEVER output any Chinese characters, "
                    "numbers, bullets, or explanations."
                ),
            },
            {"role": "user", "content": item},
        ]
    else:
        msgs = [
            {
                "role": "system",
                "content": (
                    "将输入的英文AI绘画提示词直接翻译成简洁自然的简体中文。只输出中文译文，不要编号和解释。"
                ),
            },
            {"role": "user", "content": item},
        ]
    raw = _call_llm_chat(msgs, max_tokens=min(256, max(48, len(item) * 3 + 24)))
    if not raw:
        return None
    first = _clean_llm_item(raw.splitlines()[0])
    if direction == "zh-en" and (not first or _RE_HAS_CJK.search(first)):
        return None
    if direction == "en-zh" and (not first or not _RE_HAS_CJK.search(first)):
        return None
    return first


def _batch_llm(direction: str, texts: List[str]) -> Optional[List[str]]:
    """Translate prompt segments via local Qwen2.5-1.5B in small validated chunks (max 6/call).
    Strictly validates output language (zero CJK leak on zh-en) and strips any stray numbering.
    """
    if not texts:
        return []
    if not _ensure_local_llm(wait_ready_sec=6.0):
        return None

    uniq: List[str] = []
    seen: Dict[str, int] = {}
    for t in texts:
        if t not in seen:
            seen[t] = len(uniq)
            uniq.append(t)

    if direction == "zh-en":
        sys_msg = (
            "Translate each numbered Chinese AI-image prompt phrase into concise English ONLY. "
            "Rules: keep exact line count and `[1]`, `[2]` tags; NEVER output Chinese characters; "
            "NEVER merge lines; output ONLY the translated lines. "
            "Example:\nInput:\n[1] 穿着黑色大衣\n[2] 脚穿酒红漆皮细高跟\n"
            "Output:\n[1] wearing a black overcoat\n[2] wearing glossy dark red patent leather stiletto heels"
        )
    else:
        sys_msg = (
            "将每条带方括号编号的英文AI绘画提示词翻译为简洁中文。"
            "规则：严格保持相同的 `[1]`、`[2]` 编号和行数，绝不合并，只输出中文译文。"
            "示例：\n输入：\n[1] wearing a black overcoat\n[2] platform heels\n"
            "输出：\n[1] 身穿黑色大衣\n[2] 带防水台的高跟鞋"
        )

    chunk_size = 6
    uniq_out: List[Optional[str]] = [None] * len(uniq)

    for start in range(0, len(uniq), chunk_size):
        chunk = uniq[start : start + chunk_size]
        user_msg = "\n".join(f"[{i + 1}] {item}" for i, item in enumerate(chunk))
        content = _call_llm_chat(
            [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": user_msg},
            ],
            max_tokens=min(768, max(96, sum(len(x) for x in chunk) * 3 + 48)),
        )
        if content:
            parsed: Dict[int, str] = {}
            for ln in content.splitlines():
                ln_s = ln.strip()
                if not ln_s:
                    continue
                m = re.match(r"^(?:\[(\d+)\]|(\d+)\s*[.、:：)\]])\s*(.+)$", ln_s)
                if m:
                    num = int(m.group(1) or m.group(2))
                    val = _clean_llm_item(m.group(3))
                    if 1 <= num <= len(chunk) and num not in parsed and val:
                        parsed[num] = val
            for i in range(len(chunk)):
                val = parsed.get(i + 1)
                if not val:
                    continue
                if direction == "zh-en" and _RE_HAS_CJK.search(val):
                    continue  # Reject leaked Chinese!
                if direction == "en-zh" and not _RE_HAS_CJK.search(val):
                    continue
                uniq_out[start + i] = val

    # Repair any missing or language-rejected items individually (Qwen single -> MarianMT fallback)
    marian_fallback_indices: List[int] = []
    for idx, val in enumerate(uniq_out):
        if val is not None:
            continue
        repaired = _llm_translate_single(direction, uniq[idx])
        if repaired is not None:
            uniq_out[idx] = repaired
        else:
            marian_fallback_indices.append(idx)

    if marian_fallback_indices:
        try:
            fb_inputs = [uniq[i] for i in marian_fallback_indices]
            fb_outs = _batch_marian(direction, fb_inputs)
            for i, out_s in zip(marian_fallback_indices, fb_outs):
                cleaned = _clean_llm_item(out_s)
                if direction == "zh-en" and _RE_HAS_CJK.search(cleaned):
                    cleaned = _RE_HAS_CJK.sub("", cleaned).strip()
                uniq_out[i] = cleaned or uniq[i]
        except Exception:
            for i in marian_fallback_indices:
                uniq_out[i] = uniq[i]

    return [uniq_out[seen[t]] or t for t in texts]


def _batch_marian(direction: str, texts: List[str]) -> List[str]:
    if not texts:
        return []
    bundle = _ensure_marian_model(direction)
    if bundle is None:
        raise RuntimeError(f"本地离线翻译模型未就绪 ({direction})")

    import torch
    tok = bundle["tokenizer"]
    mdl = bundle["model"]

    uniq: List[str] = []
    seen: Dict[str, int] = {}
    for t in texts:
        if t not in seen:
            seen[t] = len(uniq)
            uniq.append(t)

    uniq_out: List[str] = []
    batch_size = 24
    with torch.inference_mode():
        for i in range(0, len(uniq), batch_size):
            batch = uniq[i : i + batch_size]
            enc = tok(batch, return_tensors="pt", padding=True, truncation=True, max_length=256)
            max_new = min(192, max(24, int(enc["input_ids"].shape[1] * 2.2) + 12))
            gen = mdl.generate(
                **enc,
                max_new_tokens=max_new,
                num_beams=2,
                do_sample=False,
                no_repeat_ngram_size=3,
                repetition_penalty=1.15,
            )
            decoded = tok.batch_decode(gen, skip_special_tokens=True)
            uniq_out.extend(decoded)

    return [uniq_out[seen[t]] for t in texts]


def _batch_neural(direction: str, texts: List[str], pre_zh: Optional[List[Tuple[str, str]]] = None) -> Tuple[List[str], str]:
    """Run Layer 3A (local Qwen2.5-1.5B CPU) first, falling back to Layer 3B (local MarianMT)."""
    llm_out = _batch_llm(direction, texts)
    if llm_out is not None:
        return llm_out, "local_qwen"

    marian_in = texts
    if direction == "zh-en" and pre_zh:
        marian_in = []
        for t in texts:
            cur = t
            for src_p, dst_p in pre_zh:
                if src_p in cur:
                    cur = cur.replace(src_p, dst_p)
            marian_in.append(cur)
    return _batch_marian(direction, marian_in), "local_marian"


def _postprocess_en_segment(orig_zh: str, en: str, post_rules: List[Tuple[re.Pattern, str]]) -> str:
    s = _clean_llm_item(en)
    for pat, repl in post_rules:
        s = pat.sub(repl, s)
    s = re.sub(r"\s+", " ", s).strip()
    if s.endswith(".") and not orig_zh.rstrip().endswith(("。", ".")):
        if s.count(".") == 1 and len(s) < 180:
            s = s[:-1].strip()
    if (
        len(orig_zh) <= 8
        and not any(w in orig_zh for w in ("一个", "一位", "一只", "一条", "一双", "一场"))
        and len(s.split()) <= 4
    ):
        s = re.sub(r"^(?:The|A|An)\s+", "", s)
    if (
        len(orig_zh) <= 24
        and not re.match(r"^(Shanghai|Chinese|East Asian|DSLR|AI|CG|3D|LoRA|So Kate|SeedVR|I\b)", s)
        and re.match(r"^[A-Z][a-z]", s)
    ):
        s = s[0].lower() + s[1:]
    return s


def _split_en_clauses_with_seps(text: str) -> List[Tuple[str, str]]:
    """Split an English line into (clause, trailing_sep) pairs on commas, semicolons, and sentence periods.
    Preserves weights/numbers like 1.4 or 12.5 without splitting on decimal dots.
    """
    s = (text or "").strip()
    if not s:
        return []
    # Split on comma/semicolon OR sentence-ending period/!/? followed by space or end-of-string
    pattern = re.compile(r"([,;]+\s*|[.!?]+(?:\s+|$))")
    out: List[Tuple[str, str]] = []
    pos = 0
    for m in pattern.finditer(s):
        seg = s[pos : m.start()].strip()
        sep = m.group(1)
        if seg:
            out.append((seg, sep))
        pos = m.end()
    tail = s[pos:].strip()
    if tail:
        out.append((tail, ""))
    return out


def _translate_en_segments(en_items: List[str], dicts: dict) -> List[str]:
    """Translate a list of English segments to Chinese 1-to-1 (preserving length & order)."""
    if not en_items:
        return []
    en_to_zh = dicts["en_to_zh"]
    results: List[Optional[str]] = [None] * len(en_items)
    pending_indices: List[int] = []
    pending_wrappers: List[Tuple[str, str, str]] = []
    pending_inputs: List[str] = []

    for idx, part in enumerate(en_items):
        p = (part or "").strip()
        if not p or p == "BREAK" or _RE_LORA_OR_FLAG.match(p) or not _RE_HAS_ALPHA.search(p):
            results[idx] = p
            continue

        prefix, inner, suffix = _strip_wrapper(p)
        if not inner or not _RE_HAS_ALPHA.search(inner):
            results[idx] = p
            continue

        ek = _normalize_en_key(inner)
        if ek in en_to_zh:
            results[idx] = f"{prefix}{en_to_zh[ek]}{suffix}"
            continue

        cached = _cache_get("en-zh", inner)
        if cached is not None:
            results[idx] = f"{prefix}{cached}{suffix}"
            continue

        pending_indices.append(idx)
        pending_wrappers.append((prefix, inner, suffix))
        pending_inputs.append(inner)

    if pending_inputs:
        outputs, _ = _batch_neural("en-zh", pending_inputs)
        for idx, (prefix, orig_inner, suffix), raw_zh in zip(pending_indices, pending_wrappers, outputs):
            clean_zh = (raw_zh or "").strip().strip("。")
            if clean_zh:
                _cache_put("en-zh", orig_inner, clean_zh)
                results[idx] = f"{prefix}{clean_zh}{suffix}"
            else:
                results[idx] = f"{prefix}{orig_inner}{suffix}"

    return [r if r is not None else "" for r in results]


def _translate_line_zh_to_en_segments(line: str, dicts: dict) -> Tuple[List[dict], int, int, str]:
    """Translate one line zh->en returning exact 1-to-1 segments: [{en, sep_en, sep_zh}]."""
    stripped = line.strip()
    if not stripped:
        return [], 0, 0, ""
    if stripped == "BREAK":
        return [{"en": "BREAK", "sep_en": "\n", "sep_zh": "\n", "is_break": True}], 0, 0, ""
    if not _RE_HAS_NON_ASCII.search(stripped):
        pairs = _split_en_clauses_with_seps(stripped)
        segs = []
        for idx, (clause, sep) in enumerate(pairs):
            is_last = idx == len(pairs) - 1
            is_sent = sep.strip().startswith((".", "!", "?"))
            segs.append({
                "en": clause,
                "sep_en": "" if (is_last and not sep) else (sep if sep else ", "),
                "sep_zh": "" if (is_last and not sep) else ("。" if is_sent else "，"),
            })
        return segs, 0, 0, ""

    if any(ch in stripped for ch in "，,；;、。"):
        raw_parts = [p.strip() for p in _RE_SPLIT_DELIMS.split(stripped) if p.strip() and not _RE_SPLIT_DELIMS.fullmatch(p.strip())]
    else:
        raw_parts = [stripped]

    zh_to_en = dicts["zh_to_en"]
    pre_zh = dicts["pre_zh"]
    post_en = dicts["post_en"]

    results: List[Optional[str]] = [None] * len(raw_parts)
    pending_indices: List[int] = []
    pending_wrappers: List[Tuple[str, str, str]] = []
    pending_inputs: List[str] = []
    dict_hits = 0

    for idx, part in enumerate(raw_parts):
        if part == "BREAK" or _RE_LORA_OR_FLAG.match(part) or not _RE_HAS_NON_ASCII.search(part):
            results[idx] = part
            continue

        prefix, inner, suffix = _strip_wrapper(part)
        if not inner or not _RE_HAS_NON_ASCII.search(inner):
            results[idx] = part
            continue

        nk = _normalize_zh_key(inner)
        if nk in zh_to_en:
            results[idx] = f"{prefix}{zh_to_en[nk]}{suffix}"
            dict_hits += 1
            continue

        cached = _cache_get("zh-en", inner)
        if cached is not None:
            results[idx] = f"{prefix}{cached}{suffix}"
            dict_hits += 1
            continue

        pending_indices.append(idx)
        pending_wrappers.append((prefix, inner, suffix))
        pending_inputs.append(inner)

    nmt_calls = len(pending_inputs)
    neural_used = ""
    if pending_inputs:
        try:
            outputs, neural_used = _batch_neural("zh-en", pending_inputs, pre_zh=pre_zh)
        except Exception:
            # Local neural engines not installed; leave pending segments intact for user-configured online fallback
            outputs = list(pending_inputs)
            neural_used = ""
            nmt_calls = 0
        for idx, (prefix, orig_inner, suffix), raw_en in zip(pending_indices, pending_wrappers, outputs):
            clean_en = _postprocess_en_segment(orig_inner, raw_en, post_en)
            if clean_en:
                _cache_put("zh-en", orig_inner, clean_en)
                results[idx] = f"{prefix}{clean_en}{suffix}"
            else:
                results[idx] = f"{prefix}{orig_inner}{suffix}"

    segs: List[dict] = []
    valid = [r for r in results if r]
    for idx, en_val in enumerate(valid):
        is_last = idx == len(valid) - 1
        segs.append({
            "en": en_val,
            "sep_en": "" if is_last else ", ",
            "sep_zh": "" if is_last else "，",
        })
    return segs, dict_hits, nmt_calls, neural_used


def _translate_line_zh_to_en(line: str, dicts: dict) -> Tuple[str, int, int, str]:
    segs, dh, nc, nu = _translate_line_zh_to_en_segments(line, dicts)
    out = "".join(s["en"] + s["sep_en"] for s in segs).strip()
    return out, dh, nc, nu


def _translate_line_en_to_zh(line: str, dicts: dict) -> str:
    stripped = line.strip()
    if not stripped:
        return ""
    if stripped == "BREAK":
        return "BREAK"
    if not _RE_HAS_ALPHA.search(stripped):
        return stripped

    pairs = _split_en_clauses_with_seps(stripped)
    if not pairs:
        return stripped
    zh_list = _translate_en_segments([c for c, _ in pairs], dicts)
    parts: List[str] = []
    for idx, ((_, sep), zh_val) in enumerate(zip(pairs, zh_list)):
        if not zh_val:
            continue
        is_last = idx == len(pairs) - 1
        is_sent = sep.strip().startswith((".", "!", "?"))
        zh_sep = ("。" if is_sent else "") if is_last else ("。" if is_sent else "，")
        parts.append(zh_val + zh_sep)
    return "".join(parts)


def translate_prompt_local(text: str, back_translate: bool = True, allow_online: bool = False) -> dict:
    """Fast, 100%-offline hybrid prompt translation preserving commas, weights, BREAK, and 1-to-1 segment alignment."""
    t0 = time.perf_counter()
    raw = (text or "").strip()
    if not raw:
        return {
            "ok": True,
            "english": "",
            "back_text": "",
            "segments": [],
            "detected_lang": "auto",
            "engine": "local",
            "elapsed_ms": 0,
            "dict_hits": 0,
            "nmt_segments": 0,
        }

    dicts = _load_dicts_if_needed()
    has_cjk = bool(_RE_HAS_CJK.search(raw))
    has_non_ascii = bool(_RE_HAS_NON_ASCII.search(raw))
    detected_lang = "zh-CN" if has_cjk else ("auto" if has_non_ascii else "en")

    total_dict_hits = 0
    total_nmt = 0
    neural_used = ""

    normalized = re.sub(r"\s*\bBREAK\b\s*", "\nBREAK\n", raw)
    raw_lines = [ln for ln in normalized.splitlines() if ln.strip()]

    all_segments: List[dict] = []
    out_lines: List[str] = []

    for line_idx, line in enumerate(raw_lines):
        segs, dh, nc, nu = _translate_line_zh_to_en_segments(line, dicts)
        total_dict_hits += dh
        total_nmt += nc
        if nu:
            neural_used = nu
        if not segs:
            continue
        line_en = "".join(s["en"] + s["sep_en"] for s in segs).strip()
        if line_en:
            out_lines.append(line_en)
        is_last_line = line_idx == len(raw_lines) - 1
        for s_i, s in enumerate(segs):
            item = dict(s)
            if s_i == len(segs) - 1 and not is_last_line and not item.get("is_break"):
                item["newline_after"] = True
            all_segments.append(item)

    en_text = raw if not has_non_ascii else "\n".join(out_lines)

    back_text = ""
    if back_translate and all_segments:
        try:
            translatable_idx = [i for i, s in enumerate(all_segments) if not s.get("is_break")]
            en_list = [all_segments[i]["en"] for i in translatable_idx]
            zh_list = _translate_en_segments(en_list, dicts)
            for idx, zh_val in zip(translatable_idx, zh_list):
                all_segments[idx]["zh"] = zh_val
            for s in all_segments:
                if s.get("is_break"):
                    s["zh"] = "BREAK"

            zh_parts: List[str] = []
            for s in all_segments:
                if s.get("is_break"):
                    zh_parts.append("\nBREAK\n")
                else:
                    zh_parts.append((s.get("zh") or "") + (s.get("sep_zh") or ""))
                    if s.get("newline_after"):
                        zh_parts.append("\n")
            back_text = re.sub(r"\n{2,}", "\n", "".join(zh_parts)).strip()
        except Exception:
            back_text = ""

    # P0-08: Only call online provider when explicitly allowed AND online_provider != "none"
    if allow_online and has_cjk and _RE_HAS_CJK.search(en_text) and total_nmt == 0:
        online_res, online_eng = translate_online_text(en_text, src="zh", dst="en")
        if online_res and online_res.strip():
            en_text = online_res.strip()
            neural_used = online_eng
            all_segments = [{"en": en_text, "zh": raw, "sep_en": "", "sep_zh": ""}]

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    if total_nmt == 0 and total_dict_hits > 0 and not neural_used:
        engine_label = "local_dict"
    elif neural_used:
        engine_label = neural_used
    else:
        engine_label = "local_passthrough"

    return {
        "ok": True,
        "english": en_text,
        "back_text": back_text,
        "segments": all_segments,
        "detected_lang": detected_lang,
        "engine": engine_label,
        "elapsed_ms": elapsed_ms,
        "dict_hits": total_dict_hits,
        "nmt_segments": total_nmt,
    }


def translate_online_text(text: str, src: str = "zh", dst: str = "en", provider: Optional[str] = None) -> Tuple[str, str]:
    """Translate text using user-selected online provider: google (default) | free_direct | baidu | openai | none."""
    raw = (text or "").strip()
    if not raw:
        return "", ""
    full_cfg = nb_cfg.load_config()
    cfg = full_cfg.get("translator") or {}
    prov = (provider or cfg.get("online_provider") or "google").strip().lower()
    if prov == "none":
        return "", ""

    if prov == "google":
        try:
            q = urllib.parse.urlencode({"client": "gtx", "sl": src, "tl": dst, "dt": "t", "q": raw})
            req = urllib.request.Request(
                f"https://translate.googleapis.com/translate_a/single?{q}",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=4.5) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            if isinstance(data, list) and data and isinstance(data[0], list):
                out = "".join(str(part[0]) for part in data[0] if isinstance(part, list) and part and part[0])
                if out.strip():
                    return out.strip(), "online_google"
        except Exception:
            pass
        return "", ""

    if prov == "free_direct":
        try:
            pair = f"{'zh-CN' if src.startswith('zh') else src}|{'en' if dst.startswith('en') else dst}"
            q = urllib.parse.urlencode({"q": raw[:500], "langpair": pair})
            req = urllib.request.Request(
                f"https://api.mymemory.translated.net/get?{q}",
                headers={"User-Agent": "NoodleBox/0.1"},
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            out = str((data.get("responseData") or {}).get("translatedText") or "").strip()
            if out:
                return out, "online_free_direct"
        except Exception:
            pass
        return "", ""

    if prov == "baidu":
        appid = (cfg.get("baidu_appid") or "").strip()
        key, unreadable = nb_cfg.get_usable_secret(full_cfg, "translator", "baidu_key")
        if unreadable or not appid or not key:
            return "", ""
        try:
            salt = str(random.randint(10000, 99999))
            sign = hashlib.md5(f"{appid}{raw}{salt}{key}".encode("utf-8")).hexdigest()
            body = urllib.parse.urlencode({
                "q": raw,
                "from": "zh" if src.startswith("zh") else "auto",
                "to": "en" if dst.startswith("en") else "zh",
                "appid": appid,
                "salt": salt,
                "sign": sign,
            }).encode("utf-8")
            req = urllib.request.Request("https://fanyi-api.baidu.com/api/trans/vip/translate", data=body)
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            items = data.get("trans_result") or []
            out = "\n".join(str(it.get("dst") or "") for it in items).strip()
            if out:
                return out, "online_baidu"
        except Exception:
            pass
        return "", ""

    if prov == "openai":
        base = (cfg.get("openai_base_url") or "").strip().rstrip("/")
        api_key, unreadable = nb_cfg.get_usable_secret(full_cfg, "translator", "openai_api_key")
        model = (cfg.get("openai_model") or "gpt-4o-mini").strip()
        if not base or unreadable:
            return "", ""
        try:
            endpoint = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
            sys_msg = (
                "Translate AI image prompts concisely into English comma-separated tags/phrases. Preserve weights like (word:1.3), BREAK, and <lora:...>. Output ONLY the translation."
                if dst.lower().startswith("en")
                else "Translate AI image prompt tags concisely into Simplified Chinese. Preserve structure and weights. Output ONLY the translation."
            )
            payload = json.dumps({
                "model": model,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": raw},
                ],
            }).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            req = urllib.request.Request(endpoint, data=payload, headers=headers)
            with urllib.request.urlopen(req, timeout=12.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            out = str((((data.get("choices") or [{}])[0].get("message") or {}).get("content")) or "").strip()
            if out:
                return out, "online_openai"
        except Exception:
            pass
        return "", ""

    return "", ""
