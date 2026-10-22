"""Spatial Window Manager (v2.0).

Win32 window enumeration + control used by the WINDOW mode (Alt+W) and by
the voice command fusion (snap left/right, maximize/minimize, focus).

All ctypes calls are wrapped so a missing window / focus-lock never crashes
the gesture loop.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time
from typing import Any, Dict, List, Optional

user32 = ctypes.windll.user32 if hasattr(ctypes, "windll") else None
kernel32 = ctypes.windll.kernel32 if hasattr(ctypes, "windll") else None
dwmapi = ctypes.windll.dwmapi if hasattr(ctypes, "windll") else None

# ctypes truncates 64-bit HWNDs to 32-bit ints by default - declare the
# real prototypes once so every handle stays intact.
if user32 is not None:
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.GetWindow.restype = ctypes.c_void_p
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.GetWindowThreadProcessId.restype = ctypes.c_ulong
    user32.SendInput.restype = ctypes.c_uint
if kernel32 is not None:
    kernel32.GetCurrentThreadId.restype = ctypes.c_ulong
    kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p
if user32 is not None:
    user32.CreateWindowExW.restype = ctypes.c_void_p
    user32.CreateWindowExW.argtypes = [
        ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ]
    user32.DestroyWindow.argtypes = [ctypes.c_void_p]
    user32.DestroyWindow.restype = ctypes.c_int
    user32.RegisterClassW.argtypes = [ctypes.c_void_p]
    user32.RegisterClassW.restype = ctypes.c_ushort
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.ShowWindow.restype = ctypes.c_int
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user32.IsWindowVisible.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user32.SetForegroundWindow.restype = ctypes.c_int
    user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
    user32.BringWindowToTop.restype = ctypes.c_int
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]

SW_RESTORE = 9
SW_MAXIMIZE = 3
SW_MINIMIZE = 6
SW_SHOW = 5

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000

DWMWA_CLOAKED = 14

GA_ROOT = 2
GA_ROOTOWNER = 3

# Our own overlay window class / title fragments we must never capture.
OVERLAY_TITLE_HINTS = ("gesture assistant", "handy cogman", "electron")
OVERLAY_CLASS_HINTS = ("chrome_widgetwin",)


def _is_cloaked(hwnd: int) -> bool:
    if dwmapi is None:
        return False
    try:
        val = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(val), ctypes.sizeof(val))
        return bool(val.value)
    except Exception:
        return False


def _is_tool_window(hwnd: int) -> bool:
    try:
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    except Exception:
        return False
    if ex & WS_EX_TOOLWINDOW:
        return True
    if ex & WS_EX_NOACTIVATE:
        return True
    # WS_EX_APPWINDOW forces a tool window to appear in Alt-Tab; honour it.
    if ex & WS_EX_APPWINDOW:
        return False
    return False


def _title(hwnd: int) -> str:
    try:
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        return buf.value or ""
    except Exception:
        return ""


def _class_name(hwnd: int) -> str:
    try:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        return (buf.value or "").lower()
    except Exception:
        return ""


def _is_overlay(hwnd: int, title: str, cls: str) -> bool:
    t = (title or "").lower()
    if any(h in t for h in OVERLAY_TITLE_HINTS):
        return True
    if any(h in cls for h in OVERLAY_CLASS_HINTS):
        # Heuristic: only treat Chrome widgets that match our title hints.
        return False
    return False


class WindowManager:
    """Enumerate + control top-level windows."""

    def __init__(self) -> None:
        self._windows: List[Dict[str, Any]] = []
        self._active: Optional[int] = None
        self._last_refresh = 0.0

    # ------------------------------------------------------------------ #
    # Enumeration
    # ------------------------------------------------------------------ #
    def refresh(self, force: bool = False) -> List[Dict[str, Any]]:
        if not force and (time.time() - self._last_refresh) < 0.5:
            return self._windows
        if user32 is None:
            self._windows = []
            return self._windows
        out: List[Dict[str, Any]] = []

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def _cb(hwnd, _lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                if _is_cloaked(hwnd):
                    return True
                if user32.GetWindow(hwnd, GA_ROOT) != hwnd and user32.GetWindow(hwnd, GA_ROOTOWNER) != hwnd:
                    # skip child/owned windows
                    pass
                # skip windows with no title
                title = _title(hwnd)
                if not title.strip():
                    return True
                if _is_tool_window(hwnd):
                    return True
                cls = _class_name(hwnd)
                if _is_overlay(hwnd, title, cls):
                    return True
                # skip our own process windows by class heuristic
                rect = wt.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                w = rect.right - rect.left
                h = rect.bottom - rect.top
                if w < 80 or h < 60:
                    return True
                out.append({
                    "hwnd": int(hwnd),
                    "title": title.strip(),
                    "class": cls,
                    "rect": [int(rect.left), int(rect.top), int(w), int(h)],
                    "minimized": bool(user32.IsIconic(hwnd)),
                })
            except Exception:
                pass
            return True

        try:
            user32.EnumWindows(_cb, 0)
        except Exception:
            pass
        self._windows = out
        self._last_refresh = time.time()
        self._active = self.active_hwnd()
        return self._windows

    def windows(self) -> List[Dict[str, Any]]:
        return self.refresh()

    def active_hwnd(self) -> Optional[int]:
        if user32 is None:
            return None
        try:
            return int(user32.GetForegroundWindow())
        except Exception:
            return None

    def active_title(self) -> str:
        h = self.active_hwnd()
        return _title(h) if h else ""

    # ------------------------------------------------------------------ #
    # Focus helpers
    # ------------------------------------------------------------------ #
    def _attach(self, hwnd: int) -> None:
        try:
            fg = user32.GetForegroundWindow()
            if not fg or fg == hwnd:
                return
            fg_tid = user32.GetWindowThreadProcessId(fg, None)
            cur_tid = kernel32.GetCurrentThreadId()
            if fg_tid and fg_tid != cur_tid:
                user32.AttachThreadInput(fg_tid, cur_tid, True)
        except Exception:
            pass

    def _detach(self) -> None:
        try:
            fg = user32.GetForegroundWindow()
            if fg:
                fg_tid = user32.GetWindowThreadProcessId(fg, None)
                cur_tid = kernel32.GetCurrentThreadId()
                if fg_tid and fg_tid != cur_tid:
                    user32.AttachThreadInput(fg_tid, cur_tid, False)
        except Exception:
            pass

    def focus_window(self, hwnd: int) -> bool:
        if user32 is None:
            return False
        try:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            self._attach(hwnd)
            # Alt key workaround so Windows focus lock doesn't block us.
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            self._detach()
            return True
        except Exception:
            self._detach()
            return False

    # ------------------------------------------------------------------ #
    # Snap / maximize / minimize
    #
    # Every operation accepts an explicit `hwnd` so a caller (or a test)
    # can target a specific window instead of whatever happens to be in the
    # foreground. `dry_run=True` returns the intended plan WITHOUT touching
    # any window - this is what the `--check` self-test uses so it can never
    # resize or move the user's own windows.
    # ------------------------------------------------------------------ #
    def _work_area(self):
        try:
            rc = wt.RECT()
            user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)  # SPI_GETWORKAREA
            return rc
        except Exception:
            return None

    def plan_snap(self, side: str, hwnd: Optional[int] = None) -> Dict[str, Any]:
        """Return the target rect for a snap without applying it."""
        rc = self._work_area()
        target = int(hwnd or 0)
        if rc is None:
            return {"op": "snap", "side": side, "hwnd": target, "rect": None}
        half_w = (rc.right - rc.left) // 2
        x = rc.left if side == "left" else rc.left + half_w
        return {
            "op": "snap",
            "side": side,
            "hwnd": target,
            "rect": [int(x), int(rc.top), int(half_w), int(rc.bottom - rc.top)],
        }

    def _snap(self, side: str, hwnd: Optional[int] = None,
              dry_run: bool = False) -> Dict[str, Any]:
        plan = self.plan_snap(side, hwnd)
        if dry_run:
            return {"ok": True, "dry_run": True, **plan}
        target = plan.get("hwnd") or self.active_hwnd()
        if not target or user32 is None:
            return {"ok": False, "error": "no target window", **plan}
        try:
            user32.ShowWindow(target, SW_RESTORE)
            rect = plan.get("rect")
            if rect is None:
                # Fallback: Win+Arrow via SendInput
                self._send_win_arrow(0x25 if side == "left" else 0x27)
                return {"ok": True, **plan}
            x, y, w, h = rect
            user32.SetWindowPos(target, 0, x, y, w, h, 0x0040)  # SWP_SHOWWINDOW
            return {"ok": True, **plan}
        except Exception as exc:
            return {"ok": False, "error": str(exc), **plan}

    def snap_left(self, hwnd: Optional[int] = None, dry_run: bool = False) -> Any:
        return self._snap("left", hwnd, dry_run)

    def snap_right(self, hwnd: Optional[int] = None, dry_run: bool = False) -> Any:
        return self._snap("right", hwnd, dry_run)

    def _send_win_arrow(self, vk: int) -> None:
        try:
            # Win down
            self._key(0x5B, False)
            self._key(vk, False)
            self._key(vk, True)
            self._key(0x5B, True)
        except Exception:
            pass

    def _key(self, vk: int, up: bool) -> None:
        flags = 0x0002 if up else 0
        inp = _INPUT()
        inp.type = 1
        inp.union.ki.wVk = vk
        inp.union.ki.dwFlags = flags
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))

    def maximize_window(self, hwnd: Optional[int] = None, dry_run: bool = False) -> Any:
        target = int(hwnd or 0) or self.active_hwnd()
        if dry_run:
            return {"ok": True, "dry_run": True, "op": "maximize", "hwnd": target}
        if not target or user32 is None:
            return {"ok": False, "error": "no target window"}
        try:
            user32.ShowWindow(target, SW_MAXIMIZE)
            return {"ok": True, "op": "maximize", "hwnd": target}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def minimize_window(self, hwnd: Optional[int] = None, dry_run: bool = False) -> Any:
        target = int(hwnd or 0) or self.active_hwnd()
        if dry_run:
            return {"ok": True, "dry_run": True, "op": "minimize", "hwnd": target}
        if not target or user32 is None:
            return {"ok": False, "error": "no target window"}
        try:
            user32.ShowWindow(target, SW_MINIMIZE)
            return {"ok": True, "op": "minimize", "hwnd": target}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def state(self) -> Dict[str, Any]:
        self.refresh(force=False)
        return {
            "windows": self._windows[:24],
            "active_hwnd": self._active,
            "active_title": self.active_title(),
        }


# Shared input struct (reused from action_engine style)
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


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]


# ---------------------------------------------------------------------- #
# Throwaway test window
# ---------------------------------------------------------------------- #
_WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_uint,
                              ctypes.c_ulong, ctypes.c_long)
_TEST_CLASS_NAME = "HandyCogmanTestWindow"
SW_SHOWNA = 8
WS_OVERLAPPEDWINDOW = 0x00CF0000


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", ctypes.c_uint),
        ("lpfnWndProc", _WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", ctypes.c_void_p),
        ("hIcon", ctypes.c_void_p),
        ("hCursor", ctypes.c_void_p),
        ("hbrBackground", ctypes.c_void_p),
        ("lpszMenuName", ctypes.c_wchar_p),
        ("lpszClassName", ctypes.c_wchar_p),
    ]


# Keep the class registration alive for the lifetime of the process.
_TEST_WNDCLASS: Optional[_WNDCLASSW] = None


def create_test_window(title: str = "HandyCogman Test Window", width: int = 320,
                       height: int = 120) -> int:
    """Create a small throwaway top-level window for safe testing.

    The window is shown with ``SW_SHOWNA`` (no activate), so it never steals
    the user's focus. Call :func:`destroy_test_window` when done.
    """
    global _TEST_WNDCLASS
    if user32 is None or kernel32 is None:
        return 0
    try:
        if _TEST_WNDCLASS is None:
            hinst = kernel32.GetModuleHandleW(None)
            cls = _WNDCLASSW()
            # DefWindowProcW is a plain ctypes _FuncPtr - it has to be cast
            # into the WNDPROC prototype or the assignment raises.
            cls.lpfnWndProc = ctypes.cast(user32.DefWindowProcW, _WNDPROC)
            cls.hInstance = hinst
            cls.lpszClassName = _TEST_CLASS_NAME
            atom = user32.RegisterClassW(ctypes.byref(cls))
            if not atom:
                return 0
            _TEST_WNDCLASS = cls
        hinst = kernel32.GetModuleHandleW(None)
        hwnd = user32.CreateWindowExW(
            0, _TEST_CLASS_NAME, title, WS_OVERLAPPEDWINDOW,
            40, 40, width, height, None, None, hinst, None)
        if not hwnd:
            return 0
        user32.ShowWindow(hwnd, SW_SHOWNA)
        return int(hwnd)
    except Exception as exc:  # noqa: BLE001
        print(f"[window] test window creation failed: {exc}")
        return 0


def destroy_test_window(hwnd: int) -> None:
    """Destroy a window created by :func:`create_test_window`."""
    if not hwnd or user32 is None:
        return
    try:
        user32.DestroyWindow(hwnd)
    except Exception:
        pass


__all__ = ["WindowManager", "create_test_window", "destroy_test_window"]
