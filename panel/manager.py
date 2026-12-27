#!/usr/bin/env python3
"""IPTV-API 面板入口：管理 nginx / gunicorn / main.py 子进程并提供 Web 面板。"""
import os
import signal
import sys
import threading
import time

APP_ROOT = os.environ.get("APP_WORKDIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("APP_WORKDIR", APP_ROOT)
if APP_ROOT not in sys.path:
    sys.path.insert(0, APP_ROOT)

from werkzeug.serving import make_server  # noqa: E402

from panel import config_meta, runtime, web  # noqa: E402
from panel.procs import ProcessManager  # noqa: E402


def log(message):
    print(f"[panel] {message}", flush=True)


def main():
    os.chdir(APP_ROOT)
    manager = ProcessManager()
    manager.prepare()

    sampler = runtime.StatsSampler()
    sampler.start()

    stop_event = threading.Event()
    snapshot_thread = threading.Thread(
        target=runtime.snapshot_loop, args=(runtime.read_run_state, stop_event),
        name="snapshot-loop", daemon=True,
    )
    snapshot_thread.start()

    app = web.create_app(manager, sampler)
    server = make_server("0.0.0.0", manager.panel_port, app, threaded=True)
    server_thread = threading.Thread(target=server.serve_forever, name="panel-http", daemon=True)
    server_thread.start()
    log(f"面板已启动，端口 {manager.panel_port}")

    manager.start_all()
    manager.start_watchdog()

    shutting_down = threading.Event()

    def shutdown(*_args):
        if shutting_down.is_set():
            return
        shutting_down.set()
        log("收到退出信号，正在停止服务…")
        stop_event.set()
        try:
            manager.stop_all()
        finally:
            try:
                server.shutdown()
            except Exception:  # noqa: BLE001
                pass
            os._exit(0)

    signal.signal(signal.SIGTERM, lambda *a: threading.Thread(target=shutdown, args=a, daemon=True).start())
    signal.signal(signal.SIGINT, lambda *a: threading.Thread(target=shutdown, args=a, daemon=True).start())

    while not shutting_down.is_set():
        time.sleep(1)


if __name__ == "__main__":
    main()
