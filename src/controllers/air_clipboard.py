"""Air Clipboard (v2.0).

Unicode-aware Windows clipboard read/write (CF_UNICODETEXT) plus a
deduplicated rolling history of the last 10 copied items, persisted to
``config/clipboard_history.json``.

Grab (Ctrl+C) and drop (Ctrl+V) are driven by a gesture state machine in
``main.py``; this module only owns the clipboard I/O and the ring.
"""
from __future__ import annotations

import ctypes
import json
import os
import time
import uuid
from typing import Any, Dict, List, Optional

user32 = ctypes.windll.user32 if hasattr(ctypes, "windll") else None
kernel32 = ctypes.windll.kernel32 if hasattr(ctypes, "windll") else None

# ctypes truncates 64-bit HANDLEs to 32-bit ints by default, which silently
# corrupts every clipboard pointer. Declare the real prototypes once.
if kernel32 is not None:
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_int
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p
if user32 is not None:
    user32.GetClipboardData.argtypes = [ctypes.c_uint]
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_int
    user32.CloseClipboard.restype = ctypes.c_int
    user32.EmptyClipboard.restype = ctypes.c_int

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
GMEM_DDESHARE = 0x2000


def _open_clipboard(retries: int = 6, delay: float = 0.012) -> bool:
    """Open the clipboard, retrying while another app holds the lock.

    Windows refuses `OpenClipboard` while another process owns the
    clipboard; a short retry loop keeps the grab/drop gesture reliable.
    """
    if user32 is None:
        return False
    for attempt in range(max(1, retries)):
        try:
            if user32.OpenClipboard(None):
                return True
        except Exception:
            pass
        if attempt + 1 < retries:
            time.sleep(delay)
    return False


def _read_clipboard_text() -> str:
    if user32 is None:
        return ""
    opened = False
    try:
        if not _open_clipboard():
            return ""
        opened = True
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            text = ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
        return text or ""
    except Exception:
        return ""
    finally:
        if opened:
            try:
                user32.CloseClipboard()
            except Exception:
                pass


def _write_clipboard_text(text: str) -> bool:
    if user32 is None:
        return False
    opened = False
    try:
        if not _open_clipboard():
            return False
        opened = True
        user32.EmptyClipboard()
        data = (text or "") + "\x00"
        size = len(data) * ctypes.sizeof(ctypes.c_wchar)
        hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_DDESHARE, size)
        if not hmem:
            return False
        ptr = kernel32.GlobalLock(hmem)
        if not ptr:
            kernel32.GlobalFree(hmem)
            return False
        try:
            ctypes.memmove(ptr, data, size)
        finally:
            kernel32.GlobalUnlock(hmem)
        user32.SetClipboardData(CF_UNICODETEXT, hmem)
        return True
    except Exception:
        return False
    finally:
        if opened:
            try:
                user32.CloseClipboard()
            except Exception:
                pass


def _send_ctrl_c() -> None:
    if user32 is None:
        return
    # Ctrl down, C down/up, Ctrl up
    for vk, up in ((0x11, False), (0x43, False), (0x43, True), (0x11, True)):
        _key(vk, up)


def _send_ctrl_v() -> None:
    if user32 is None:
        return
    for vk, up in ((0x11, False), (0x56, False), (0x56, True), (0x11, True)):
        _key(vk, up)


def _key(vk: int, up: bool) -> None:
    flags = 0x0002 if up else 0
    inp = _INPUT()
    inp.type = 1
    inp.union.ki.wVk = vk
    inp.union.ki.dwFlags = flags
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


class _INPUT(ctypes.Structure):
    pass


# fix forward reference: define the union/input classes now
class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_ulonglong)]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_ulonglong)]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_ulong), ("wParamL", ctypes.c_ushort), ("wParamH", ctypes.c_ushort)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


_INPUT._fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]


class AirClipboard:
    """Unicode clipboard I/O + 10-item rolling history."""

    MAX_ITEMS = 10

    def __init__(self, path: str = "config/clipboard_history.json") -> None:
        self.path = os.path.abspath(path)
        self.items: List[Dict[str, Any]] = []
        self.holding: bool = False
        self.last_grabbed: Optional[str] = None
        self.load()

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def load(self) -> None:
        self.items = []
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                raw = data.get("items", data if isinstance(data, list) else [])
                for it in raw:
                    if isinstance(it, dict) and "text" in it:
                        self.items.append(self._normalise(it))
        except Exception:
            self.items = []
        self.items = self.items[: self.MAX_ITEMS]

    def save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"items": self.items}, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _normalise(self, it: Dict[str, Any]) -> Dict[str, Any]:
        text = str(it.get("text", ""))
        return {
            "id": str(it.get("id") or uuid.uuid4().hex[:10]),
            "text": text,
            "preview": str(it.get("preview") or (text[:48] + ("…" if len(text) > 48 else ""))),
            "timestamp": float(it.get("timestamp") or time.time()),
        }

    # ------------------------------------------------------------------ #
    # I/O
    # ------------------------------------------------------------------ #
    def read_text(self) -> str:
        return _read_clipboard_text()

    def write_text(self, text: str) -> bool:
        return _write_clipboard_text(text)

    def _push(self, text: str) -> Dict[str, Any]:
        # Dedup: move an existing identical item to the front.
        for i, it in enumerate(self.items):
            if it.get("text") == text:
                self.items.pop(i)
                break
        item = self._normalise({"text": text, "timestamp": time.time()})
        self.items.insert(0, item)
        self.items = self.items[: self.MAX_ITEMS]
        self.save()
        return item

    # ------------------------------------------------------------------ #
    # Grab / drop state machine
    # ------------------------------------------------------------------ #
    def grab(self) -> Dict[str, Any]:
        _send_ctrl_c()
        time.sleep(0.06)
        text = self.read_text()
        self.holding = True
        self.last_grabbed = text
        item = self._push(text) if text else None
        return {
            "ok": True,
            "action": "grab",
            "holding": self.holding,
            "text": text,
            "preview": (item or {}).get("preview", text[:48]),
            "item": item,
        }

    def drop(self) -> Dict[str, Any]:
        if not self.holding:
            return {"ok": False, "action": "drop", "error": "nothing held"}
        _send_ctrl_v()
        self.holding = False
        return {"ok": True, "action": "drop", "holding": False}

    def paste_item(self, item_id: str) -> Dict[str, Any]:
        for it in self.items:
            if it.get("id") == item_id:
                self.write_text(it["text"])
                time.sleep(0.02)
                _send_ctrl_v()
                return {"ok": True, "action": "paste_item", "id": item_id}
        return {"ok": False, "action": "paste_item", "error": "unknown item"}

    def clear(self) -> None:
        self.items = []
        self.save()

    def state(self) -> Dict[str, Any]:
        return {
            "holding": self.holding,
            "last_grabbed": self.last_grabbed,
            "items": self.items,
        }


__all__ = ["AirClipboard"]
