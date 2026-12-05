"""Windows desktop tools used by the phone-control agent."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import threading
import time

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    from PIL import Image, ImageGrab

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()

    user32 = ctypes.WinDLL("user32", use_last_error=True)

CREATE_NO_WINDOW = 0x08000000
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD = 1
MOUSEEVENTF_WHEEL = 0x0800

BLOCKERS = (
    (re.compile(r"format-volume", re.I), "已拒绝：不能格式化磁盘"),
    (re.compile(r"clear-disk", re.I), "已拒绝：不能清空磁盘"),
    (re.compile(r"\bformat\s+[a-zA-Z]:", re.I), "已拒绝：不能格式化磁盘"),
    (re.compile(r"\bdiskpart\b", re.I), "已拒绝：不能改分区"),
    (re.compile(r"invoke-expression|\biex\b", re.I), "已拒绝：不能执行动态拼出来的脚本"),
    (re.compile(r"remove-item[\s\S]{0,200}\\windows\b", re.I), "已拒绝：不能删除 Windows 目录"),
    (re.compile(r"\brd\s+/s\b[\s\S]{0,80}\\windows\b", re.I), "已拒绝：不能删除 Windows 目录"),
    (re.compile(r"view-source:|outerhtml|查看源代码|查看网页源代码", re.I), "已拒绝：不要查看网页源代码。用 inspect_ui 读可见名称；要更多结果就 scroll 后再读。"),
)


class CancelToken:
    def __init__(self):
        self.flag = False
        self.proc = None

    def cancel(self):
        self.flag = True
        proc = self.proc
        if proc is not None and proc.poll() is None:
            subprocess.call(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
            )

    def cancelled(self, should_cancel):
        if self.flag:
            return True
        if should_cancel and should_cancel():
            self.cancel()
            return True
        return False


CURRENT = {"cancel": None}


def cancel_current():
    token = CURRENT.get("cancel")
    if token is not None:
        token.cancel()


def dispatch(name, args, should_cancel=None):
    if not IS_WINDOWS:
        return {"text": "这个代理只能在 Windows 上运行。"}
    args = args or {}
    token = CancelToken()
    CURRENT["cancel"] = token
    try:
        if token.cancelled(should_cancel):
            return {"text": "已停止"}
        if name == "screenshot":
            return take_screenshot()
        if name == "inspect_ui":
            return inspect_ui(args.get("title"), args.get("query"), args.get("limit"))
        if name == "run_powershell":
            return run_powershell(str(args.get("script") or ""), args.get("timeout_sec"), token, should_cancel)
        if name == "click":
            return click(args.get("x"), args.get("y"), str(args.get("button") or "left"))
        if name == "type_text":
            return type_text(str(args.get("text") or ""))
        if name == "press_keys":
            return press_keys(args.get("keys") or [])
        if name == "scroll":
            return scroll(args.get("x"), args.get("y"), args.get("dy"))
        if name == "wait":
            return wait_seconds(args.get("seconds"), token, should_cancel)
        return {"text": f"没有这个工具：{name}"}
    except Exception as exc:
        return {"text": f"执行失败：{exc}"}
    finally:
        if CURRENT.get("cancel") is token:
            CURRENT["cancel"] = None


def _screen_metrics():
    return (
        user32.GetSystemMetrics(76),
        user32.GetSystemMetrics(77),
        user32.GetSystemMetrics(78),
        user32.GetSystemMetrics(79),
    )


def take_screenshot():
    ox, oy, sw, sh = _screen_metrics()
    try:
        img = ImageGrab.grab(all_screens=True)
    except TypeError:
        img = ImageGrab.grab()
    work = img.convert("RGB")
    max_edge = 1280
    if max(work.size) > max_edge:
        factor = max_edge / max(work.size)
        work = work.resize(
            (max(1, int(work.width * factor)), max(1, int(work.height * factor))),
            Image.Resampling.LANCZOS,
        )
    import io

    quality = 62
    data = b""
    while quality >= 40:
        buf = io.BytesIO()
        work.save(buf, format="JPEG", quality=quality)
        data = buf.getvalue()
        if len(data) <= 420_000:
            break
        quality -= 8
    text = (
        f"截图 {work.width}x{work.height}，屏幕 {sw}x{sh}，原点 ({ox},{oy})。"
        f"没有 center 时才换算：click_x={ox}+round(ix*{sw}/{work.width})，"
        f"click_y={oy}+round(iy*{sh}/{work.height})。"
    )
    return {"text": text, "image_b64": _b64(data)}


def _b64(data: bytes) -> str:
    import base64

    return base64.b64encode(data).decode("ascii")


_UIA_TYPE = {
    50000: "按钮",
    50001: "日历",
    50002: "复选框",
    50003: "组合框",
    50004: "编辑框",
    50005: "链接",
    50006: "图像",
    50007: "列表项",
    50008: "列表",
    50009: "菜单",
    50010: "菜单栏",
    50011: "菜单项",
    50012: "进度条",
    50013: "单选按钮",
    50014: "滚动条",
    50015: "滑块",
    50016: "微调框",
    50017: "状态栏",
    50018: "选项卡",
    50019: "选项卡项",
    50020: "文本",
    50021: "工具栏",
    50023: "树",
    50024: "树项",
    50025: "自定义",
    50026: "分组",
    50028: "数据网格",
    50029: "数据项",
    50030: "文档",
    50031: "拆分按钮",
    50032: "窗口",
    50033: "窗格",
    50034: "表头",
    50035: "表头项",
    50036: "表格",
    50037: "标题栏",
}

_UIA_ACTION = {
    50000: "可点击",
    50002: "可点击",
    50003: "可输入",
    50004: "可输入",
    50005: "可点击",
    50007: "可点击",
    50011: "可点击",
    50013: "可点击",
    50015: "可点击",
    50016: "可点击",
    50019: "可点击",
    50024: "可点击",
    50029: "可点击",
    50030: "可输入",
    50031: "可点击",
    50035: "可点击",
}

_UIA_SKIP_UNNAMED = {50014, 50022, 50025, 50026, 50027, 50033, 50038}


def _clean_label(text, limit=48):
    text = " ".join(str(text or "").replace("\u200b", "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


_UIA_KEEP = threading.local()
_BROWSER_EXES = {"msedge.exe", "chrome.exe", "msedgewebview2.exe"}


def _uia_session():
    import comtypes
    import comtypes.client

    comtypes.CoInitialize()
    cached = getattr(_UIA_KEEP, "session", None)
    if cached is not None:
        return cached
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as uia_types

    automation = comtypes.CoCreateInstance(
        uia_types.CUIAutomation._reg_clsid_,
        interface=uia_types.IUIAutomation,
        clsctx=comtypes.CLSCTX_INPROC_SERVER,
    )

    class FocusHandler(comtypes.COMObject):
        _com_interfaces_ = [uia_types.IUIAutomationFocusChangedEventHandler]

        def HandleFocusChangedEvent(self, sender):
            return 0

    handler = FocusHandler()
    try:
        automation.AddFocusChangedEventHandler(None, handler)
    except Exception:
        handler = None
    _UIA_KEEP.session = (automation, uia_types)
    _UIA_KEEP.handler = handler
    return _UIA_KEEP.session


def _process_name(pid):
    if not pid:
        return "未知软件"
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    )
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenProcess(0x1000, False, int(pid))
    if not handle:
        return f"pid {pid}"
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return f"pid {pid}"
        return os.path.basename(buf.value) or f"pid {pid}"
    finally:
        kernel32.CloseHandle(handle)


def _window_tag(item):
    software = item.get("process") or "未知软件"
    return f"{software} · 「{item.get('name') or '未命名窗口'}」"


def _describe_window(element):
    try:
        pid = int(element.CurrentProcessId)
    except Exception:
        pid = 0
    try:
        class_name = _clean_label(element.CurrentClassName, 40)
    except Exception:
        class_name = ""
    try:
        name = _clean_label(element.CurrentName, 60)
    except Exception:
        name = ""
    return {
        "name": name or class_name or "未命名窗口",
        "class": class_name,
        "pid": pid,
        "process": _process_name(pid),
        "element": element,
    }


def _uia_windows(automation, uia_types):
    root = automation.GetRootElement()
    found = root.FindAll(uia_types.TreeScope_Children, automation.CreateTrueCondition())
    rows = []
    for index in range(int(found.Length)):
        element = found.GetElement(index)
        try:
            control_type = int(element.CurrentControlType)
            name = _clean_label(element.CurrentName, 60)
        except Exception:
            continue
        if control_type == uia_types.UIA_WindowControlTypeId or name == "任务栏":
            rows.append(_describe_window(element))
    return rows


def _control_line(element, control_type, name, auto_id, enabled, rect, action=""):
    width = int(rect.right - rect.left)
    height = int(rect.bottom - rect.top)
    center_x = int(rect.left + width / 2)
    center_y = int(rect.top + height / 2)
    kind = _UIA_TYPE.get(control_type, f"类型{control_type}")
    label = name or auto_id or "未命名"
    if not action and enabled:
        action = _UIA_ACTION.get(control_type, "")
    flags = action or ("已禁用" if not enabled else "仅展示")
    ident = f" id={auto_id}" if auto_id and auto_id != name else ""
    line = f"{kind} {flags} 「{label}」 center=({center_x},{center_y}) {width}x{height}{ident}"
    return line, action, (center_x // 4, center_y // 4, control_type)


_INTERACTIVE_ROLES = {
    "button",
    "link",
    "textbox",
    "searchbox",
    "checkbox",
    "radio",
    "tab",
    "menuitem",
    "switch",
    "combobox",
    "option",
    "slider",
}


def _inside(outer, inner) -> bool:
    return (
        outer["left"] <= inner["cx"] <= outer["right"]
        and outer["top"] <= inner["cy"] <= outer["bottom"]
        and inner["area"] < outer["area"]
    )


def _page_clickables(automation, uia_types, document, query_q, limit_n):
    """Every activated control in a page, using only UIA role, action, and pattern."""
    try:
        found = document.FindAll(uia_types.TreeScope_Descendants, automation.CreateTrueCondition())
        bounds = document.CurrentBoundingRectangle
    except Exception:
        return [], set(), 0
    page_left = int(bounds.left) - 2
    page_top = int(bounds.top) - 2
    page_right = int(bounds.right) + 2
    page_bottom = int(bounds.bottom) + 2
    texts = []
    candidates = []
    hidden = 0
    total = int(found.Length)
    for index in range(min(total, 2500)):
        element = found.GetElement(index)
        try:
            control_type = int(element.CurrentControlType)
            name = _clean_label(element.CurrentName, 48)
            auto_id = _clean_label(element.CurrentAutomationId, 40)
            enabled = bool(element.CurrentIsEnabled)
            offscreen = bool(element.CurrentIsOffscreen)
            rect = element.CurrentBoundingRectangle
            role = _clean_label(element.GetCurrentPropertyValue(uia_types.UIA_AriaRolePropertyId), 24).casefold()
            action_name = _clean_label(
                element.GetCurrentPropertyValue(uia_types.UIA_LegacyIAccessibleDefaultActionPropertyId),
                16,
            )
            invoke = int(element.GetCurrentPropertyValue(uia_types.UIA_IsInvokePatternAvailablePropertyId) or 0)
        except Exception:
            continue
        width = int(rect.right - rect.left)
        height = int(rect.bottom - rect.top)
        if width < 8 or height < 8:
            continue
        if offscreen:
            if name:
                hidden += 1
            continue
        center_x = int(rect.left + width / 2)
        center_y = int(rect.top + height / 2)
        if not (page_left <= center_x <= page_right and page_top <= center_y <= page_bottom):
            continue
        if control_type == 50020 and name:
            texts.append({"cx": center_x, "cy": center_y, "name": name, "w": width, "h": height})
        interactive = (
            control_type in _UIA_ACTION
            or role in _INTERACTIVE_ROLES
            or bool(action_name)
            or bool(invoke)
        )
        if not interactive:
            continue
        area = width * height
        if area > 900_000:
            continue
        candidates.append(
            {
                "left": int(rect.left),
                "top": int(rect.top),
                "right": int(rect.right),
                "bottom": int(rect.bottom),
                "cx": center_x,
                "cy": center_y,
                "w": width,
                "h": height,
                "area": area,
                "name": name,
                "id": auto_id,
                "type": control_type,
                "role": role,
                "enabled": enabled,
                "action": action_name or ("可点击" if invoke or role in _INTERACTIVE_ROLES else ""),
            }
        )
    candidates.sort(key=lambda item: item["area"], reverse=True)
    kept = []
    for item in candidates:
        container = next(
            (
                earlier
                for earlier in kept
                if abs(earlier["cx"] - item["cx"]) < 10
                and abs(earlier["cy"] - item["cy"]) < 10
                or (_inside(earlier, item) and earlier["area"] <= item["area"] * 12)
            ),
            None,
        )
        if container is not None:
            if item["name"] and not container["name"]:
                container["name"] = item["name"]
            continue
        kept.append(item)
    for item in kept:
        if item["name"]:
            continue
        inner = [
            text["name"]
            for text in texts
            if item["left"] <= text["cx"] <= item["right"]
            and item["top"] <= text["cy"] <= item["bottom"]
            and text["w"] <= item["w"]
            and text["h"] <= item["h"]
        ]
        if inner:
            item["name"] = _clean_label(" ".join(inner[:3]), 48)
    kept.sort(key=lambda item: (item["cy"], item["cx"]))
    lines = []
    keys = set()
    matched = 0
    for item in kept:
        blob = f"{item['name']} {item['id']} {item['role']}".casefold()
        if query_q and query_q not in blob:
            continue
        matched += 1
        label = item["name"] or item["id"] or "未命名"
        kind = _UIA_TYPE.get(item["type"], item["role"] or "控件")
        flags = "已禁用" if not item["enabled"] else "可点击"
        if item["type"] in (50003, 50004, 50030) or item["role"] in {"textbox", "searchbox", "combobox"}:
            flags = "可输入" if item["enabled"] else "已禁用"
        ident = f" id={item['id']}" if item["id"] and item["id"] != item["name"] else ""
        line = (
            f"{kind} {flags} 「{label}」 center=({item['cx']},{item['cy']}) "
            f"{item['w']}x{item['h']}{ident}"
        )
        key = (item["cx"] // 4, item["cy"] // 4, item["type"])
        if key in keys:
            continue
        keys.add(key)
        if len(lines) >= limit_n:
            continue
        lines.append(line)
    if total > 2500:
        hidden += total - 2500
    return lines, keys, hidden, matched > len(lines)


def _browser_page(automation, uia_types, window, query_q, limit_n):
    """Read buttons and links inside an Edge or Chrome document."""
    doc_cond = automation.CreatePropertyCondition(
        uia_types.UIA_ControlTypePropertyId,
        uia_types.UIA_DocumentControlTypeId,
    )
    page_name = ""
    lines = []
    keys = set()
    hidden = 0
    page_cut = False
    for attempt in range(2):
        try:
            docs = window.FindAll(uia_types.TreeScope_Descendants, doc_cond)
        except Exception:
            docs = None
        if not docs or int(docs.Length) == 0:
            time.sleep(0.4)
            continue
        best = None
        best_area = -1
        fallback = None
        fallback_area = -1
        for index in range(int(docs.Length)):
            doc = docs.GetElement(index)
            try:
                rect = doc.CurrentBoundingRectangle
                area = max(0, int(rect.right - rect.left)) * max(0, int(rect.bottom - rect.top))
                offscreen = bool(doc.CurrentIsOffscreen)
            except Exception:
                continue
            if area > fallback_area:
                fallback = doc
                fallback_area = area
            if not offscreen and area > best_area:
                best = doc
                best_area = area
        target = best or fallback
        if target is None:
            time.sleep(0.4)
            continue
        try:
            page_name = _clean_label(target.CurrentName, 60)
            lines, keys, hidden, page_cut = _page_clickables(
                automation, uia_types, target, query_q, limit_n
            )
        except Exception:
            time.sleep(0.4)
            continue
        if lines or attempt == 1:
            break
        time.sleep(0.5)
    return page_name, lines, keys, hidden, page_cut


def _uia_action(element, control_type, uia_types):
    label = _UIA_ACTION.get(control_type, "")
    if label or control_type in (50014, 50022, 50038):
        return label
    try:
        available = element.GetCurrentPropertyValue(uia_types.UIA_IsInvokePatternAvailablePropertyId)
        if int(available or 0):
            return "可点击"
    except Exception:
        return ""
    return ""


def inspect_ui(title, query, limit):
    """Read the official UI Automation tree and return real screen coordinates."""
    try:
        automation, uia_types = _uia_session()
    except Exception as exc:
        return {"text": f"UI Automation 不可用：{exc}"}
    try:
        limit_n = int(limit or 60)
    except (TypeError, ValueError):
        limit_n = 60
    limit_n = max(10, min(150, limit_n))
    title_q = _clean_label(title, 80).casefold()
    query_q = _clean_label(query, 80).casefold()
    try:
        windows = _uia_windows(automation, uia_types)
    except Exception as exc:
        return {"text": f"读取窗口列表失败：{exc}"}
    if not windows:
        return {"text": "UI Automation 没有看到任何窗口。"}

    chosen = None
    if title_q:
        matches = [
            item
            for item in windows
            if title_q in item["name"].casefold() or title_q in item["class"].casefold()
        ]
        if not matches:
            names = "；".join(_window_tag(item) for item in windows[:12])
            return {"text": f"没有标题包含「{_clean_label(title, 80)}」的窗口。当前窗口：{names}"}
        chosen = matches[0]
        extra = matches[1:4]
    else:
        hwnd = user32.GetForegroundWindow()
        foreground_name = ""
        foreground = None
        try:
            foreground = automation.ElementFromHandle(hwnd)
            foreground_name = _clean_label(foreground.CurrentName, 60)
        except Exception:
            foreground = None
        for item in windows:
            if foreground_name and item["name"] == foreground_name:
                chosen = item
                break
        if chosen is None and foreground is not None:
            chosen = _describe_window(foreground)
        if chosen is None:
            chosen = windows[0]
        extra = []

    element = chosen["element"]
    software = chosen.get("process") or "未知软件"
    try:
        rect = element.CurrentBoundingRectangle
        bounds = f"范围 ({rect.left},{rect.top})-({rect.right},{rect.bottom})"
    except Exception:
        bounds = ""
    header = (
        f"软件：{software}\n"
        f"窗口：「{chosen['name']}」{bounds}\n"
        "center 可直接作为 click 的 x、y，且只属于这个窗口。"
    )
    elsewhere = [_window_tag(item) for item in windows if item.get("pid") != chosen.get("pid") or item.get("name") != chosen.get("name")]
    if elsewhere:
        header += "\n其他窗口：" + "；".join(elsewhere[:8])
    if title_q and extra:
        header += "\n同名窗口还有：" + "；".join(_window_tag(item) for item in extra)

    from collections import deque

    actions = []
    plain = []
    seen_keys = set()
    page_hidden = 0
    if software.casefold() in _BROWSER_EXES:
        page_name, page_lines, seen_keys, page_hidden, page_cut = _browser_page(
            automation, uia_types, element, query_q, limit_n
        )
        if page_lines:
            shown = page_name or "当前网页"
            header += f"\n网页：「{shown}」。下列为可点击或可输入的元素，含未命名。这些可见名称就是页面内容，用 center。不要查看源代码；要更多就 scroll 后再读。"
            actions.extend(page_lines)

    walker = automation.ControlViewWalker
    stack = deque([(element, 0)])
    seen = 0
    hidden = page_hidden
    truncated = page_cut if software.casefold() in _BROWSER_EXES else False
    deadline = time.time() + (1.5 if actions else 4)
    while stack and time.time() < deadline:
        node, depth = stack.popleft()
        seen += 1
        if seen > (200 if actions else 700):
            if not actions:
                truncated = True
            break
        try:
            control_type = int(node.CurrentControlType)
            name = _clean_label(node.CurrentName, 48)
            auto_id = _clean_label(node.CurrentAutomationId, 40)
            enabled = bool(node.CurrentIsEnabled)
            offscreen = bool(node.CurrentIsOffscreen)
            rect = node.CurrentBoundingRectangle
        except Exception:
            continue
        width = int(rect.right - rect.left)
        height = int(rect.bottom - rect.top)
        try:
            child = walker.GetFirstChildElement(node) if depth < 16 else None
        except Exception:
            child = None
        kids = []
        while child:
            kids.append(child)
            try:
                child = walker.GetNextSiblingElement(child)
            except Exception:
                break
        for kid in kids:
            stack.append((kid, depth + 1))
        if depth == 0 or offscreen or width < 2 or height < 2:
            if offscreen and depth > 0 and name:
                hidden += 1
            continue
        if control_type == 50022:
            continue
        blob = f"{name} {auto_id}".casefold()
        if query_q and query_q not in blob:
            continue
        action = _uia_action(node, control_type, uia_types) if enabled else ""
        if not name and not auto_id and (not action or control_type in _UIA_SKIP_UNNAMED):
            continue
        if action and len(actions) >= limit_n:
            truncated = True
            continue
        if not action and len(actions) + len(plain) >= limit_n:
            continue
        line, _action_label, key = _control_line(
            node, control_type, name, auto_id, enabled, rect, action
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)
        if action:
            actions.append(line)
        else:
            plain.append(line)

    lines = actions + plain
    lines = [f"[{index}] {line}" for index, line in enumerate(lines[:limit_n], start=1)]
    if not lines:
        if query_q:
            note = (
                f"没有名称包含「{_clean_label(query, 80)}」的可见控件。"
                "不要据此查看网页源代码。去掉 query 再 inspect_ui，或先 scroll 再读。"
                "query 只用屏幕上看得见的词。"
            )
        else:
            note = "这个窗口没有列出可见控件。自绘界面、游戏或画布请改用截图。不要改为查看网页源代码。"
        return {"text": header + "\n" + note}
    summary = f"列出 {len(lines)} 个可见控件，其中可点击或可输入 {len(actions)} 个。"
    if 0 < hidden <= 20:
        summary += f" 屏幕外还有 {hidden} 个，没有列出。"
    elif hidden:
        summary += " 屏幕外的控件已省略。"
    if truncated:
        summary += " 控件太多，已截断。可以传 query 按名称筛选，或传 title 指定窗口。"
    return {"text": header + "\n" + summary + "\n" + "\n".join(lines)}


def _blocked(script: str):
    for pattern, message in BLOCKERS:
        if pattern.search(script):
            return message
    return None


def _decode(raw: bytes) -> str:
    if not raw:
        return ""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gbk", errors="replace")


def _clip(text: str, limit: int = 8000) -> str:
    text = text.replace("\r\n", "\n").strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "\n…输出已截断"


def run_powershell(script: str, timeout_sec, token: CancelToken, should_cancel):
    script = script.strip()
    if not script:
        return {"text": "没有收到 PowerShell 脚本。"}
    if len(script) > 12000:
        return {"text": "脚本太长，请拆短。"}
    blocked = _blocked(script)
    if blocked:
        return {"text": blocked}
    try:
        timeout = int(timeout_sec or 25)
    except (TypeError, ValueError):
        timeout = 25
    timeout = max(1, min(60, timeout))
    wrapped = (
        "$ProgressPreference = 'SilentlyContinue'\n"
        "$ErrorActionPreference = 'Continue'\n"
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
        "$OutputEncoding = [System.Text.Encoding]::UTF8\n"
        + script
        + "\n"
    )
    fd, path = tempfile.mkstemp(suffix=".ps1")
    os.close(fd)
    try:
        with open(path, "w", encoding="utf-8-sig") as handle:
            handle.write(wrapped)
        proc = subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                path,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=os.path.expanduser("~"),
            creationflags=CREATE_NO_WINDOW,
        )
        token.proc = proc
        captured = {"out": b"", "err": b""}

        def _read(pipe, key):
            try:
                captured[key] = pipe.read()
            except Exception:
                captured[key] = b""

        readers = [
            threading.Thread(target=_read, args=(proc.stdout, "out"), daemon=True),
            threading.Thread(target=_read, args=(proc.stderr, "err"), daemon=True),
        ]
        for reader in readers:
            reader.start()
        deadline = time.time() + timeout
        while proc.poll() is None:
            if token.cancelled(should_cancel):
                return {"text": "已停止，PowerShell 已终止。"}
            if time.time() >= deadline:
                token.cancel()
                return {"text": f"超时（{timeout} 秒），PowerShell 已终止。"}
            time.sleep(0.3)
        proc.wait(timeout=5)
        for reader in readers:
            reader.join(timeout=2)
        text = _clip(_decode(captured["out"]))
        error = _clip(_decode(captured["err"]), 3000)
        parts = [f"退出码 {proc.returncode}"]
        parts.append(text or "（没有标准输出）")
        if error:
            parts.append("错误输出：\n" + error)
        return {"text": "\n".join(parts)}
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _as_int(value, label):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} 不是整数") from None


def click(x, y, button):
    x = _as_int(x, "x")
    y = _as_int(y, "y")
    ox, oy, sw, sh = _screen_metrics()
    if not (ox <= x < ox + sw and oy <= y < oy + sh):
        return {"text": f"坐标超出屏幕。有效范围 x=[{ox},{ox + sw}) y=[{oy},{oy + sh})，收到的是 ({x},{y})。"}
    if not user32.SetCursorPos(x, y):
        return {"text": "移动鼠标失败。"}
    time.sleep(0.05)
    button = button.lower()
    if button == "right":
        pairs = [(0x0008, 0x0010)]
    elif button in {"double", "double_left"}:
        pairs = [(0x0002, 0x0004), (0x0002, 0x0004)]
    else:
        pairs = [(0x0002, 0x0004)]
    for down, up in pairs:
        user32.mouse_event(down, 0, 0, 0, 0)
        user32.mouse_event(up, 0, 0, 0, 0)
        time.sleep(0.06)
    return {"text": f"已{button}点击 ({x},{y})。"}


def scroll(x, y, dy):
    x = _as_int(x, "x")
    y = _as_int(y, "y")
    notches = max(-8, min(8, _as_int(dy, "dy")))
    user32.SetCursorPos(x, y)
    user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, notches * 120, 0)
    return {"text": f"已在 ({x},{y}) 滚动 {notches} 格。"}


VK = {
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "meta": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
}


def _vk(name: str):
    key = str(name).strip().lower()
    if key in VK:
        return VK[key]
    if re.fullmatch(r"f([1-9]|1[0-2])", key):
        return 0x6F + int(key[1:])
    if len(key) == 1 and key.isalnum():
        return ord(key.upper())
    return None


def press_keys(keys):
    if isinstance(keys, str):
        keys = [part for part in re.split(r"[+\s]+", keys) if part]
    if not isinstance(keys, list) or not keys:
        return {"text": "没有要按的键。"}
    if len(keys) > 6:
        return {"text": "组合键太长。"}
    folded = [str(key).strip().lower() for key in keys]
    if folded in (["ctrl", "u"], ["control", "u"], ["ctrl", "shift", "u"], ["control", "shift", "u"]):
        return {"text": "已拒绝查看网页源代码。用 inspect_ui 读取可见名称；一次不够就 scroll 后再 inspect_ui，或点进条目再读。"}
    codes = []
    for key in keys:
        code = _vk(key)
        if code is None:
            return {"text": f"不认识的按键：{key}"}
        codes.append(code)
    for code in codes:
        user32.keybd_event(code, 0, 0, 0)
        time.sleep(0.02)
    for code in reversed(codes):
        user32.keybd_event(code, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)
    return {"text": "已按下 " + "+".join(str(k) for k in keys) + "。"}


if IS_WINDOWS:
    ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = (
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        )

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = (
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        )

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = (
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        )

    class INPUTUNION(ctypes.Union):
        _fields_ = (("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT))

    class INPUT(ctypes.Structure):
        _fields_ = (("type", wintypes.DWORD), ("union", INPUTUNION))

    user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    user32.SendInput.restype = wintypes.UINT


def type_text(text: str):
    if not text:
        return {"text": "没有要输入的文字。"}
    if len(text) > 2000:
        return {"text": "文字太长。请改用 PowerShell 写入文件或剪贴板。"}
    if ctypes.sizeof(INPUT) not in (28, 40):
        return {"text": "键盘输入结构异常，已取消输入。"}
    for char in text:
        if char == "\n":
            press_keys(["enter"])
            continue
        if char == "\t":
            press_keys(["tab"])
            continue
        inputs = (INPUT * 2)()
        inputs[0].type = INPUT_KEYBOARD
        inputs[0].union.ki.wScan = ord(char)
        inputs[0].union.ki.dwFlags = KEYEVENTF_UNICODE
        inputs[1].type = INPUT_KEYBOARD
        inputs[1].union.ki.wScan = ord(char)
        inputs[1].union.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP
        sent = user32.SendInput(2, ctypes.byref(inputs[0]), ctypes.sizeof(INPUT))
        if sent != 2:
            return {"text": f"输入中断，系统返回 {sent}。"}
        time.sleep(0.01)
    return {"text": f"已输入 {len(text)} 个字符。"}


def wait_seconds(seconds, token: CancelToken, should_cancel):
    try:
        delay = float(seconds or 1)
    except (TypeError, ValueError):
        delay = 1
    delay = max(0.2, min(5, delay))
    end = time.time() + delay
    while time.time() < end:
        if token.cancelled(should_cancel):
            return {"text": "已停止"}
        time.sleep(0.2)
    return {"text": f"已等待 {delay:.1f} 秒。"}


if __name__ == "__main__":
    result = dispatch("run_powershell", {"script": "Write-Output desktop-ok"})
    print(result["text"])
    blocked = dispatch("run_powershell", {"script": "Format-Volume -DriveLetter D"})
    print(blocked["text"])
    shot = dispatch("screenshot", {})
    print(shot["text"])
    print("jpeg_chars", len(shot.get("image_b64") or ""))
