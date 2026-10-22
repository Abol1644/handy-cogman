"""App launcher menu, virtual index pointer, and system actions."""
from __future__ import annotations

import ctypes
import json
import math
import os
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np


# Windows process creation flags: run the child fully detached so it can never
# block (or hold) the camera / gesture / websocket loops.
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000

IS_WINDOWS = sys.platform == "win32"


def launch_detached_async(target: str, is_url: bool = False) -> bool:
    """Launch an app/URL on a background thread so the main loop never stalls."""
    if not target:
        return False

    def _worker() -> None:
        try:
            if is_url:
                os.startfile(target)
                return
            flags = 0
            if IS_WINDOWS:
                flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB
            subprocess.Popen(
                [target],
                shell=False,
                close_fds=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
            )
        except Exception:
            try:
                os.startfile(target)
            except Exception:
                pass

    threading.Thread(target=_worker, daemon=True, name="LauncherThread").start()
    return True


DEFAULT_APPS = [
    {"id": "calculator", "name": "Calculator", "type": "exe", "path": "calc.exe"},
    {"id": "notepad", "name": "Notepad", "type": "exe", "path": "notepad.exe"},
    {"id": "explorer", "name": "Explorer", "type": "exe", "path": "explorer.exe"},
    {"id": "terminal", "name": "Terminal", "type": "exe", "path": "wt.exe", "fallback": "cmd.exe"},
    {"id": "browser", "name": "Browser", "type": "url", "path": "https://google.com"},
    {"id": "close_menu", "name": "Close Menu", "type": "action", "action": "close_menu"},
]


def pinch_midpoint(landmarks_norm):
    """Midpoint between the Thumb Tip (4) and the Index Tip (8).

    The midpoint stays rock-steady while the user pinches, which makes it an
    ideal virtual-cursor anchor.
    """
    if not landmarks_norm or len(landmarks_norm) < 9:
        return None
    lm = landmarks_norm
    return ((lm[4][0] + lm[8][0]) * 0.5, (lm[4][1] + lm[8][1]) * 0.5)


def pinch_ratio_from_pixels(landmarks_px):
    """Normalized pinch ratio: |thumb tip - index tip| / palm size.

    `palm size` is the wrist (0) -> middle MCP (9) distance, so the value is
    independent of how far the hand is from the camera.
    """
    if not landmarks_px or len(landmarks_px) < 10:
        return 1.0
    px = landmarks_px
    palm = math.hypot(px[9][0] - px[0][0], px[9][1] - px[0][1])
    dist = math.hypot(px[4][0] - px[8][0], px[4][1] - px[8][1])
    return dist / max(1.0, palm)


class PinchClickDetector:
    """Thumb-tip <-> index-tip pinch (touch) click detector with hysteresis.

    * `close_threshold` - pinch ratio below which the tips count as touching.
    * `open_threshold`  - pinch ratio above which the gesture re-arms, so a
                          held pinch never fires twice.
    """

    def __init__(self, close_threshold: float = 0.28, open_threshold: float = 0.40,
                 cooldown: float = 0.35) -> None:
        self.close_threshold = float(close_threshold)
        self.open_threshold = float(open_threshold)
        self.cooldown = float(cooldown)
        self.pressed = False
        self.last_click = 0.0

    def apply_calibration(self, profile: dict) -> None:
        """Adopt the user's calibrated pinch thresholds (v2.0)."""
        try:
            touch = float(profile.get("pinch_touch_ratio", self.close_threshold))
            release = float(profile.get("pinch_release_ratio", self.open_threshold))
        except Exception:
            return
        if 0.05 <= touch < 0.9:
            self.close_threshold = touch
        if self.close_threshold + 0.03 <= release <= 0.95:
            self.open_threshold = release

    @staticmethod
    def progress(pinch_ratio: float, close_threshold: float = 0.28,
                 open_ratio: float = 0.60) -> float:
        """0.0 when wide open -> 1.0 when the tips are touching."""
        span = max(1e-6, open_ratio - close_threshold)
        p = (open_ratio - float(pinch_ratio)) / span
        return max(0.0, min(1.0, p))

    def update(self, pinch_ratio: float, pointer_active: bool, now: float) -> Optional[str]:
        if not pointer_active:
            self.pressed = False
            return None
        if not self.pressed:
            # Rising edge: the tips just touched.
            if pinch_ratio < self.close_threshold:
                self.pressed = True
                if (now - self.last_click) >= self.cooldown:
                    self.last_click = now
                    return "click"
        else:
            # Must fully release before another click can fire.
            if pinch_ratio > self.open_threshold:
                self.pressed = False
        return None

    def reset(self) -> None:
        self.pressed = False


class IndexTapDetector:
    """Detects index-finger close->open tap within a time window."""

    def __init__(self, min_hold: float = 0.15, max_hold: float = 0.8, cooldown: float = 0.5) -> None:
        self.min_hold = float(min_hold)
        self.max_hold = float(max_hold)
        self.cooldown = float(cooldown)
        self.state = "up"  # up | down
        self.down_start: Optional[float] = None
        self.last_click: float = 0.0
        self.ratio_baseline: Optional[float] = None
        self.ratio_drop_threshold: float = 0.22

    def _reset(self) -> None:
        self.state = "up"
        self.down_start = None
        self.ratio_baseline = None

    def update(
        self,
        index_extended: bool,
        pointer_active: bool,
        now: float,
        index_ratio: Optional[float] = None,
        thumb_index_touch: bool = False,
    ) -> Optional[str]:
        if not pointer_active:
            self._reset()
            return None

        cooldown_ok = (now - self.last_click) >= self.cooldown

        # Thumb-side click: thumb tip touches index PIP/MCP.
        if thumb_index_touch and cooldown_ok:
            self.last_click = now
            self._reset()
            return "click"

        # Ratio-drop click: index extension ratio drops >= 22% while anchored.
        if index_ratio is not None:
            if index_extended:
                self.ratio_baseline = index_ratio
            elif self.ratio_baseline is not None and self.ratio_baseline > 1e-6:
                drop = (self.ratio_baseline - index_ratio) / self.ratio_baseline
                if drop >= self.ratio_drop_threshold and cooldown_ok:
                    self.last_click = now
                    self._reset()
                    return "click"

        # Fallback bend/unbend state machine.
        if index_extended:
            if self.state == "down" and self.down_start is not None:
                dt = now - self.down_start
                if self.min_hold <= dt <= self.max_hold and cooldown_ok:
                    self.last_click = now
                    self._reset()
                    return "click"
                self._reset()
        else:
            if self.state == "up":
                self.state = "down"
                self.down_start = now
            elif self.state == "down" and self.down_start is not None and (now - self.down_start) > self.max_hold:
                self._reset()
        return None


class SystemActions:
    def __init__(self, dry_run: bool = False) -> None:
        self.dry_run = bool(dry_run)
        self.shutdown_pending = False
        self.shutdown_deadline: Optional[float] = None
        self.cancelled = False

    def lock_workstation(self) -> bool:
        try:
            if sys.platform == "win32":
                ctypes.windll.user32.LockWorkStation()
            return True
        except Exception:
            return False

    def start_shutdown(self) -> None:
        self.shutdown_pending = True
        self.shutdown_deadline = time.time() + 5.0
        self.cancelled = False

    def cancel_shutdown(self) -> None:
        self.shutdown_pending = False
        self.shutdown_deadline = None
        self.cancelled = True

    def update(self, now: Optional[float] = None) -> Optional[str]:
        if now is None:
            now = time.time()
        if not self.shutdown_pending or self.shutdown_deadline is None:
            return None
        if now < self.shutdown_deadline:
            return None
        # Deadline reached.
        self.shutdown_pending = False
        self.shutdown_deadline = None
        if self.dry_run:
            return "shutdown_dry_run"
        try:
            subprocess.run(["shutdown", "/s", "/t", "5"], check=False)
            return "shutdown_started"
        except Exception:
            return "shutdown_failed"

    def shutdown_remaining(self, now: Optional[float] = None) -> Optional[float]:
        if not self.shutdown_pending or self.shutdown_deadline is None:
            return None
        if now is None:
            now = time.time()
        return max(0.0, self.shutdown_deadline - now)


class AppLauncher:
    def __init__(self, apps_path: str = "config/apps.json", dry_run_power: bool = False) -> None:
        self.apps_path = apps_path
        self.apps: List[Dict[str, Any]] = []
        self.menu_open = False
        self.system_actions = SystemActions(dry_run=dry_run_power)

        # Pointer state.
        self.cursor_x: float = 0.5
        self.cursor_y: float = 0.5
        self.cursor_sx: float = 0.5
        self.cursor_sy: float = 0.5
        self.pointer_active = False
        self.base_pointer = False
        self.index_extended = False
        self.margin = 0.12
        self.alpha = 0.30
        self.anchor_cursor: Optional[Tuple[float, float]] = None

        self.tap = IndexTapDetector()
        self.hovered_index: Optional[int] = None
        self.card_rects: List[Tuple[int, int, int, int, Dict[str, Any]]] = []
        self.click_flash_until: float = 0.0
        self.last_launch: float = 0.0

        self._ensure_apps_file()
        self.load_apps()

    # ------------------------------------------------------------------ #
    # Apps config
    # ------------------------------------------------------------------ #
    def _ensure_apps_file(self) -> None:
        os.makedirs(os.path.dirname(self.apps_path) or ".", exist_ok=True)
        if not os.path.exists(self.apps_path):
            with open(self.apps_path, "w", encoding="utf-8") as f:
                json.dump({"apps": DEFAULT_APPS}, f, indent=2)

    def load_apps(self) -> None:
        try:
            with open(self.apps_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.apps = list(data.get("apps", DEFAULT_APPS))
        except Exception:
            self.apps = list(DEFAULT_APPS)

    # ------------------------------------------------------------------ #
    # Menu control
    # ------------------------------------------------------------------ #
    def toggle_menu(self) -> None:
        self.menu_open = not self.menu_open
        if not self.menu_open:
            self.hovered_index = None
            self.card_rects = []

    def close_menu(self) -> None:
        self.menu_open = False
        self.hovered_index = None
        self.card_rects = []

    # ------------------------------------------------------------------ #
    # Pointer + tap update
    # ------------------------------------------------------------------ #
    def _normalize_cursor(self, nx: float, ny: float) -> Tuple[float, float]:
        m = self.margin
        x = (nx - m) / max(1e-6, 1.0 - 2 * m)
        y = (ny - m) / max(1e-6, 1.0 - 2 * m)
        x = max(0.0, min(1.0, x))
        y = max(0.0, min(1.0, y))
        return x, y

    def update_pointer(self, hand: Optional[Dict[str, Any]], frame_shape: Tuple[int, int, int], now: float) -> None:
        h, w = frame_shape[0], frame_shape[1]
        finger_states = (hand or {}).get("finger_states") or [False] * 5
        # base pointer: middle, ring, pinky closed (index can be up or down)
        middle_up = bool(finger_states[2]) if len(finger_states) > 2 else False
        ring_up = bool(finger_states[3]) if len(finger_states) > 3 else False
        pinky_up = bool(finger_states[4]) if len(finger_states) > 4 else False
        self.base_pointer = not (middle_up or ring_up or pinky_up)
        self.index_extended = bool(finger_states[1]) if len(finger_states) > 1 else False
        self.pointer_active = self.base_pointer and self.index_extended

        if hand is not None and self.base_pointer:
            # Use index PIP (landmark 6) for stable cursor.
            px = hand.get("landmarks_px") or []
            if len(px) > 6:
                ix, iy = px[6]
                nx, ny = ix / max(1.0, float(w)), iy / max(1.0, float(h))
                rx, ry = self._normalize_cursor(nx, ny)
                if self.pointer_active and self.anchor_cursor is None:
                    # Smooth cursor while finger is up.
                    self.cursor_sx = self.alpha * rx + (1 - self.alpha) * self.cursor_sx
                    self.cursor_sy = self.alpha * ry + (1 - self.alpha) * self.cursor_sy
                    self.cursor_x, self.cursor_y = self.cursor_sx, self.cursor_sy
            # anchor freeze when bent
            if not self.index_extended and self.anchor_cursor is None and self.base_pointer:
                self.anchor_cursor = (self.cursor_sx, self.cursor_sy)
            if self.index_extended:
                if self.anchor_cursor is not None:
                    self.cursor_sx, self.cursor_sy = self.anchor_cursor
                    self.cursor_x, self.cursor_y = self.cursor_sx, self.cursor_sy
                    self.anchor_cursor = None
        else:
            self.base_pointer = False
            self.pointer_active = False
            self.anchor_cursor = None

        # Update hover rects before tap so click targets current hover.
        self._compute_cards(frame_shape)

        # Tap detection.
        event = self.tap.update(self.index_extended, self.base_pointer, now)
        if event == "click":
            self._perform_click(now)

    def _perform_click(self, now: float) -> None:
        idx = self.hovered_index
        if idx is None or idx >= len(self.apps):
            return
        app = self.apps[idx]
        self.click_flash_until = now + 0.35
        self.launch_app(app)
        if app.get("type") == "action" and app.get("action") == "close_menu":
            self.close_menu()
        else:
            # Auto-close menu after launching an app.
            self.close_menu()

    def launch_app(self, app: Dict[str, Any]) -> None:
        """Launch an app without ever blocking the calling loop."""
        try:
            atype = app.get("type", "exe")
            if atype == "url":
                launch_detached_async(app.get("path", ""), is_url=True)
            elif atype == "action":
                if app.get("action") == "close_menu":
                    self.close_menu()
            else:
                path = app.get("path", "")
                if path == "wt.exe":
                    launch_detached_async("wt.exe")
                else:
                    launch_detached_async(path)
        except Exception:
            try:
                launch_detached_async(app.get("path", ""), is_url=True)
            except Exception:
                pass
        self.last_launch = time.time()

    # ------------------------------------------------------------------ #
    # Hover + drawing
    # ------------------------------------------------------------------ #
    def _compute_cards(self, frame_shape: Tuple[int, int, int]) -> None:
        h, w = frame_shape[0], frame_shape[1]
        n = len(self.apps)
        cols = 3 if n > 4 else 2
        rows = (n + cols - 1) // cols
        card_w, card_h = 170, 110
        gap_x, gap_y = 24, 24
        total_w = cols * card_w + (cols - 1) * gap_x
        total_h = rows * card_h + (rows - 1) * gap_y
        start_x = (w - total_w) // 2
        start_y = (h - total_h) // 2

        rects = []
        for i, app in enumerate(self.apps):
            r = i // cols
            c = i % cols
            x1 = start_x + c * (card_w + gap_x)
            y1 = start_y + r * (card_h + gap_y)
            x2 = x1 + card_w
            y2 = y1 + card_h
            rects.append((x1, y1, x2, y2, app))
        self.card_rects = rects

        # Hover detection.
        cx = int(self.cursor_x * w)
        cy = int(self.cursor_y * h)
        self.hovered_index = None
        for i, (x1, y1, x2, y2, app) in enumerate(self.card_rects):
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                self.hovered_index = i
                break

    def draw_menu(self, frame: np.ndarray, now: Optional[float] = None) -> np.ndarray:
        if now is None:
            now = time.time()
        if not self.menu_open:
            return frame
        out = frame.copy()
        h, w = out.shape[:2]
        self._compute_cards(out.shape)

        # Dim background.
        overlay = out.copy()
        cv2.rectangle(overlay, (0, 0), (w, h), (0, 0, 0), -1)
        out = cv2.addWeighted(overlay, 0.45, out, 0.55, 0)

        for i, (x1, y1, x2, y2, app) in enumerate(self.card_rects):
            hovered = i == self.hovered_index
            color = (60, 180, 255) if hovered else (90, 90, 90)
            thickness = 3 if hovered else 1
            cv2.rectangle(out, (x1, y1), (x2, y2), color, thickness)
            # Fill.
            fill = (40, 40, 40)
            cv2.rectangle(out, (x1 + 1, y1 + 1), (x2 - 1, y2 - 1), fill, -1)
            # Text.
            name = str(app.get("name", app.get("id", "")))
            cv2.putText(out, name, (x1 + 12, y1 + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 230), 2, cv2.LINE_AA)
            kind = str(app.get("type", "")).upper()
            cv2.putText(out, kind, (x1 + 12, y1 + 70), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (150, 150, 150), 1, cv2.LINE_AA)

        # Cursor.
        cx = int(self.cursor_x * w)
        cy = int(self.cursor_y * h)
        cv2.circle(out, (cx, cy), 10, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.circle(out, (cx, cy), 3, (0, 255, 255), -1, cv2.LINE_AA)

        # Click flash.
        if now < self.click_flash_until:
            cv2.putText(out, "CLICK!", (w // 2 - 60, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 0), 3, cv2.LINE_AA)

        # Title.
        cv2.putText(out, "APP LAUNCHER (Index Finger Pointer)", (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(out, "Bend & unbend index to click", (20, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 180, 180), 1, cv2.LINE_AA)

        return out
