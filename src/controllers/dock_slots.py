"""Dock slot configuration + launching (lightweight, no UI dependencies)."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from .app_launcher import launch_detached_async

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCK_SLOTS_PATH = os.path.join(ROOT, "config", "dock_slots.json")


def default_dock_slots() -> List[Dict[str, Any]]:
    """The 6 built-in dock slots.

    Slot 0: Telegram, Slot 1: AI (Gemini), Slots 2-4: custom `+` apps,
    Slot 5: Settings / Shutter Studio.
    """
    return [
        {"id": "telegram", "type": "telegram", "name": "Telegram", "path": None},
        {"id": "ai", "type": "url", "name": "Gemini", "path": "https://gemini.google.com"},
        {"id": None, "type": "app", "name": None, "path": None},
        {"id": None, "type": "app", "name": None, "path": None},
        {"id": None, "type": "app", "name": None, "path": None},
        {"id": "settings", "type": "settings", "name": "Settings", "path": None},
    ]


def load_dock_slots(path: Optional[str] = None) -> Optional[List[Dict[str, Any]]]:
    """Load the dock slot config. Returns None when missing/invalid."""
    path = path or DOCK_SLOTS_PATH
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and len(data) == 6:
                return data
    except Exception:
        pass
    return None


def save_dock_slots(slots: List[Dict[str, Any]], path: Optional[str] = None) -> None:
    path = path or DOCK_SLOTS_PATH
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(slots, f, indent=2)


def detect_telegram() -> Optional[str]:
    """Auto-detect a local Telegram Desktop install."""
    candidates = [
        os.path.expandvars(r"%APPDATA%\Telegram Desktop\Telegram.exe"),
        r"C:\Program Files\Telegram Desktop\Telegram.exe",
        r"C:\Program Files (x86)\Telegram Desktop\Telegram.exe",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def assign_dock_slot(slots: List[Dict[str, Any]], index: int, path: str,
                     icon: Optional[str] = None) -> List[Dict[str, Any]]:
    """Point a dock slot at an application and remember its icon."""
    if index < 0 or index >= len(slots):
        return slots
    slot = slots[index]
    slot["path"] = path
    slot["name"] = os.path.splitext(os.path.basename(path))[0]
    if icon:
        slot["iconDataUrl"] = icon
    if slot.get("type") in (None, "app"):
        slot["type"] = "app"
    return slots


def launch_dock_slot(slot: Dict[str, Any]) -> str:
    """Launch a dock slot without blocking. Returns the outcome."""
    stype = slot.get("type")
    path = slot.get("path")
    try:
        if stype == "telegram":
            if not path:
                path = detect_telegram()
            if path:
                launch_detached_async(path)
                return "launched"
            return "none"
        if stype == "url":
            launch_detached_async(path or "https://gemini.google.com", is_url=True)
            return "launched"
        if stype == "settings":
            return "settings"
        if path:
            launch_detached_async(path)
            return "launched"
    except Exception:
        pass
    return "none"
