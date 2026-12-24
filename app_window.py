import os
import sys
import tempfile
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def _write_startup_error(text: str) -> None:
    for candidate in (
        os.path.join(_HERE, "data", "startup_error.log"),
        os.path.join(tempfile.gettempdir(), "noodlebox_startup_error.log"),
    ):
        try:
            os.makedirs(os.path.dirname(candidate), exist_ok=True)
            with open(candidate, "w", encoding="utf-8") as fp:
                fp.write(text)
            return
        except Exception:
            continue


try:
    import asyncio
    import threading
    import time
    from aiohttp import web
    import webview
    import noodlebox_config as nb_cfg
    import server as studio_server
    WEBVIEW_CACHE = str(nb_cfg.get_data_dir() / "_webview_cache")
except Exception:
    _write_startup_error(traceback.format_exc())
    raise


def _start_own_server() -> int:
    """Always start a dedicated aiohttp server for this window process.
    Tries preferred port 18188 first (retrying briefly if an old instance is exiting),
    and falls back to an OS-assigned free loopback port so ERR_CONNECTION_REFUSED is impossible.
    """
    ready = threading.Event()
    result = {"port": None, "error": None}

    def _run():
        import server as studio_server
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        app = studio_server.create_app()
        runner = web.AppRunner(app, access_log=None)
        loop.run_until_complete(runner.setup())

        bound_port = None
        # Try preferred port up to 3 times briefly, then fall back to port 0 (OS free port)
        for attempt in range(4):
            try_port = studio_server.STUDIO_PORT if attempt < 3 else 0
            try:
                site = web.TCPSite(runner, "127.0.0.1", try_port)
                loop.run_until_complete(site.start())
                sockets = site._server.sockets if site._server else []
                bound_port = sockets[0].getsockname()[1] if sockets else try_port
                app["runtime_info"]["bound_port"] = bound_port
                break
            except OSError as e:
                if attempt < 2:
                    time.sleep(0.15)
                elif attempt == 3:
                    result["error"] = e
        result["port"] = bound_port
        ready.set()
        if bound_port is not None:
            loop.run_forever()

    threading.Thread(target=_run, daemon=True).start()
    ready.wait(timeout=5.0)
    if not result["port"]:
        raise RuntimeError(f"Failed to start Studio local server: {result['error']}")
    return int(result["port"])


def main():
    port = _start_own_server()
    studio_url = f"http://127.0.0.1:{port}"

    prefs = studio_server._load_prefs_sync()
    win_cfg = prefs.get("window") if isinstance(prefs.get("window"), dict) else {}
    width = max(1024, int(win_cfg.get("width", 1380)))
    height = max(680, int(win_cfg.get("height", 880)))
    x = win_cfg.get("x")
    y = win_cfg.get("y")
    kwargs = {}
    if isinstance(x, int) and isinstance(y, int) and -200 <= x <= 4000 and -100 <= y <= 2500:
        kwargs["x"] = x
        kwargs["y"] = y

    theme = prefs.get("theme", "darkroom")
    bg_map = {"darkroom": "#0f1012", "slate": "#0d1117", "light": "#f4f5f7"}

    nb_conf = nb_cfg.load_config()
    win_title = nb_cfg.APP_NAME_EN if nb_conf.get("language") == "en" else nb_cfg.APP_NAME_ZH
    win = webview.create_window(
        title=win_title,
        url=studio_url,
        width=width,
        height=height,
        min_size=(1024, 680),
        background_color=bg_map.get(theme, "#0f1012"),
        text_select=True,
        **kwargs,
    )

    allow_close = {"flag": False}
    ui_ready = {"ok": False}
    last_close_click = {"ts": 0.0}

    def _mark_ui_ready():
        ui_ready["ok"] = True

    studio_server.UI_READY_CALLBACK = _mark_ui_ready

    def _save_geometry():
        try:
            if win.width >= 800 and win.height >= 500:
                studio_server._save_prefs_sync({
                    "window": {
                        "width": int(win.width),
                        "height": int(win.height),
                        "x": int(win.x),
                        "y": int(win.y),
                    }
                })
        except Exception:
            pass

    def _trigger_close_dialog():
        try:
            win.evaluate_js("window.showCloseDialog && window.showCloseDialog()")
        except Exception:
            pass

    def _handle_window_action(action: str):
        if action == "minimize":
            last_close_click["ts"] = 0.0
            threading.Timer(0.02, win.minimize).start()
        elif action == "quit":
            allow_close["flag"] = True
            _save_geometry()
            def _do_destroy():
                try:
                    if getattr(studio_server, "_local_translator", None):
                        studio_server._local_translator.stop_local_llm()
                    if getattr(studio_server, "_image_tagger", None):
                        studio_server._image_tagger.stop_vision_llm()
                except Exception:
                    pass
                try:
                    win.destroy()
                except Exception:
                    pass
                os._exit(0)
            threading.Timer(0.03, _do_destroy).start()

    studio_server.WINDOW_ACTION_CALLBACK = _handle_window_action

    def _on_closing():
        now = time.monotonic()
        # Fail-safe: never block closing if explicitly quitting, if UI hasn't loaded,
        # or if user double-clicks X within 2.5s.
        if allow_close["flag"] or not ui_ready["ok"] or (now - last_close_click["ts"] < 2.5):
            _save_geometry()
            return True

        cur_prefs = studio_server._load_prefs_sync()
        behavior = (cur_prefs.get("close_behavior") or "ask").lower()

        if behavior == "quit":
            _save_geometry()
            if cur_prefs.get("stop_comfy_on_exit"):
                studio_server._stop_comfy_sync()
            return True

        if behavior == "minimize":
            threading.Timer(0.02, win.minimize).start()
            return False

        last_close_click["ts"] = now
        threading.Timer(0.03, _trigger_close_dialog).start()
        return False

    win.events.closing += _on_closing
    os.makedirs(WEBVIEW_CACHE, exist_ok=True)
    webview.start(gui="edgechromium", private_mode=False, storage_path=WEBVIEW_CACHE)
    try:
        if getattr(studio_server, "_local_translator", None):
            studio_server._local_translator.stop_local_llm()
        if getattr(studio_server, "_image_tagger", None):
            studio_server._image_tagger.stop_vision_llm()
    except Exception:
        pass
    os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        _write_startup_error(traceback.format_exc())
        raise
