"""央视频网关（IPTV-API-CCTV）状态面板接口。

网关地址通过环境变量 YSP_BASE_URL 配置，默认 http://192.168.2.1:8768。
只读聚合网关 /health、/diag；支持按需检测单个频道首分片。
"""
import concurrent.futures
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from flask import jsonify, request

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_TIMEOUT = 4.0
_SLUG_RE = re.compile(r"^[a-z0-9]{2,32}$")
_CHANNEL_RE = re.compile(
    r"^([a-z0-9]+)\s+\((.+?)\)\s+模式=(.*?)\s+上次刷新=(.*?)\s+错误=(.*)$"
)


def _base_url():
    return (os.environ.get("YSP_BASE_URL") or "http://192.168.2.1:8768").strip().rstrip("/")


def _public_base():
    return (os.environ.get("YSP_PUBLIC_URL") or "http://192.168.2.1:8768").strip().rstrip("/")


def _fetch(url, timeout=_TIMEOUT, headers=None, limit=262144):
    """返回 (HTTP 状态码, bytes, 耗时毫秒, 错误说明)。"""
    started = time.perf_counter()
    req = urllib.request.Request(
        url, headers={"User-Agent": "IPTV-API-Panel/1.0", **(headers or {})}
    )
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            body = resp.read(limit)
            elapsed = (time.perf_counter() - started) * 1000
            return resp.status, body, elapsed, ""
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(4096)
        except Exception:  # noqa: BLE001
            body = b""
        elapsed = (time.perf_counter() - started) * 1000
        return exc.code, body, elapsed, f"HTTP {exc.code}"
    except Exception as exc:  # noqa: BLE001
        elapsed = (time.perf_counter() - started) * 1000
        return 0, b"", elapsed, f"{type(exc).__name__}: {exc}"


def _text(body):
    return body.decode("utf-8", errors="replace")


def _parse_diag(raw):
    summary = []
    channels = []
    events = []
    in_events = False
    for line in raw.splitlines():
        text = line.strip()
        if "最近运行事件" in text:
            in_events = True
            continue
        if in_events:
            clean = re.sub(r"^\[[^\]]+\]\s*", "", text)
            if clean and set(clean) - set("=- "):
                events.append(text)
            continue
        match = _CHANNEL_RE.match(text)
        if match:
            slug, name, mode, last_refresh, error = match.groups()
            if error in ("", "无"):
                status = "idle" if mode.strip().lower().startswith("idle") else "ok"
                error = ""
            else:
                status = "error"
            channels.append({
                "slug": slug,
                "name": name,
                "mode": mode,
                "last_refresh": last_refresh,
                "error": error,
                "status": status,
            })
        elif text.startswith(("单设备并发池状态:", "高码率设备状态", "分片内存缓存:")):
            summary.append(text)
    return {"summary": summary, "channels": channels, "events": events[:30]}


def _load_health(base):
    status, body, elapsed, error = _fetch(base + "/health")
    health = {}
    if status == 200:
        try:
            parsed = json.loads(_text(body))
            if isinstance(parsed, dict):
                health = parsed
            else:
                error = "健康接口返回格式异常"
        except ValueError:
            error = "健康接口返回的不是 JSON"
    elif not error:
        error = f"健康接口 HTTP {status}"
    return health, elapsed, error


def overview():
    base = _base_url()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        health_future = pool.submit(_load_health, base)
        diag_future = pool.submit(_fetch, base + "/diag", 5.0)
        health, health_ms, health_error = health_future.result()
        diag_status, diag_body, diag_ms, diag_error = diag_future.result()
    diag = _parse_diag(_text(diag_body)) if diag_status == 200 else {
        "summary": [], "channels": [], "events": []
    }
    reachable = bool(health.get("ok"))
    error = health_error or (diag_error if diag_status != 200 else "")
    if not reachable and not error:
        error = "央视频网关健康检查未通过"
    return {
        "ok": True,
        "base": base,
        "public_base": _public_base(),
        "reachable": reachable,
        "error": error,
        "updated_at": time.time(),
        "health": health,
        "health_ms": round(health_ms, 1),
        "diag_ms": round(diag_ms, 1),
        "diag": diag,
    }


def check_channel(slug):
    base = _base_url()
    playlist_url = f"{base}/{slug}.m3u8"
    p_status, p_body, p_ms, p_error = _fetch(playlist_url, timeout=8.0, limit=65536)
    playlist = _text(p_body)
    seg_url = ""
    if p_status == 200:
        for line in playlist.splitlines():
            text = line.strip()
            if text and not text.startswith("#"):
                seg_url = text if text.startswith("http") else urllib.parse.urljoin(playlist_url, text)
                break
    if not seg_url:
        return {
            "ok": False,
            "slug": slug,
            "playlist_status": p_status,
            "playlist_ms": round(p_ms, 1),
            "error": p_error or "播放列表里没有分片地址",
        }
    s_status, s_body, s_ms, s_error = _fetch(
        seg_url, timeout=10.0, headers={"Range": "bytes=0-131071"}, limit=131072
    )
    success = s_status in (200, 206) and len(s_body) > 0
    error = ""
    if not success:
        detail = _text(s_body)[:160].strip()
        error = detail or s_error or f"分片 HTTP {s_status}"
    return {
        "ok": success,
        "slug": slug,
        "playlist_status": p_status,
        "playlist_ms": round(p_ms, 1),
        "segment_status": s_status,
        "segment_ms": round(s_ms, 1),
        "segment_bytes": len(s_body),
        "error": error,
        "checked_at": time.time(),
    }


def register(app, require_auth):
    @app.get("/api/ysp/overview")
    @require_auth
    def ysp_overview():
        return jsonify(overview())

    @app.get("/api/ysp/diag")
    @require_auth
    def ysp_diag():
        base = _base_url()
        status, body, _elapsed, error = _fetch(base + "/diag", timeout=5.0)
        return jsonify({
            "ok": status == 200,
            "status": status,
            "content": _text(body) if status == 200 else "",
            "error": "" if status == 200 else (error or f"HTTP {status}"),
        })

    @app.get("/api/ysp/check")
    @require_auth
    def ysp_check():
        slug = (request.args.get("slug") or "").strip().lower()
        if not _SLUG_RE.match(slug):
            return jsonify({"ok": False, "error": "频道标识不合法"}), 400
        return jsonify(check_channel(slug))
