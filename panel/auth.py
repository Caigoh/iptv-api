"""面板登录认证：PBKDF2 密码哈希，认证文件保存在 config/.panel_auth.json。"""
import hashlib
import hmac
import json
import os
import secrets
import threading

from panel import config_meta

AUTH_FILE = os.path.join(config_meta.CONFIG_DIR, ".panel_auth.json")
_ITERATIONS = 180_000
_LOCK = threading.Lock()


def _hash(password, salt_hex):
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), _ITERATIONS
    )
    return digest.hex()


def _default_password():
    # 仓库不保存任何默认密码；未设置 PANEL_PASSWORD 时生成随机密码，避免弱口令。
    return os.environ.get("PANEL_PASSWORD", "").strip() or secrets.token_urlsafe(18)


def _load_or_create():
    if os.path.exists(AUTH_FILE):
        try:
            with open(AUTH_FILE, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if data.get("hash") and data.get("secret"):
                data.setdefault("salt", secrets.token_hex(16))
                return data
        except (OSError, ValueError):
            pass
    salt = secrets.token_hex(16)
    data = {
        "salt": salt,
        "hash": _hash(_default_password(), salt),
        "secret": secrets.token_hex(32),
    }
    _save(data)
    return data


def _save(data):
    os.makedirs(config_meta.CONFIG_DIR, exist_ok=True)
    tmp = AUTH_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(tmp, AUTH_FILE)
    try:
        os.chmod(AUTH_FILE, 0o600)
    except OSError:
        pass


def session_secret():
    with _LOCK:
        return _load_or_create()["secret"]


def verify(password):
    if not password:
        return False
    with _LOCK:
        data = _load_or_create()
        candidate = _hash(str(password), data["salt"])
        return hmac.compare_digest(candidate, data["hash"])


def change_password(old_password, new_password):
    new_password = str(new_password or "")
    if len(new_password) < 4:
        return False, "新密码至少 4 位"
    if len(new_password) > 64:
        return False, "新密码太长"
    with _LOCK:
        data = _load_or_create()
        if not hmac.compare_digest(_hash(str(old_password or ""), data["salt"]), data["hash"]):
            return False, "原密码不正确"
        salt = secrets.token_hex(16)
        data["salt"] = salt
        data["hash"] = _hash(new_password, salt)
        _save(data)
        return True, ""
