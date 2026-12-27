"""面板可编辑的文本文件（订阅源、本地源、模板、EPG、白名单、黑名单）。"""
import os
import tempfile

from panel import config_meta

MAX_FILE_BYTES = 2 * 1024 * 1024

# name -> (相对 config 目录的文件名, 展示名, 说明)
FILE_DEFS = {
    "subscribe": ("subscribe.txt", "订阅源", "每行一个订阅地址，支持在行尾写 UA=\"xxx\"；项目本身不内置源。"),
    "template": (None, "频道模板", "决定结果里出现哪些频道和分组；一行一个频道名，分组用「分组名,#genre#」。"),
    "local": ("local.txt", "本地源", "每行一个「频道名,播放地址」，接口后加 $! 可加入白名单。"),
    "epg": ("epg.txt", "EPG 节目单", "每行一个 XMLTV/EPG 地址；open_epg=True 时生效。"),
    "whitelist": ("whitelist.txt", "白名单", "频道名,接口地址 的形式；[KEYWORDS] 段可按关键字放行。"),
    "blacklist": ("blacklist.txt", "黑名单", "每行一个关键字，命中该关键字的接口会被剔除。"),
}


def _path_for(name):
    if name == "template":
        return config_meta.template_target()
    if name not in FILE_DEFS:
        raise KeyError(name)
    return os.path.join(config_meta.CONFIG_DIR, FILE_DEFS[name][0])


def read_file(name):
    path = _path_for(name)
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except FileNotFoundError:
        return ""


def write_file(name, content):
    if not isinstance(content, str):
        raise ValueError("内容必须是文本")
    data = content.replace("\r\n", "\n").replace("\r", "\n")
    if len(data.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError("文件内容过大（超过 2MB）")
    path = _path_for(name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp",
                                    dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return path


def file_meta():
    items = []
    for name, (_, label, desc) in FILE_DEFS.items():
        items.append({
            "name": name,
            "label": label,
            "desc": desc,
            "path": os.path.relpath(_path_for(name), config_meta.APP_ROOT),
        })
    return items
