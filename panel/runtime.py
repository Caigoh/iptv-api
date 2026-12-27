"""运行状态采集：cgroup 资源、run_state、结果摘要、日志、结果快照（减少重启后空窗）。"""
import json
import os
import shutil
import threading
import time

from panel import config_meta

OUTPUT_DIR = os.path.join(config_meta.APP_ROOT, "output")
LOG_DIR = os.path.join(OUTPUT_DIR, "log")
RUN_STATE_FILE = os.path.join(OUTPUT_DIR, "data", "run_state.json")
SNAPSHOT_DIR = os.path.join(config_meta.CONFIG_DIR, ".snapshot")
SNAPSHOT_FILE = os.path.join(SNAPSHOT_DIR, "result.txt")
EPG_FILE = os.path.join(OUTPUT_DIR, "epg", "epg.gz")

LOG_FILES = {
    "log": "log.log",
    "result": "result.log",
    "speed": "speed_test.log",
    "statistic": "statistic.log",
    "unmatch": "unmatch.log",
}

STATUS_LABELS = {
    "running": "正在更新",
    "completed": "更新完成",
    "completed_empty": "更新完成（无结果）",
    "failed": "更新失败",
    "cancelled": "已取消",
    "never_run": "尚未运行",
}


def _read_text(path, limit_bytes=65536):
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        return data[:limit_bytes].decode("utf-8", errors="replace")
    except OSError:
        return ""


def _read_cgroup_cpu_usec():
    for path, is_v2 in (("/sys/fs/cgroup/cpu.stat", True),
                        ("/sys/fs/cgroup/cpuacct/cpuacct.usage", False)):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        if is_v2:
            for line in text.splitlines():
                if line.startswith("usage_usec "):
                    return int(line.split()[1])
        else:
            try:
                return int(text.strip()) // 1000
            except ValueError:
                pass
    return None


def _read_cgroup_mem():
    current = None
    limit = None
    for p in ("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory/memory.usage_in_bytes"):
        try:
            current = int(open(p, "r", encoding="utf-8").read().strip())
            break
        except (OSError, ValueError):
            continue
    for p in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            raw = open(p, "r", encoding="utf-8").read().strip()
            if raw and raw != "max":
                value = int(raw)
                if value < (1 << 60):
                    limit = value
            break
        except (OSError, ValueError):
            continue
    return current, limit


class StatsSampler(threading.Thread):
    """后台采样容器 CPU/内存，供面板 /api/state 直接读取。"""

    def __init__(self):
        super().__init__(name="stats-sampler", daemon=True)
        self.interval = 3.0
        self._lock = threading.Lock()
        self.data = {"cpu_percent": None, "mem_bytes": None, "mem_limit": None}

    def run(self):
        last_cpu = None
        last_time = None
        while True:
            cpu = _read_cgroup_cpu_usec()
            now = time.monotonic()
            if cpu is not None and last_cpu is not None and now > last_time:
                pct = (cpu - last_cpu) / 1_000_000.0 / (now - last_time) * 100.0
                pct = max(0.0, min(pct, 999.0))
                with self._lock:
                    self.data["cpu_percent"] = round(pct, 1)
            if cpu is not None:
                last_cpu, last_time = cpu, now
            mem, limit = _read_cgroup_mem()
            with self._lock:
                self.data["mem_bytes"] = mem
                self.data["mem_limit"] = limit
            time.sleep(self.interval)

    def snapshot(self):
        with self._lock:
            return dict(self.data)


def read_run_state():
    try:
        with open(RUN_STATE_FILE, "r", encoding="utf-8") as fh:
            state = json.load(fh)
        if not isinstance(state, dict):
            return {"status": "never_run"}
    except (OSError, ValueError):
        return {"status": "never_run"}
    status = state.get("status") or "never_run"
    state["label"] = STATUS_LABELS.get(status, status)
    state.setdefault("updated_at", None)
    return state


def is_update_running():
    return read_run_state().get("status") == "running"


def _summarize_result(path):
    info = {"path": os.path.relpath(path, config_meta.APP_ROOT), "exists": False}
    try:
        st = os.stat(path)
    except OSError:
        return info
    info.update({"exists": True, "size": st.st_size, "mtime": st.st_mtime})
    groups = channels = urls = 0
    update_line = ""
    first_lines = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for idx, line in enumerate(fh):
                stripped = line.strip()
                if idx < 3:
                    first_lines.append(stripped[:160])
                if "更新时间" in stripped and not update_line:
                    update_line = stripped[:120]
                if not stripped:
                    continue
                if stripped.endswith(",#genre#") or stripped.endswith(", #genre#"):
                    groups += 1
                elif stripped.startswith("#"):
                    continue
                elif stripped.startswith(("http://", "https://", "rtmp://", "rtsp://", "rtp://")):
                    urls += 1
                else:
                    channels += 1
    except OSError:
        pass
    info.update({
        "groups": groups, "channels": channels, "urls": urls,
        "update_line": update_line, "first_lines": first_lines,
    })
    return info


def result_info():
    return _summarize_result(config_meta.result_file_path())


def tail_log(name, lines=200):
    filename = LOG_FILES.get(name)
    if not filename:
        raise KeyError(name)
    path = os.path.join(LOG_DIR, filename)
    try:
        size = os.path.getsize(path)
        read_size = min(size, 256 * 1024)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - read_size))
            data = fh.read()
    except OSError:
        return {"name": name, "exists": False, "content": ""}
    text = data.decode("utf-8", errors="replace")
    tail = "\n".join(text.splitlines()[-lines:])
    if read_size < size:
        tail = "…（仅显示末尾内容）\n" + tail
    return {"name": name, "exists": True, "size": size, "content": tail}


def _snapshot_targets():
    """需要跨重启保留的结果文件：(源文件, 快照文件名)。"""
    result_txt = config_meta.result_file_path()
    result_m3u = os.path.splitext(result_txt)[0] + ".m3u"
    return [
        (result_txt, "result.txt"),
        (result_m3u, "result.m3u"),
        (EPG_FILE, "epg.gz"),
    ]


def snapshot_result(force=False):
    """把成功结果（仅当 txt 内容大于阈值）复制到 config/.snapshot，重启后立刻可播。"""
    try:
        if os.path.getsize(config_meta.result_file_path()) < 200:
            return False
    except OSError:
        return False
    os.makedirs(SNAPSHOT_DIR, exist_ok=True)
    changed = False
    for source, name in _snapshot_targets():
        target = os.path.join(SNAPSHOT_DIR, name)
        try:
            if not os.path.isfile(source) or os.path.getsize(source) == 0:
                continue
            if not force and os.path.exists(target):
                st_s, st_t = os.stat(source), os.stat(target)
                if st_t.st_mtime >= st_s.st_mtime and st_t.st_size == st_s.st_size:
                    continue
            tmp = target + ".tmp"
            shutil.copyfile(source, tmp)
            os.replace(tmp, target)
            changed = True
        except OSError:
            continue
    return changed


def restore_snapshot(force=False):
    """恢复快照。force=True 时即使目标存在（但为空/过小）也覆盖，用于更新失败回退。"""
    restored = False
    for source, name in _snapshot_targets():
        snap = os.path.join(SNAPSHOT_DIR, name)
        if not os.path.isfile(snap) or os.path.getsize(snap) == 0:
            continue
        if not force and os.path.exists(source):
            continue
        if force and os.path.exists(source):
            try:
                if os.path.getsize(source) == os.path.getsize(snap):
                    continue
            except OSError:
                pass
        try:
            os.makedirs(os.path.dirname(source), exist_ok=True)
            tmp = source + ".tmp"
            shutil.copyfile(snap, tmp)
            os.replace(tmp, source)
            restored = True
        except OSError:
            continue
    return restored


def snapshot_loop(status_getter, stop_event):
    """每 30 秒检查一次：更新成功后保存结果快照（源文件比快照新才写入）。"""
    last_status = None
    while not stop_event.wait(30):
        try:
            state = status_getter()
            status = state.get("status")
            if status == "completed" and (
                last_status != "completed" or force_snapshot_pending()
            ):
                snapshot_result()
            elif status in ("completed_empty", "failed", "cancelled") and last_status != status:
                # 更新失败/空结果时回退到上一次有效快照，保证电视端列表不中断
                restore_snapshot(force=True)
            last_status = status
        except Exception:  # noqa: BLE001
            pass


def force_snapshot_pending():
    # 首次运行没有 running 过渡时的兜底：只要结果文件比快照新/缺快照且成功状态就尝试复制
    try:
        source = config_meta.result_file_path()
        if not os.path.exists(source):
            return False
        for src, name in _snapshot_targets():
            snap = os.path.join(SNAPSHOT_DIR, name)
            if not os.path.exists(src):
                continue
            if not os.path.exists(snap) or os.path.getmtime(src) > os.path.getmtime(snap):
                return True
        return False
    except OSError:
        return False
