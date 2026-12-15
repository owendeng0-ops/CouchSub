"""CouchSub Live Runner.

Runs the LAN TV bridge on port 18765 and the local gta6Localization engine on 127.0.0.1:18766,
adding short-caption hold, TV display test trigger, 15s stream-audio loss warning, police
fast-scan subprocess compatibility, and rotating health diagnostics.
"""
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser

import bridge as b

PORT = 18766


def audio_notice(row, now, lost):
    if not lost:
        row.pop("lost_since", None)
        return ""
    start = row.setdefault("lost_since", now)
    if (now - start) % 60 < 7:
        return "无串流音频 · 请检查 PeaSyo / Remote Play 是否已连接"
    return ""


def ps5_status():
    """Inspect TCP connection state to a LAN PS5 Remote Play port (9295)."""
    target_ip = os.environ.get("COUCHSUB_PS5_IP", "").strip()
    try:
        lines = (
            subprocess.check_output(
                ["netstat.exe", "-ano", "-p", "tcp"],
                timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            .decode("ascii", "ignore")
            .splitlines()
        )
        states = []
        for line in lines:
            parts = line.split()
            if len(parts) < 5 or ":" not in parts[2]:
                continue
            host, port = parts[2].rsplit(":", 1)
            if port != "9295":
                continue
            if target_ip and host != target_ip:
                continue
            if not target_ip and not b.home(host):
                continue
            states.append(parts[3])
        return "ESTABLISHED" if "ESTABLISHED" in states else (states[0] if states else "absent")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


class TvFeed:
    def __init__(self):
        self.lock = threading.Lock()
        self.last = {}
        self.stats = {}
        self.last_write = 0.0
        self.last_caption = None
        self.until = 0.0
        self.file = Path(__file__).with_name("tv-status.json")

    def __call__(self):
        raw = b.get_local(PORT)
        state = b.project_state(raw)
        now = time.monotonic()
        peer = getattr(peer_info, "ip", "")
        with self.lock:
            if state["paused"] or state["audio_error"] or not raw.get("settings", {}).get("police_enabled", True):
                self.last_caption = None
            elif state["caption"]:
                self.last_caption = state["caption"]
                self.until = now + 1.3
            elif now < self.until:
                state["caption"] = self.last_caption

            if peer:
                if peer not in self.last or now - self.last[peer] > 8:
                    self.stats[peer] = dict(requests=0, captions=0, connected=time.strftime("%H:%M:%S"))
                    self.stats[peer]["welcome_end"] = now + 8
                self.last[peer] = now
                row = self.stats[peer]
                row["requests"] += 1
                row["last"] = time.strftime("%H:%M:%S")
                row["stage"] = state["resource_status"]["stage"]
                if state["caption"]:
                    row["captions"] += 1
                elif not state["paused"] and not state["audio_error"] and row["stage"] in ("ready", "loading"):
                    test = Path(__file__).with_name("check-tv.flag")
                    warning = audio_notice(row, now, raw.get("stream_audio_missing", False))
                    if test.exists() and 0 <= time.time() - test.stat().st_mtime < 12:
                        msg = "【显示测试】电视字幕通道正常"
                    elif warning:
                        msg = warning
                    elif now < row["welcome_end"]:
                        msg = "已连接  ·  " + ("四库就绪，等待警频" if row["stage"] == "ready" else "字幕库加载中")
                    else:
                        msg = ""
                    if msg:
                        state["caption"] = {
                            "channels": [dict(source_kind="police", speaker_role="test", translation=msg)]
                        }
                if now - self.last_write > 1:
                    self.last_write = now
                    try:
                        tmp = self.file.with_suffix(".tmp")
                        tmp.write_text(json.dumps(self.stats, ensure_ascii=False), encoding="utf8")
                        tmp.replace(self.file)
                    except OSError:
                        pass
        return state


peer_info = threading.local()
original_get = b.View.do_GET


def tracked_get(self):
    peer_info.ip = self.client_address[0]
    return original_get(self)


b.View.do_GET = tracked_get


def _pick_tv_peer(peers):
    tv_ip = os.environ.get("COUCHSUB_TV_IP", "").strip()
    if tv_ip and tv_ip in peers:
        return peers[tv_ip]
    candidates = [v for ip, v in peers.items() if ip != "127.0.0.1" and isinstance(v, dict)]
    if not candidates:
        return {}
    return max(candidates, key=lambda item: (item.get("requests", 0), item.get("last", "")))


def local_engine():
    game = b.find_resources()
    # The native police fast-scan DLL ships under GameSub/app, separate from the pinned source tree.
    os.environ["GAMESUB_GROUPED_COMPAT"] = "process"
    os.environ.update(GTA6_LOC_HOST="127.0.0.1", GTA6_LOC_PORT=str(PORT), GTA6_LOC_ACTIVE_PORT=str(PORT))
    sys.path[:0] = [str(b.PROJECT / "src"), str(b.PROJECT)]
    import gta6_loc.config as cfg

    cfg.GAMESUB_DIR = game
    import run

    run.ensure_resources_prepared()
    import uvicorn
    from fastapi import HTTPException
    from gta6_loc import server as srv

    devices = srv.list_audio_devices
    srv.list_audio_devices = lambda: [d for d in devices() if d.is_loopback]

    def selected():
        items = srv.list_audio_devices()
        return next((d.index for d in items if d.is_default), items[0].index if items else None)

    srv.get_default_device_index = selected
    capture = srv.runtime.start_capture

    def checked_capture(index):
        if index not in {d.index for d in srv.list_audio_devices()}:
            raise HTTPException(status_code=400, detail="Select a loopback output")
        return capture(index)

    srv.runtime.start_capture = checked_capture
    started = time.monotonic()

    def missing():
        return time.monotonic() - max(started, srv.runtime._last_pcm_ts or 0) > 15

    snapshot = srv.runtime.snapshot

    def current_state():
        return dict(snapshot(), stream_audio_missing=missing())

    srv.runtime.snapshot = current_state

    def health():
        log = logging.getLogger("stream-health")
        log.setLevel(logging.INFO)
        log.propagate = False
        log.addHandler(
            RotatingFileHandler(
                Path(__file__).with_name("stream-health.log"),
                maxBytes=1048576,
                backupCount=3,
                encoding="utf8",
                delay=True,
            )
        )
        previous = None
        last_log = last_net = 0.0
        net = "unknown"
        w = srv.runtime.worker
        path = Path(__file__).with_name("engine-status.json")
        while True:
            time.sleep(4)
            try:
                data = dict(
                    at=time.strftime("%H:%M:%S"),
                    ready=w.ready,
                    native=w.native_pcm,
                    credit_age=round(time.monotonic() - w.last_credit_ts, 2),
                    in_flight=w.in_flight_bytes,
                    epoch=w.epoch,
                    warnings=[str(a)[-240:] for a in list(w.stderr_tail)[-3:]],
                )
                now = time.monotonic()
                if now - last_net >= 12:
                    net = ps5_status()
                    last_net = now
                rt = srv.runtime
                data.update(
                    no_pcm=missing(),
                    pcm_age=round(now - rt._last_pcm_ts, 1) if rt._last_pcm_ts else None,
                    ps5_tcp=net,
                    paused=rt.paused,
                    stage=w.resource_status.get("stage"),
                    dropped=getattr(rt.capture, "dropped_blocks", 0),
                    audio_error=bool(rt.audio_error),
                    police_count=sum(x.get("kind") == "police" for x in list(rt.history)),
                )
                try:
                    tv = path.with_name("tv-status.json")
                    peers = json.loads(tv.read_text(encoding="utf8"))
                    tv_row = _pick_tv_peer(peers)
                    data["tv"] = tv_row.get("requests", 0)
                    data["tv_last"] = tv_row.get("last")
                    data["tv_captions"] = tv_row.get("captions", 0)
                except (OSError, ValueError):
                    pass
                key = tuple(
                    data.get(k) for k in ("no_pcm", "ps5_tcp", "paused", "stage", "audio_error", "police_count", "epoch")
                )
                if key != previous or now - last_log >= 30:
                    log.info(
                        json.dumps(dict(date=time.strftime("%Y-%m-%d"), **{k: v for k, v in data.items() if k != "warnings"}))
                    )
                    previous = key
                    last_log = now
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
                tmp.replace(path)
            except Exception:
                pass

    threading.Thread(target=health, daemon=True).start()
    uvicorn.run(srv.app, host="127.0.0.1", port=PORT, log_level="warning")


def ensure_runtime():
    b.find_resources()
    b.project_files()
    exe = b.PROJECT / ".venv" / "Scripts" / "python.exe"
    if not exe.is_file():
        uv = shutil.which("uv")
        if not uv:
            raise RuntimeError("首次运行需要安装 uv（winget install --id=astral-sh.uv -e）以同步依赖。")
        print("首次安装识别服务依赖可能需要几分钟，后续会使用本地缓存。", flush=True)
        subprocess.run([uv, "sync", "--python", "3.12", "--frozen", "--no-install-project"], cwd=b.PROJECT, check=True)
    return exe


def main():
    exe = ensure_runtime()
    ip = b.choose_ip()
    url = f"http://127.0.0.1:{PORT}/"
    try:
        if "resource_status" in b.get_local(PORT):
            print("实时服务已在运行。", url, flush=True)
            webbrowser.open(url)
            return
    except Exception:
        pass
    with socket.socket() as check:
        check.bind(("127.0.0.1", PORT))
    with b.serve(ip, TvFeed()):
        b.tips(ip)
        print("正在加载本地字幕库。电脑控制页", url, flush=True)
        child = subprocess.Popen(
            [str(exe), "-X", "utf8", "-u", str(Path(__file__).resolve()), "engine"],
            cwd=b.PROJECT,
        )
        try:
            opened = False
            while child.poll() is None:
                if not opened:
                    try:
                        state = b.get_local(PORT)
                    except Exception:
                        time.sleep(0.5)
                        continue
                    if "resource_status" in state:
                        print("回环设备", state.get("active_device_name"), flush=True)
                        opened = True
                        webbrowser.open(url)
                time.sleep(1)
            if child.returncode:
                raise SystemExit(child.returncode)
        finally:
            if child.poll() is None:
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.terminate()


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["engine"]:
            local_engine()
        else:
            main()
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print("启动失败，请确认测试服务已关闭、端口未被占用且路径可用。", e, flush=True)
        sys.exit(1)
