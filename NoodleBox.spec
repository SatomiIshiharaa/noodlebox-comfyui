# -*- mode: python ; coding: utf-8 -*-
"""NoodleBox · ComfyUI Desktop — PyInstaller Portable (--onedir) Spec.
Explicitly excludes heavy ML/AI runtimes (torch, transformers, onnxruntime, etc.)
so the portable package stays lightweight (~25-45 MB).
"""

from pathlib import Path

block_cipher = None
ROOT = Path(SPECPATH).resolve()

datas = [
    (str(ROOT / "static"), "static"),
    (str(ROOT / "workflows_builtin"), "workflows_builtin"),
    (str(ROOT / "prompt_dict.json"), "."),
    (str(ROOT / "NOODLEBOX_AGENT_GUIDE.md"), "."),
    (str(ROOT / "LICENSE"), "."),
]

hiddenimports = [
    "noodlebox_config",
    "noodlebox_addons",
    "server",
    "prompt_translator",
    "image_tagger",
    "aiohttp",
    "PIL",
    "PIL.Image",
    "PIL.PngImagePlugin",
    "webview",
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "clr",
    "pythonnet",
]

excludes = [
    "torch",
    "torchvision",
    "torchaudio",
    "transformers",
    "tokenizers",
    "sentencepiece",
    "safetensors",
    "onnx",
    "onnxruntime",
    "scipy",
    "sklearn",
    "pandas",
    "matplotlib",
    "cv2",
    "sympy",
    "triton",
    "xformers",
    "bitsandbytes",
    "tensorflow",
    "keras",
    "jax",
    "nvidia",
    "cuda",
    "cupy",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "tkinter",
    "unittest",
    "pytest",
    "IPython",
    "jupyter",
    "notebook",
    "setuptools",
    "pip",
]

a = Analysis(
    [str(ROOT / "app_window.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NoodleBox",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "static" / "icon.ico"),
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="NoodleBox",
)
