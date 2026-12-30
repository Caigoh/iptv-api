#!/usr/bin/env python3
"""构建镜像时应用本地定制补丁。

Modified for IPTV-API (GNU AGPL-3.0) on 2026-12-31.
补丁只做精确字符串替换，不改上游文件的其他内容，便于后续合并上游更新。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PATCH_FILE = os.path.join(HERE, "cron_patch.json")
APP_ROOT = os.environ.get("APP_WORKDIR", "/iptv-api")


def main():
    with open(PATCH_FILE, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    changes = data.get("files") or []
    for item in changes:
        rel = item["path"]
        old = item["old"]
        new = item["new"]
        target = os.path.join(APP_ROOT, rel)
        with open(target, "r", encoding="utf-8") as fh:
            text = fh.read()
        if new in text:
            print(f"already patched: {rel}")
            continue
        count = text.count(old)
        if count == 1:
            text = text.replace(old, new, 1)
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(text)
            print(f"patched: {rel}")
        else:
            print(f"patch anchor missing or ambiguous ({count} matches): {rel}", file=sys.stderr)
            return 1
    print(f"applied {len(changes)} patch operations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
