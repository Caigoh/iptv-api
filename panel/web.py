"""面板 Web 服务（Flask）：登录、状态、配置、文件、日志、任务控制。"""
import json
import os
import time
from functools import wraps

from flask import Flask, jsonify, request, send_from_directory, session

from panel import auth, config_meta, files_store, runtime, ysp

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
HOST_HTTP_PORT = os.environ.get("HOST_HTTP_PORT", "18080")


def _load_version():
    try:
        with open(os.path.join(config_meta.APP_ROOT, "version.json"), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data.get("version") or ""
    except (OSError, ValueError):
        return ""


def _base_url():
    settings = config_meta.merged_settings()
    public_url = (settings.get("public_url") or "").strip().rstrip("/")
    if public_url:
        return public_url
    host = request.host.split(":")[0] if request else "127.0.0.1"
    return f"http://{host}:{HOST_HTTP_PORT}"


def create_app(manager, sampler):
    app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")
    app.secret_key = auth.session_secret()
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_HTTPONLY"] = True

    def require_auth(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get("auth"):
                return jsonify({"ok": False, "error": "未登录"}), 401
            return fn(*args, **kwargs)
        return wrapper

    @app.route("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.route("/favicon.ico")
    def favicon():
        return ("", 204)

    @app.post("/api/login")
    def login():
        payload = request.get_json(silent=True) or {}
        if auth.verify(payload.get("password", "")):
            session["auth"] = True
            session.permanent = True
            return jsonify({"ok": True})
        time.sleep(0.4)
        return jsonify({"ok": False, "error": "密码不正确"}), 401

    @app.post("/api/logout")
    def logout():
        session.clear()
        return jsonify({"ok": True})

    @app.get("/api/session")
    def check_session():
        return jsonify({"ok": True, "authenticated": bool(session.get("auth"))})

    @app.get("/api/state")
    @require_auth
    def state():
        base = _base_url()
        return jsonify({
            "ok": True,
            "version": _load_version(),
            "now": time.time(),
            "run_state": runtime.read_run_state(),
            "result": runtime.result_info(),
            "resources": sampler.snapshot(),
            "runtime": manager.snapshot(),
            "links": {
                "base": base,
                "m3u": base + "/m3u",
                "txt": base + "/txt",
                "epg": base + "/epg/epg.gz",
                "content": base + "/content",
                "log": base + "/log/result",
            },
        })

    @app.get("/api/config")
    @require_auth
    def get_config():
        schema = config_meta.load_schema()
        schema["ok"] = True
        schema["template_path"] = os.path.relpath(config_meta.template_target(), config_meta.APP_ROOT)
        return jsonify(schema)

    @app.post("/api/config")
    @require_auth
    def save_config():
        payload = request.get_json(silent=True) or {}
        values = payload.get("values") or {}
        ok, message = config_meta.write_user_config(values)
        if not ok:
            return jsonify({"ok": False, "error": message}), 400
        events = manager.restart_app(trigger_update=True, restart_service=True)
        return jsonify({"ok": True, "message": "配置已保存并应用，已触发一次更新", "events": events})

    @app.post("/api/config/reset")
    @require_auth
    def reset_config():
        ok, message = config_meta.reset_user_config()
        if not ok:
            return jsonify({"ok": False, "error": message}), 400
        events = manager.restart_app(trigger_update=True, restart_service=True)
        return jsonify({"ok": True, "message": "已恢复默认配置并重启", "events": events})

    @app.get("/api/files")
    @require_auth
    def list_files():
        return jsonify({"ok": True, "files": files_store.file_meta()})

    @app.get("/api/file")
    @require_auth
    def read_file():
        name = request.args.get("name", "")
        try:
            content = files_store.read_file(name)
            path = os.path.relpath(files_store._path_for(name), config_meta.APP_ROOT)
        except KeyError:
            return jsonify({"ok": False, "error": "未知文件"}), 404
        return jsonify({"ok": True, "name": name, "content": content, "path": path})

    @app.post("/api/file")
    @require_auth
    def save_file():
        payload = request.get_json(silent=True) or {}
        name = payload.get("name", "")
        try:
            files_store.write_file(name, payload.get("content", ""))
        except KeyError:
            return jsonify({"ok": False, "error": "未知文件"}), 404
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        return jsonify({"ok": True, "message": "已保存，下次更新时生效（也可点「立即更新」）"})

    @app.post("/api/update")
    @require_auth
    def trigger_update():
        if runtime.is_update_running():
            return jsonify({"ok": False, "error": "正在更新中，请等当前任务结束"}), 409
        events = manager.restart_app(trigger_update=True, restart_service=True)
        return jsonify({"ok": True, "message": "已开始更新", "events": events})

    @app.post("/api/restart")
    @require_auth
    def restart_app():
        events = manager.restart_app(trigger_update=True, restart_service=True)
        return jsonify({"ok": True, "message": "服务已重启", "events": events})

    @app.get("/api/logs")
    @require_auth
    def logs():
        name = request.args.get("name", "log")
        try:
            lines = max(20, min(int(request.args.get("lines", "200")), 1000))
        except ValueError:
            lines = 200
        try:
            data = runtime.tail_log(name, lines)
        except KeyError:
            return jsonify({"ok": False, "error": "未知日志"}), 404
        data["ok"] = True
        return jsonify(data)

    @app.post("/api/password")
    @require_auth
    def change_password():
        payload = request.get_json(silent=True) or {}
        ok, message = auth.change_password(payload.get("old", ""), payload.get("new", ""))
        if not ok:
            return jsonify({"ok": False, "error": message}), 400
        return jsonify({"ok": True, "message": "密码已修改"})

    ysp.register(app, require_auth)
    return app
