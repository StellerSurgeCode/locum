"""Stdio MCP server for Locum desktop tools.

WorkBuddy and Cursor start this on the Windows computer being controlled.
"""

from __future__ import annotations

import json
import sys

import desktop

TOOLS = [
    {
        "name": "inspect_ui",
        "description": "列出一个窗口的控件、类型和真实 center。点击前先调用。这些可见名称就是页面内容，不要查看网页源代码。query 只用屏幕上看得见的词。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "窗口标题的一部分。空则前台窗口"},
                "query": {"type": "string", "description": "按可见名称筛选"},
                "limit": {"type": "integer", "description": "10 到 150，默认 60"},
            },
        },
    },
    {
        "name": "screenshot",
        "description": "截取全屏，用于确认结果，或游戏、画布等列不出控件的界面。不要用它猜按钮坐标。",
        "inputSchema": {
            "type": "object",
            "properties": {"reason": {"type": "string"}},
        },
    },
    {
        "name": "click",
        "description": "按真实屏幕坐标点击。有 center 就直接用，不要换算。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "button": {"type": "string", "enum": ["left", "right", "double"]},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "type_text",
        "description": "向当前焦点输入文字，支持中文。输入前先点中输入框。",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "press_keys",
        "description": "按下组合键，如 [\"ctrl\",\"v\"]。不要用它打开网页源代码。",
        "inputSchema": {
            "type": "object",
            "properties": {"keys": {"type": "array", "items": {"type": "string"}}},
            "required": ["keys"],
        },
    },
    {
        "name": "scroll",
        "description": "滚动滚轮。dy 正数向上，负数向下。页面一次看不完就滚动后再 inspect_ui。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "dy": {"type": "integer"},
            },
            "required": ["x", "y", "dy"],
        },
    },
    {
        "name": "run_powershell",
        "description": "在当前用户会话执行 PowerShell。用于打开程序、读写文件、查询系统。不要用它下载或分析网页源代码。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string"},
                "timeout_sec": {"type": "integer"},
            },
            "required": ["script"],
        },
    },
    {
        "name": "wait",
        "description": "等待界面变化，最多 5 秒。",
        "inputSchema": {
            "type": "object",
            "properties": {"seconds": {"type": "number"}},
            "required": ["seconds"],
        },
    },
]


def send(message: dict):
    body = json.dumps(message, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii"))
    sys.stdout.buffer.write(body)
    sys.stdout.buffer.flush()


def read_message():
    line = sys.stdin.buffer.readline()
    if not line:
        return None
    if line.lstrip().startswith(b"{"):
        return json.loads(line.decode("utf-8"))
    headers = {}
    while line not in (b"\r\n", b"\n"):
        if b":" not in line:
            return None
        key, value = line.decode("ascii", "replace").split(":", 1)
        headers[key.strip().lower()] = value.strip()
        line = sys.stdin.buffer.readline()
        if not line:
            return None
    length = int(headers.get("content-length", "0"))
    if length <= 0:
        return None
    return json.loads(sys.stdin.buffer.read(length).decode("utf-8"))


def content_from(result: dict):
    blocks = [{"type": "text", "text": str(result.get("text") or "")}]
    image = result.get("image_b64")
    if image:
        blocks.append({"type": "image", "mimeType": "image/jpeg", "data": image})
    return blocks


def handle(message: dict):
    method = message.get("method")
    msg_id = message.get("id")
    if method == "notifications/initialized" or msg_id is None:
        return
    if method == "initialize":
        send(
            {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "locum", "version": "1.0.0"},
                },
            }
        )
        return
    if method == "tools/list":
        send({"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}})
        return
    if method == "tools/call":
        params = message.get("params") or {}
        result = desktop.dispatch(str(params.get("name") or ""), params.get("arguments") or {})
        send(
            {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": content_from(result), "isError": False},
            }
        )
        return
    if method == "ping":
        send({"jsonrpc": "2.0", "id": msg_id, "result": {}})
        return
    send(
        {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"未知方法：{method}"},
        }
    )


def main():
    while True:
        message = read_message()
        if message is None:
            return
        try:
            handle(message)
        except Exception as exc:
            if message.get("id") is not None:
                send(
                    {
                        "jsonrpc": "2.0",
                        "id": message.get("id"),
                        "error": {"code": -32000, "message": str(exc)},
                    }
                )


if __name__ == "__main__":
    main()
