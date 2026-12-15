"""CouchSub TV Bridge. A read-only private-LAN adapter for gta6Localization on Windows x64."""
from __future__ import annotations
import hashlib
import http.server
import ipaddress
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
import zipfile

BASE = Path(__file__).resolve().parent
COMMIT = "57641bf1678b1f4aa761f651a947b058a350aa32"
LOCK_BLOB = "8ae113bcecfd5e757a321a7f08a1fe36728f0086"
PROJECT = BASE / ("gta6Localization-" + COMMIT)
ARCHIVE = "https://github.com/hu19940121/gta6Localization/archive/" + COMMIT + ".zip"
PRIVATE = [ipaddress.ip_network(n) for n in ("192.168.0.0/16", "172.16.0.0/12", "10.0.0.0/8")]
DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def home(ip):
    try:
        return any(ipaddress.ip_address(ip) in n for n in PRIVATE)
    except ValueError:
        return False


def choose_ip():
    hosts = sorted({ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if home(ip)})
    for probe in ("10.255.255.255", "192.168.1.1"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((probe, 18765))  # routing lookup only, no packet sent
                guess = s.getsockname()[0]
                if home(guess):
                    hosts = [guess] + [a for a in hosts if a != guess]
                    break
        except OSError:
            pass
    if len(hosts) == 1:
        return hosts[0]
    print("电脑的局域网地址候选   " + "    ".join(hosts))
    ip = input("选择和电视同一网络的电脑 IPv4，按回车用首个地址 > ").strip()
    ip = ip or (hosts[0] if hosts else "")
    if not home(ip):
        raise ValueError("需要本机的家庭局域网 IPv4 地址。检查电脑网络。")
    return ip


def demo_state(t):
    return {
        "caption": {
            "channels": [
                {
                    "source_kind": "police",
                    "speaker_role": "test",
                    "translation": "连接测试   /   电脑时间  " + t + "   ·   模拟字幕",
                }
            ]
        }
    }


def project_state(raw):
    """Forward only active police radio text and generic errors. No audio, device names or history."""
    cap = raw.get("caption") or {}
    selected = []
    if (raw.get("settings") or {}).get("police_enabled", True):
        for x in (cap.get("channels") or [cap]):
            if (x.get("source_kind") or x.get("channel")) != "police":
                continue
            selected.append({k: str(x.get(k) or "")[:256] for k in ("speaker_role", "translation", "original")})
            selected[-1]["source_kind"] = "police"
            if len(selected) == 3:
                break
    return {
        "caption": {"channels": selected} if selected else None,
        "paused": bool(raw.get("paused")),
        "audio_error": "audio" if raw.get("audio_error") else "",
        "resource_status": {"stage": str((raw.get("resource_status") or {}).get("stage") or "")[:16]},
    }


PAGE = """<!doctype html><html lang="zh"><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1">
<title>CouchSub · 警频字幕</title><style>body{background:#07101a;color:#edf5ff;font:600 clamp(24px,4vw,56px)/1.6 sans-serif;white-space:pre-line;margin:8vh 6vw}small{font-size:18px;color:#7ae7d4}</style>
<small>PS5　/　警频字幕</small><main>连接中…</main>
<script>async function tick(){let el=document.querySelector("main");try{let r=await fetch('/api/state',{cache:'no-store'});if(!r.ok)throw Error();
let v=await r.json(), l=v.caption?v.caption.channels:[];
el.textContent=v.audio_error?"检查电脑音频":v.paused?"电脑端已暂停":v.resource_status&&v.resource_status.stage==="error"?"请检查字幕库":l.map(c=>c.translation||c.original).join("\\n")||"已连接，等待警用电台…";}
catch(e){el.textContent="请检查电脑端是否已经启动"}setTimeout(tick,350)}tick()</script></html>""".encode("utf-8")


def get_local(port):
    with DIRECT.open("http://127.0.0.1:%d/api/state" % port, timeout=1.2) as f:
        return json.load(f)


class View(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if not home(self.client_address[0]) and self.client_address[0] != "127.0.0.1":
            return self.send_error(403)
        if self.path == "/":
            ctype = "text/html"
            data = PAGE
        elif self.path == "/api/state":
            try:
                state = self.server.read_state()
            except Exception:
                return self.send_error(503)
            data = json.dumps(state, ensure_ascii=False).encode("utf-8")
            ctype = "application/json"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass
        if not self.server.seen:
            print("已收到设备请求    " + self.client_address[0], flush=True)
            self.server.seen = True


def serve(ip, read, port=18765):
    srv = http.server.ThreadingHTTPServer((ip, port), View)
    srv.read_state = read
    srv.seen = False
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def project_files():
    if not PROJECT.exists():
        pinned = BASE / (COMMIT + ".zip")
        with tempfile.TemporaryDirectory(dir=BASE) as temp:
            if not pinned.is_file():
                print("下载固定版本的开源识别服务。若网络失败，请见使用说明的离线放置方法。", flush=True)
                pinned = Path(temp) / "project.zip"
                with urllib.request.urlopen(ARCHIVE, timeout=60) as response, pinned.open("wb") as dst:
                    for chunk in iter(lambda: response.read(65536), b""):
                        if dst.tell() > 30_000_000:
                            raise ValueError("项目压缩包尺寸异常")
                        dst.write(chunk)
            with zipfile.ZipFile(pinned) as z:
                if sum(x.file_size for x in z.infolist()) > 60_000_000:
                    raise ValueError("项目体积异常")
                for x in z.infolist():
                    if not x.filename.startswith(PROJECT.name + "/") or ".." in x.filename.split("/") or "\\" in x.filename or ":" in x.filename:
                        raise ValueError("请使用指定提交的 GitHub 原版 ZIP")
                z.extractall(temp)
            source = Path(temp) / PROJECT.name
            validate(source)
            source.rename(PROJECT)
    validate(PROJECT)


def validate(folder):
    lock = (folder / "uv.lock").read_bytes()
    if hashlib.sha1(("blob %d\0" % len(lock)).encode() + lock).hexdigest() != LOCK_BLOB:
        raise ValueError("依赖清单与固定版本不符，请检查来源。")
    for k in ("run.py", "src/gta6_loc/server.py", "src/gta6_loc/worker.py", "src/gamesub/__main__.py"):
        if not (folder / k).is_file():
            raise ValueError("识别项目缺少 " + k)


def find_resources():
    f = BASE / "GameSub"
    saved = BASE / "resource-path.txt"
    if not f.is_dir() and saved.exists():
        f = Path(saved.read_text(encoding="utf-8").strip())
    if not f.is_dir() or not (f / "runtime" / "python.exe").is_file():
        raw = input("请将已准备好的 GameSub 文件夹拖到本窗口，按回车确认 > ").strip().strip('"')
        if not raw:
            raise ValueError("请先准备 GameSub，详见使用说明。")
        f = Path(raw).resolve()
        if (f / "GameSub").is_dir():
            f = f / "GameSub"
    if not (f / "runtime" / "python.exe").is_file() or not ((f / "resources.json").is_file() or (f / "prepare-needed.txt").is_file()):
        raise ValueError("此文件夹缺 GameSub 运行环境或字幕库。请用完整四库版且先让它展开数据。")
    saved.write_text(str(f), encoding="utf-8")
    return f


def engine(game):
    os.environ["GTA6_LOC_HOST"] = "127.0.0.1"
    os.environ["GTA6_LOC_PORT"] = "18766"
    # The upstream project imports the resource path from config during module initialization.
    sys.path[:0] = [str(PROJECT / "src"), str(PROJECT)]
    import gta6_loc.config as cfg

    cfg.GAMESUB_DIR = game
    import run

    run.ensure_resources_prepared()
    port = run.pick_available_port("127.0.0.1", 18766)
    os.environ["GTA6_LOC_ACTIVE_PORT"] = str(port)
    import uvicorn
    from gta6_loc import server as controller

    # Never fall back to microphone if Windows has no usable loopback.
    all_devices = controller.list_audio_devices

    def outputs():
        return [x for x in all_devices() if x.is_loopback]

    def selected():
        candidates = outputs()
        return next((d.index for d in candidates if d.is_default), candidates[0].index if candidates else None)

    controller.list_audio_devices = outputs
    controller.get_default_device_index = selected
    app = controller.app
    ip = choose_ip()

    def open_control():
        for _ in range(90):
            try:
                get_local(port)
            except Exception:
                time.sleep(1)
                continue
            webbrowser.open("http://127.0.0.1:%d/" % port)
            return

    with serve(ip, lambda: project_state(get_local(port))):
        tips(ip)
        print("电脑控制页    http://127.0.0.1:%d/   请确认音量条在跳动。" % port, flush=True)
        threading.Thread(target=open_control, daemon=True).start()
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def tips(ip):
    print("\n电视「警频字幕」里填写    " + ip + "\n选「显示实时字幕」，再切到 HDMI。")
    print("同一家庭网络也可用手机查看    http://%s:18765/" % ip)
    print("仅在可信家庭网络中运行。按 Ctrl+C 关闭服务。\n", flush=True)


def main(mode):
    if mode == "test":
        ip = choose_ip()
        with serve(ip, lambda: demo_state(time.strftime("%H:%M:%S"))):
            print("正在送出模拟字幕，不读取电脑音频。")
            tips(ip)
            while True:
                time.sleep(1)
    elif mode == "live":
        uv = shutil.which("uv")
        if not uv:
            raise RuntimeError("请安装 uv 后重开此窗口。")
        game = find_resources()
        project_files()
        print("首次安装依赖可能需要几分钟，后续会使用缓存。", flush=True)
        subprocess.run([uv, "sync", "--python", "3.12", "--frozen", "--no-install-project"], cwd=PROJECT, check=True)
        exe = PROJECT / ".venv" / "Scripts" / "python.exe"
        subprocess.run([str(exe), "-X", "utf8", str(Path(__file__).resolve()), "engine", str(game)], cwd=PROJECT, check=True)
    elif mode == "engine":
        engine(Path(sys.argv[2]))
    else:
        raise ValueError("请选择 test 或 live")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except KeyboardInterrupt:
        print("已停止")
    except Exception as e:
        print("\n未启动成功    " + str(e))
        if isinstance(e, OSError):
            print("检查端口是否被占用、家庭网络连接与文件路径。")
        raise SystemExit(1)
