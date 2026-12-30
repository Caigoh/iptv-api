"""进程管理：启动/守护 nginx、gunicorn 服务、main.py 更新任务，并支持重启。"""
import collections
import os
import signal
import subprocess
import threading
import time
from pathlib import Path

from panel import runtime


class Proc:
    def __init__(self, name, cmd, cwd, user=None, group=None):
        self.name = name
        self.cmd = cmd
        self.cwd = cwd
        self.user = user
        self.group = group
        self.proc = None
        self.started_at = None
        self.restarts = 0
        self.last_exit_code = None
        self.last_exit_at = None
        self._lock = threading.Lock()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, env_extra=None):
        env = os.environ.copy()
        env.update(env_extra or {})
        kwargs = {}
        if self.user is not None:
            kwargs["user"] = self.user
            kwargs["extra_groups"] = []
        if self.group is not None:
            kwargs["group"] = self.group
        self.proc = subprocess.Popen(self.cmd, cwd=self.cwd, env=env, **kwargs)
        self.started_at = time.time()

    def stop(self, timeout=8):
        proc = self.proc
        if proc is None:
            return
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=timeout)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                    proc.wait(timeout=3)
                except Exception:  # noqa: BLE001
                    pass
        self.last_exit_code = proc.returncode
        self.last_exit_at = time.time()
        self.proc = None

    def info(self):
        with self._lock:
            return {
                "name": self.name,
                "alive": self.alive(),
                "pid": self.proc.pid if self.proc else None,
                "started_at": self.started_at,
                "restarts": self.restarts,
                "last_exit_code": self.last_exit_code,
                "last_exit_at": self.last_exit_at,
            }


class ProcessManager:
    def __init__(self):
        self.app_dir = os.environ.get("APP_WORKDIR", "/iptv-api")
        self.python = os.path.join(self.app_dir, ".venv", "bin", "python")
        if not os.path.exists(self.python):
            import sys
            self.python = sys.executable
        self.app_port = str(os.environ.get("APP_PORT", "5180"))
        self.http_port = str(os.environ.get("SERVICE_PORT") or os.environ.get("NGINX_HTTP_PORT") or "8080")
        self.rtmp_port = str(os.environ.get("NGINX_RTMP_PORT", "1935"))
        self.panel_port = int(os.environ.get("PANEL_PORT", "8081"))
        self.lock = threading.RLock()
        self.stopping = threading.Event()
        self.events = collections.deque(maxlen=40)
        self.procs = {
            "nginx": Proc("nginx", ["nginx", "-g", "daemon off;"], "/"),
            "service": Proc("service", [
                self.python, "-u", "-m", "gunicorn", "service.app:app",
                "-b", f"127.0.0.1:{self.app_port}",
                "--workers=1", "--timeout=1000",
            ], self.app_dir),
            "main": Proc("main", [self.python, "-u", "main.py"], self.app_dir),
        }
        if (os.environ.get("YSP_ENABLED") or "").lower() in ("1", "true", "yes", "on"):
            script = os.environ.get("YSP_SCRIPT", "/opt/ysp/ysp-live.py")
            if os.path.exists(script):
                self.procs["ysp"] = self._build_ysp_proc()
            else:
                self.events.appendleft({"time": time.time(), "text": "未找到央视频网关脚本，已跳过启动"})
        self._watchdog = None

    def _build_ysp_proc(self):
        script = os.environ.get("YSP_SCRIPT", "/opt/ysp/ysp-live.py")
        port = str(os.environ.get("YSP_PORT", "8768"))
        bind = os.environ.get("YSP_BIND", "0.0.0.0")
        data_dir = os.environ.get("YSP_DATA_DIR", "/ysp-data")
        cache_mb = str(os.environ.get("YSP_CACHE_MB", "64"))
        zap_debounce = (os.environ.get("YSP_ZAP_DEBOUNCE") or "0").strip()
        cmd = [
            self.python, "-u", script, port, "--bind", bind,
            "--no-engine", "--data-dir", data_dir, "--cache-mb", cache_mb,
        ]
        if zap_debounce:
            cmd += ["--zap-debounce", zap_debounce]
        return Proc("ysp", cmd, "/", user=65534, group=65534)

    # ---------- preparation ----------
    def prepare(self):
        self._prepare_nginx_conf()
        try:
            runtime.restore_snapshot()
        except Exception as exc:  # noqa: BLE001
            self._event(f"恢复结果快照失败：{exc}")
        os.makedirs("/tmp/hls", exist_ok=True)
        os.makedirs(runtime.LOG_DIR, exist_ok=True)
        if "ysp" in self.procs:
            self._prepare_ysp_data()

    def _prepare_ysp_data(self):
        data_dir = os.environ.get("YSP_DATA_DIR", "/ysp-data")
        os.makedirs(data_dir, exist_ok=True)
        try:
            paths = [data_dir] + [os.path.join(data_dir, name) for name in os.listdir(data_dir)]
            for path in paths:
                os.chown(path, 65534, 65534)
        except OSError as exc:
            self._event(f"央视频数据目录权限处理失败：{exc}")

    def _prepare_nginx_conf(self):
        template = Path("/etc/nginx/nginx.conf.template")
        if not template.exists():
            self._event("未找到 nginx 模板，跳过 nginx 配置生成")
            return
        content = template.read_text(encoding="utf-8")
        ipv6_listen = f"listen [::]:{self.http_port};" if Path("/proc/net/if_inet6").exists() else ""
        content = (content
                   .replace("${APP_PORT}", self.app_port)
                   .replace("${NGINX_HTTP_PORT}", self.http_port)
                   .replace("${NGINX_RTMP_PORT}", self.rtmp_port)
                   .replace("${IPV6_HTTP_LISTEN}", ipv6_listen))
        Path("/etc/nginx/nginx.conf").write_text(content, encoding="utf-8")

    # ---------- lifecycle ----------
    def _event(self, text):
        self.events.appendleft({"time": time.time(), "text": text})

    def start_all(self):
        with self.lock:
            self._event("启动 IPTV-API 面板与服务")
            if not self.procs["service"].alive():
                self.procs["service"].start()
            if not self.procs["nginx"].alive():
                self.procs["nginx"].start()
            if "ysp" in self.procs and not self.procs["ysp"].alive():
                self.procs["ysp"].start()
            if not self.procs["main"].alive():
                self.procs["main"].start()

    def _restart_one(self, proc, env_extra=None):
        proc.stop()
        proc.start(env_extra)
        return proc.info()

    def restart_app(self, trigger_update=False, restart_service=True):
        """重启更新进程（可强制立即更新）与服务进程，使新配置生效。"""
        with self.lock:
            events = []
            if trigger_update:
                # 用环境变量覆盖 update_startup，保证「立即更新」一定执行一次
                self._restart_one(self.procs["main"], {"UPDATE_STARTUP": "True"})
                events.append("已触发更新进程（立即开始采集/测速）")
            else:
                self._restart_one(self.procs["main"])
                events.append("已重启更新进程")
            if restart_service:
                self._restart_one(self.procs["service"])
                events.append("已重启 Web 服务")
            for text in events:
                self._event(text)
            return events

    def stop_all(self):
        self.stopping.set()
        with self.lock:
            for name in ("ysp", "main", "service", "nginx"):
                try:
                    self.procs[name].stop(timeout=5)
                except Exception:  # noqa: BLE001
                    pass
            self._event("面板退出，已停止子进程")

    # ---------- watchdog ----------
    def start_watchdog(self):
        self._watchdog = threading.Thread(target=self._watch_loop, name="proc-watchdog", daemon=True)
        self._watchdog.start()

    def _watch_loop(self):
        while not self.stopping.wait(3):
            with self.lock:
                if self.stopping.is_set():
                    break
                for name in ("service", "ysp", "nginx", "main"):
                    proc = self.procs[name]
                    if proc.proc is None:
                        continue
                    code = proc.proc.poll()
                    if code is not None:
                        proc.last_exit_code = code
                        proc.last_exit_at = time.time()
                        proc.proc = None
                        if name == "main" and code == 0:
                            # 没有配置定时任务时 main 会正常跑完一次后退出，不自动重启（避免死循环更新）
                            self._event("更新进程已结束（未配置定时任务），可点「立即更新」再次运行")
                            continue
                        proc.restarts += 1
                        self._event(f"{name} 进程异常退出（code={code}），已自动重启")
                        try:
                            proc.start()
                        except Exception as exc:  # noqa: BLE001
                            self._event(f"{name} 重启失败：{exc}")

    # ---------- info ----------
    def snapshot(self):
        with self.lock:
            procs = {name: proc.info() for name, proc in self.procs.items()}
            events = list(self.events)
        return {"processes": procs, "events": events}
