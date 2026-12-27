"""配置元数据：从 config.ini 解析默认值/说明，并合并 user_config.ini 生成表单数据。"""
import os
import re

APP_ROOT = os.environ.get("APP_WORKDIR", "/iptv-api")
CONFIG_DIR = os.path.join(APP_ROOT, "config")
DEFAULT_INI = os.path.join(CONFIG_DIR, "config.ini")
USER_INI = os.path.join(CONFIG_DIR, "user_config.ini")

BOOLEAN_KEYS = {
    "ipv6_support", "open_auto_disable_source", "open_empty_category", "open_epg",
    "open_filter_ad", "open_filter_resolution", "open_filter_speed", "open_full_speed_test",
    "open_headers", "open_history", "open_local", "open_m3u_result", "open_request",
    "open_realtime_write", "open_rtmp", "open_service", "open_speed_test",
    "open_stream_screenshot", "open_subscribe", "open_subscribe_epg", "open_subscribe_logo",
    "open_supply", "open_unmatch_category", "open_update", "open_update_time",
    "open_url_info", "open_use_cache", "speed_test_filter_host", "update_startup",
}

ENUM_KEYS = {
    "speed_test_mode": ["quick", "full", "manual"],
    "performance_mode": ["auto", "powersave", "balance", "fast"],
    "update_mode": ["interval", "time"],
    "update_time_position": ["top", "bottom"],
    "language": ["zh_CN", "en"],
    "public_scheme": ["http", "https"],
    "logo_type": ["png", "jpg", "jpeg"],
    "rtmp_transcode_mode": ["copy", "auto"],
    "ipv_type": ["ipv4", "ipv6", "all"],
}

MULTI_KEYS = {
    "sort_by": ["speed", "delay", "resolution"],
    "ipv_type_prefer": ["ipv4", "ipv6", "auto"],
    "origin_type_prefer": ["local", "subscribe"],
}

INT_KEYS = {
    "output_urls_limit", "urls_limit", "speed_test_target", "quick_test_target",
    "speed_test_limit", "speed_test_timeout", "stream_screenshot_timeout",
    "stream_screenshot_width", "request_timeout", "rtmp_idle_timeout",
    "rtmp_max_streams", "local_num", "subscribe_num",
}

FLOAT_KEYS = {"min_speed", "update_interval"}

# 这些项由容器端口映射/内部逻辑决定，面板里不暴露，避免把服务改到不可访问的端口
HIDDEN_KEYS = {"app_port", "service_port", "nginx_http_port", "nginx_rtmp_port", "final_file"}

COMMON_KEYS = [
    "open_update", "speed_test_mode", "performance_mode", "output_urls_limit",
    "min_resolution", "min_speed", "sort_by", "ipv_type", "ipv_type_prefer",
    "location", "isp", "update_mode", "update_interval", "update_times",
    "open_epg", "open_update_time", "open_url_info", "open_rtmp", "open_supply",
    "open_stream_screenshot", "open_realtime_write", "update_startup",
]

NUMERIC_LABELS = {
    "output_urls_limit": "个", "min_speed": "MiB/s", "speed_test_timeout": "秒",
    "request_timeout": "秒", "update_interval": "小时",
}


def _parse_defaults():
    order, defaults, descs = [], {}, {}
    comments = []
    try:
        with open(DEFAULT_INI, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return order, defaults, descs
    for raw in lines:
        line = raw.strip()
        if not line:
            comments = []
            continue
        if line.startswith(";"):
            comments = []
            continue
        if line.startswith("#"):
            text = line.lstrip("#").strip()
            if text:
                comments.append(text)
            continue
        if line.startswith("["):
            comments = []
            continue
        if "=" not in line:
            continue
        key, value = [part.strip() for part in line.split("=", 1)]
        order.append(key)
        defaults[key] = value
        desc = " ".join(comments)
        desc_zh = desc.split(" | ")[0].strip()
        desc_zh = re.sub(r"\s+", " ", desc_zh)
        descs[key] = desc_zh
        comments = []
    return order, defaults, descs


def _kind_of(key):
    if key in BOOLEAN_KEYS:
        return "boolean", []
    if key in ENUM_KEYS:
        return "enum", list(ENUM_KEYS[key])
    if key in MULTI_KEYS:
        return "multi", list(MULTI_KEYS[key])
    if key in INT_KEYS:
        return "int", []
    if key in FLOAT_KEYS:
        return "float", []
    return "string", []


def read_user_overrides():
    """仅解析 [Settings] 中的 user_config.ini 覆盖项（不做完整校验）。"""
    overrides = {}
    try:
        with open(USER_INI, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return overrides
    in_settings = False
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("["):
            in_settings = line.strip("[]").strip().lower() == "settings"
            continue
        if in_settings and "=" in line:
            key, value = line.split("=", 1)
            overrides[key.strip()] = value.strip()
    return overrides


def load_schema():
    order, defaults, descs = _parse_defaults()
    overrides = read_user_overrides()
    items = []
    for key in order:
        if key in HIDDEN_KEYS:
            continue
        kind, choices = _kind_of(key)
        items.append({
            "key": key,
            "value": overrides.get(key, defaults.get(key, "")),
            "default": defaults.get(key, ""),
            "desc": descs.get(key, ""),
            "kind": kind,
            "choices": choices,
            "unit": NUMERIC_LABELS.get(key, ""),
            "common": key in COMMON_KEYS,
        })
    common_keys = [k for k in COMMON_KEYS if k in defaults and k not in HIDDEN_KEYS]
    return {"items": items, "common_keys": common_keys}


def _clean_value(value):
    return str(value).replace("\r", " ").replace("\n", " ").strip()


def validate_form_values(values):
    """服务端基础校验，返回 (cleaned_values, errors)。"""
    order, defaults, _ = _parse_defaults()
    errors = []
    cleaned = {}
    for key in order:
        if key in HIDDEN_KEYS or key not in values:
            continue
        value = _clean_value(values[key])
        kind, choices = _kind_of(key)
        if kind == "boolean":
            if value.lower() not in {"true", "false"}:
                errors.append(f"{key} 只能是 True 或 False")
                continue
            value = "True" if value.lower() == "true" else "False"
        elif kind == "enum":
            if value not in choices:
                errors.append(f"{key} 取值无效：{value}")
                continue
        elif kind == "multi":
            parts = [p.strip() for p in value.split(",") if p.strip()]
            invalid = [p for p in parts if p not in choices]
            if invalid or (not parts and key != "origin_type_prefer"):
                errors.append(f"{key} 取值无效：{value}")
                continue
            if len(parts) != len(set(parts)):
                errors.append(f"{key} 不能包含重复值")
                continue
            value = ",".join(parts)
        elif kind == "int":
            if not re.fullmatch(r"-?\d+", value):
                errors.append(f"{key} 应为整数")
                continue
        elif kind == "float":
            if value == "" and key == "update_interval":
                pass
            else:
                try:
                    float(value)
                except ValueError:
                    errors.append(f"{key} 应为数字")
                    continue
        cleaned[key] = value
    return cleaned, errors


def write_user_config(values):
    """写入 user_config.ini；写入后调用项目自身的配置校验，失败则回滚。"""
    order, defaults, _ = _parse_defaults()
    cleaned, errors = validate_form_values(values)
    if errors:
        return False, "；".join(errors)

    old_content = None
    if os.path.exists(USER_INI):
        try:
            with open(USER_INI, "r", encoding="utf-8") as fh:
                old_content = fh.read()
        except OSError:
            old_content = None

    lines = [
        "# 由 IPTV-API 面板生成（修改后保存会自动重启服务）",
        "[Settings]",
    ]
    for key in order:
        if key in HIDDEN_KEYS:
            continue
        value = cleaned.get(key, defaults.get(key, ""))
        lines.append(f"{key} = {value}")
    content = "\n".join(lines) + "\n"

    tmp_path = USER_INI + ".tmp"
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(content)
    os.replace(tmp_path, USER_INI)

    ok, message = validate_with_app()
    if not ok:
        if old_content is not None:
            with open(USER_INI, "w", encoding="utf-8") as fh:
                fh.write(old_content)
        else:
            try:
                os.unlink(USER_INI)
            except OSError:
                pass
        return False, message
    return True, ""


def validate_with_app():
    """在子进程中用项目自身的 ConfigManager 做完整校验。"""
    import subprocess
    import sys

    env = os.environ.copy()
    env["IPTV_API_SKIP_VERSION_CHECK"] = "1"
    try:
        proc = subprocess.run(
            [sys.executable, "-c", "from utils.config import config; print('CONFIG_OK')"],
            cwd=APP_ROOT, env=env, capture_output=True, text=True, timeout=30,
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"配置校验执行失败：{exc}"
    if proc.returncode == 0 and "CONFIG_OK" in proc.stdout:
        return True, ""
    detail = (proc.stderr or proc.stdout or "").strip().splitlines()
    return False, "配置未通过项目校验：" + (" ".join(detail[-4:])[:300] or "未知错误")


def reset_user_config():
    try:
        os.unlink(USER_INI)
    except OSError:
        pass
    return validate_with_app()


def merged_settings():
    """合并后的配置（默认 + 用户），用于面板展示读取状态。"""
    order, defaults, _ = _parse_defaults()
    merged = dict(defaults)
    merged.update(read_user_overrides())
    return merged


def resolved_path(path_value, default="output/result.txt"):
    value = (path_value or default).strip() or default
    if os.path.isabs(value):
        return value
    return os.path.normpath(os.path.join(APP_ROOT, value))


def template_target():
    """面板里模板编辑对应的文件：source_file，必须位于 config 目录内。"""
    settings = merged_settings()
    candidate = resolved_path(settings.get("source_file", "config/demo.txt"), "config/demo.txt")
    config_dir_real = os.path.realpath(CONFIG_DIR)
    if os.path.realpath(os.path.dirname(candidate)) != config_dir_real:
        candidate = os.path.join(CONFIG_DIR, "user_demo.txt")
    return candidate


def result_file_path():
    return resolved_path(merged_settings().get("final_file", "output/result.txt"))
