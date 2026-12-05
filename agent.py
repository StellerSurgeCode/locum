"""Windows agent. It polls the hub and runs the returned desktop job."""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from getpass import getuser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_env(path: Path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env(ROOT / ".env")

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8787").rstrip("/")
TOKEN = os.environ.get("AGENT_TOKEN", "")
STOP = threading.Event()

if sys.platform != "win32":
    print("这个代理只能在要被控制的 Windows 电脑上运行。")
    sys.exit(1)
if not TOKEN:
    print("缺少 AGENT_TOKEN。")
    sys.exit(1)

import desktop


def http_json(method: str, url: str, payload=None, timeout=30):
    data = None
    headers = {"User-Agent": "PhoneControlAgent/1", "X-Agent-Token": TOKEN}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"HTTP {exc.code} {detail}") from exc


def heartbeat_loop():
    while not STOP.is_set():
        try:
            http_json(
                "POST",
                BASE + "/api/agent/heartbeat",
                {
                    "hostname": socket.gethostname(),
                    "user": getuser(),
                    "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                },
                timeout=10,
            )
        except Exception as exc:
            print("心跳失败：", exc, flush=True)
        STOP.wait(5)


def should_cancel(job_id: str):
    try:
        data = http_json("GET", BASE + "/api/agent/cancel?id=" + job_id, timeout=5)
        return bool(data.get("cancel"))
    except Exception:
        return False


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(f"正在连接 {BASE}", flush=True)
    print("保持这个窗口开着。关掉它，手机就控制不了这台电脑。", flush=True)
    threading.Thread(target=heartbeat_loop, daemon=True).start()
    query = (
        "?hostname="
        + urllib.parse.quote(socket.gethostname())
        + "&user="
        + urllib.parse.quote(getuser())
    )
    while not STOP.is_set():
        try:
            data = http_json("GET", BASE + "/api/agent/poll" + query, timeout=25)
            job = data.get("job")
            if not job:
                continue
            name = job.get("name")
            job_id = job.get("id")
            print(f"收到 {name} {job_id}", flush=True)
            try:
                payload = desktop.dispatch(
                    name,
                    job.get("arguments") or {},
                    should_cancel=lambda: should_cancel(job_id),
                )
                http_json(
                    "POST",
                    BASE + "/api/agent/result",
                    {"id": job_id, "ok": True, "payload": payload},
                    timeout=60,
                )
                print(f"完成 {name}", flush=True)
            except Exception as exc:
                http_json(
                    "POST",
                    BASE + "/api/agent/result",
                    {"id": job_id, "ok": False, "payload": {"text": str(exc)}},
                    timeout=30,
                )
                print(f"失败 {name}: {exc}", flush=True)
        except Exception as exc:
            print("连接中断，2 秒后重试：", exc, flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
