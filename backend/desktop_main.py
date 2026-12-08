# -*- coding: utf-8 -*-
"""武汉慢跑适宜性与路线推荐系统 — Windows 桌面端启动入口。

单进程模式：
1. 在后台线程启动 FastAPI（自动挂载前端静态产物 ``frontend_dist``）；
2. 使用 pywebview（Edge WebView2）创建桌面窗口，先展示加载过渡页；
3. 轮询 ``/health`` 就绪后自动切入主界面，窗口关闭后优雅退出服务；
4. 支持 ``--smoke-test`` 参数进行无 GUI 自动化接口与静态资源验证。
"""
from __future__ import annotations

import json
import logging
import multiprocessing
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

# 确保源码态直接运行时也能导入 app.*
_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import uvicorn  # noqa: E402

from app import api, paths  # noqa: E402

APP_TITLE = "武汉慢跑适宜性与路线推荐"
HEALTH_TIMEOUT_SEC = 60.0

SPLASH_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>武汉慢跑适宜性与路线推荐</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    background: linear-gradient(135deg, #f3f7f4 0%, #e7f0ea 100%);
    font-family: "Microsoft YaHei", "PingFang SC", system-ui, sans-serif;
    color: #1f2937;
    user-select: none;
  }
  .card {
    background: rgba(255, 255, 255, 0.92);
    border: 1px solid #d7e3db;
    border-radius: 16px;
    padding: 40px 52px;
    text-align: center;
    box-shadow: 0 18px 45px rgba(24, 58, 42, 0.08);
    max-width: 460px;
  }
  .spinner {
    width: 44px;
    height: 44px;
    margin: 0 auto 22px;
    border: 4px solid #dce9e1;
    border-top-color: #15803d;
    border-radius: 50%;
    animation: spin 0.9s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
  h1 { font-size: 20px; font-weight: 600; margin-bottom: 10px; color: #14532d; }
  p { font-size: 14px; color: #4b5563; line-height: 1.6; }
  .sub { margin-top: 10px; font-size: 12px; color: #6b7280; }
</style>
</head>
<body>
  <div class="card">
    <div class="spinner"></div>
    <h1>武汉慢跑适宜性与路线推荐</h1>
    <p>正在加载武汉 9.1 万段路网与评分数据，预计需要 3–5 秒…</p>
    <p class="sub">首次进入后所有离线分析与路线推荐均可本地即时响应</p>
  </div>
</body>
</html>
"""


def _error_html(message: str, log_path: Path) -> str:
    safe_msg = (
        message.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    safe_log = str(log_path).replace("&", "&amp;").replace("<", "&lt;")
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>{APP_TITLE} - 启动失败</title>
<style>
  body {{
    height: 100vh; margin: 0; display: flex; align-items: center; justify-content: center;
    background: #fef2f2; font-family: "Microsoft YaHei", system-ui, sans-serif; color: #7f1d1d;
  }}
  .box {{
    max-width: 560px; background: #fff; border: 1px solid #fecaca; border-radius: 12px;
    padding: 32px 36px; box-shadow: 0 12px 30px rgba(127, 29, 29, 0.08);
  }}
  h2 {{ font-size: 18px; margin: 0 0 12px; }}
  p {{ font-size: 14px; line-height: 1.6; color: #374151; margin: 8px 0; }}
  code {{
    display: block; background: #f9fafb; border: 1px solid #e5e7eb; padding: 10px 12px;
    border-radius: 6px; font-size: 12px; color: #111827; word-break: break-all; margin-top: 12px;
  }}
</style>
</head>
<body>
  <div class="box">
    <h2>应用启动失败</h2>
    <p>{safe_msg}</p>
    <p>请关闭窗口并查看同级目录下的日志文件排查：</p>
    <code>{safe_log}</code>
  </div>
</body>
</html>"""


def _setup_logging() -> Path:
    """配置 UTF-8 文件日志，并在无控制台窗口时接管 stdout/stderr。"""
    log_path = paths.APP_DIR / "app.log"
    log_file = open(log_path, "w", encoding="utf-8", buffering=1)
    log_file.write(
        f"=== {APP_TITLE} 启动于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===\n"
    )
    log_file.write(f"FROZEN={paths.FROZEN} APP_DIR={paths.APP_DIR} DATA={paths.DATA}\n")

    if sys.stdout is None:
        sys.stdout = log_file
    if sys.stderr is None:
        sys.stderr = log_file

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(log_file)],
        force=True,
    )
    return log_path


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_health(
    port: int,
    boot_state: dict[str, Any],
    timeout_sec: float = HEALTH_TIMEOUT_SEC,
) -> tuple[bool, str]:
    url = f"http://127.0.0.1:{port}/health"
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if boot_state.get("error"):
            return False, str(boot_state["error"])
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    payload = json.loads(resp.read().decode("utf-8"))
                    if payload.get("status") == "ok":
                        return True, ""
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.25)
    return False, f"后端服务在 {int(timeout_sec)} 秒内未就绪"


def _start_backend(port: int, boot_state: dict[str, Any]) -> tuple[uvicorn.Server, threading.Thread]:
    mounted = api.mount_frontend(paths.FRONTEND_DIST)
    logging.info("frontend_dist=%s mounted=%s", paths.FRONTEND_DIST, mounted)

    config = uvicorn.Config(
        api.app,
        host="127.0.0.1",
        port=port,
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(config)

    def _run() -> None:
        try:
            server.run()
        except Exception as exc:  # noqa: BLE001
            logging.exception("内嵌 Uvicorn 服务异常退出")
            boot_state["error"] = f"后端服务启动失败：{exc}"

    thread = threading.Thread(target=_run, name="fastapi-server", daemon=True)
    thread.start()
    return server, thread


def _http_get(url: str) -> tuple[int, bytes]:
    with urllib.request.urlopen(url, timeout=15) as resp:
        return int(resp.status), resp.read()


def _http_post_json(url: str, body: dict[str, Any]) -> tuple[int, bytes]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return int(resp.status), resp.read()


def _run_smoke_test(port: int, boot_state: dict[str, Any]) -> int:
    ok, err = _wait_for_health(port, boot_state)
    if not ok:
        print(f"SMOKE_FAIL health: {err}", flush=True)
        return 1

    base = f"http://127.0.0.1:{port}"
    checks: dict[str, Any] = {}

    status, body = _http_get(f"{base}/")
    assert status == 200 and b"<html" in body.lower(), f"/ invalid: {status}"
    checks["root"] = {"status": status, "bytes": len(body)}

    status, body = _http_get(f"{base}/geo/manifest.json")
    manifest = json.loads(body.decode("utf-8"))
    assert status == 200 and manifest, "/geo/manifest.json empty"
    checks["geo_manifest"] = {"status": status, "keys": len(manifest)}

    status, body = _http_get(f"{base}/api/meta")
    meta = json.loads(body.decode("utf-8"))
    assert status == 200 and meta.get("dataset") == "running/v1", "/api/meta invalid"
    checks["meta"] = {"status": status, "dataset": meta.get("dataset")}

    status, body = _http_get(f"{base}/api/hotspot")
    hotspot = json.loads(body.decode("utf-8"))
    assert status == 200 and len(hotspot.get("cells", [])) > 0, "/api/hotspot empty"
    checks["hotspot"] = {"status": status, "cells": len(hotspot.get("cells", []))}

    status, body = _http_get(
        f"{base}/api/segments?bbox=114.34,30.52,114.37,30.55&detail=basic"
    )
    segs = json.loads(body.decode("utf-8"))
    assert status == 200 and len(segs.get("features", [])) > 0, "/api/segments empty"
    checks["segments"] = {"status": status, "features": len(segs.get("features", []))}

    status, body = _http_post_json(
        f"{base}/api/routes",
        {
            "lng": 114.3547,
            "lat": 30.5342,
            "target_m": 5000,
            "mode": "loop",
            "prefs": {"green": 1.0, "safe": 1.0, "flat": 0.6},
        },
    )
    routes = json.loads(body.decode("utf-8"))
    features = routes.get("features", [])
    assert status == 200 and len(features) > 0, "/api/routes returned no loops"
    top_len = features[0]["properties"]["length_m"]
    assert 4250 <= top_len <= 5750, f"unexpected loop length: {top_len}"
    checks["routes"] = {
        "status": status,
        "count": len(features),
        "top_length_m": top_len,
        "top_score": features[0]["properties"]["score"],
    }

    summary = json.dumps({"ok": True, "port": port, "checks": checks}, ensure_ascii=False)
    print(summary, flush=True)
    logging.info("SMOKE_PASS %s", summary)
    return 0


def main() -> int:
    log_path = _setup_logging()
    port = _find_free_port()
    boot_state: dict[str, Any] = {"error": None}
    server, thread = _start_backend(port, boot_state)

    if "--smoke-test" in sys.argv:
        try:
            return _run_smoke_test(port, boot_state)
        except Exception as exc:  # noqa: BLE001
            logging.exception("冒烟测试失败")
            print(f"SMOKE_FAIL: {exc}", flush=True)
            return 1
        finally:
            server.should_exit = True
            thread.join(timeout=3.0)

    try:
        import webview  # noqa: WPS433 - 仅 GUI 模式需要
    except Exception as exc:  # noqa: BLE001
        logging.exception("导入 pywebview 失败，回退系统浏览器打开")
        ok, _ = _wait_for_health(port, boot_state)
        if ok:
            webbrowser.open(f"http://127.0.0.1:{port}/")
            thread.join()
            return 0
        return 1

    window = webview.create_window(
        APP_TITLE,
        html=SPLASH_HTML,
        width=1360,
        height=860,
        min_size=(1024, 680),
    )

    def _on_started(win: Any, srv_port: int, state: dict[str, Any], log_file: Path) -> None:
        ok, err = _wait_for_health(srv_port, state)
        if ok:
            win.load_url(f"http://127.0.0.1:{srv_port}/")
        else:
            logging.error("健康检查失败: %s", err)
            win.load_html(_error_html(err, log_file))

    try:
        webview.start(
            func=_on_started,
            args=(window, port, boot_state, log_path),
            gui="edgechromium",
        )
    except Exception as exc:  # noqa: BLE001
        logging.exception("WebView2 启动失败，尝试用系统浏览器打开: %s", exc)
        ok, _ = _wait_for_health(port, boot_state)
        if ok:
            webbrowser.open(f"http://127.0.0.1:{port}/")
            thread.join()
            return 0
        return 1
    finally:
        server.should_exit = True
        thread.join(timeout=3.0)

    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
