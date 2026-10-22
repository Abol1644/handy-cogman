"""Voice intent → system action fusion.

Maps a parsed intent (from ``voice_commander.parse_intent``) onto the
backend's controllers. Lives in its own module so the mapping is testable
without spinning up the whole backend.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional


def fuse_intent(
    intent: Dict[str, Any],
    *,
    launch_app: Optional[Callable[[str], Any]] = None,
    clipboard_grab: Optional[Callable[[], Any]] = None,
    clipboard_drop: Optional[Callable[[], Any]] = None,
    window_manager: Any = None,
    audio_set_volume: Optional[Callable[[int], Any]] = None,
    bright_set: Optional[Callable[[int], Any]] = None,
    system_shutdown: Optional[Callable[[], Any]] = None,
    system_lock: Optional[Callable[[], Any]] = None,
    toggle_mute: Optional[Callable[[], Any]] = None,
) -> Dict[str, Any]:
    """Execute one parsed voice intent. Returns a result dict."""
    name = (intent or {}).get("intent")
    value = (intent or {}).get("value")
    if not name:
        return {"ok": False, "error": "no intent"}
    try:
        if name.startswith("launch_app:"):
            app = name.split(":", 1)[1]
            if launch_app is not None:
                launch_app(app)
            return {"ok": True, "action": "launch_app", "app": app}
        if name == "clipboard_grab":
            if clipboard_grab is not None:
                clipboard_grab()
            return {"ok": True, "action": "clipboard_grab"}
        if name == "clipboard_drop":
            if clipboard_drop is not None:
                clipboard_drop()
            return {"ok": True, "action": "clipboard_drop"}
        if name == "window_snap_left" and window_manager is not None:
            window_manager.snap_left()
            return {"ok": True, "action": "window_snap_left"}
        if name == "window_snap_right" and window_manager is not None:
            window_manager.snap_right()
            return {"ok": True, "action": "window_snap_right"}
        if name == "window_maximize" and window_manager is not None:
            window_manager.maximize_window()
            return {"ok": True, "action": "window_maximize"}
        if name == "window_minimize" and window_manager is not None:
            window_manager.minimize_window()
            return {"ok": True, "action": "window_minimize"}
        if name == "set_volume":
            level = max(0, min(100, int(value or 0)))
            if audio_set_volume is not None:
                audio_set_volume(level)
            return {"ok": True, "action": "set_volume", "level": level}
        if name == "set_brightness":
            level = max(0, min(100, int(value or 0)))
            if bright_set is not None:
                bright_set(level)
            return {"ok": True, "action": "set_brightness", "level": level}
        if name == "system_shutdown":
            if system_shutdown is not None:
                system_shutdown()
            return {"ok": True, "action": "system_shutdown"}
        if name == "system_lock":
            if system_lock is not None:
                system_lock()
            return {"ok": True, "action": "system_lock"}
        if name == "toggle_mute":
            if toggle_mute is not None:
                toggle_mute()
            return {"ok": True, "action": "toggle_mute"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
    return {"ok": False, "error": f"unknown intent {name}"}


__all__ = ["fuse_intent"]
