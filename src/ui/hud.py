"""OpenCV HUD overlay for the Gesture Assistant."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

# Hand skeleton connections (MediaPipe).
CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]


class HUD:
    """Draws volume/brightness bars, FPS, and active gesture indicators."""

    def __init__(self) -> None:
        self._fps_smooth: Optional[float] = None

    def draw(
        self,
        frame: np.ndarray,
        fps: float,
        volume_state: Dict[str, Any],
        brightness_state: Dict[str, Any],
        hands: List[Dict],
        mode: str = "NORMAL",
        control_active: bool = False,
        auto_lock_remaining: Optional[float] = None,
        show_landmarks: bool = True,
    ) -> np.ndarray:
        if frame is None:
            return frame

        out = frame.copy()
        h, w = out.shape[:2]

        # FPS smoothing.
        if self._fps_smooth is None:
            self._fps_smooth = fps
        else:
            self._fps_smooth = 0.9 * self._fps_smooth + 0.1 * fps

        # Draw hand skeletons.
        if show_landmarks:
            for hand in hands or []:
                self._draw_hand(out, hand)

        # Volume bar (right side top).
        vol_val = volume_state.get("value")
        vol_active = bool(volume_state.get("active", False))
        vol_label = "VOLUME (Right Pinch)" + (" [LOCKED]" if not control_active else "")
        self._draw_bar(
            out,
            x=20,
            y=40,
            width=260,
            height=22,
            value=vol_val if vol_val is not None else 0,
            label=vol_label,
            color=(0, 200, 255) if control_active else (90, 90, 90),
            active=vol_active and control_active,
            locked=not control_active,
        )

        # Brightness bar.
        bri_val = brightness_state.get("value")
        bri_active = bool(brightness_state.get("active", False))
        bri_label = "BRIGHTNESS (Left Pinch)" + (" [LOCKED]" if not control_active else "")
        self._draw_bar(
            out,
            x=20,
            y=80,
            width=260,
            height=22,
            value=bri_val if bri_val is not None else 0,
            label=bri_label,
            color=(255, 200, 0) if control_active else (90, 90, 90),
            active=bri_active and control_active,
            locked=not control_active,
        )

        # Mode badge.
        if mode == "MENU":
            badge = "MODE: APP MENU"
            badge_color = (255, 200, 0)
        elif str(mode).startswith("SHUTTER"):
            badge = "MODE: SHUTTER RECORDER"
            badge_color = (0, 255, 255)
        elif control_active:
            badge = "MODE: VOLUME / BRIGHTNESS ACTIVE"
            badge_color = (0, 255, 120)
        else:
            badge = "MODE: STANDBY (Locked)"
            badge_color = (160, 160, 160)
        cv2.putText(out, badge, (w // 2 - 170, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, badge_color, 2, cv2.LINE_AA)
        if not control_active and mode == "NORMAL":
            cv2.putText(out, "Show Trigger Gesture or press [V] to unlock Vol/Bright", (w // 2 - 230, 55),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (150, 150, 150), 1, cv2.LINE_AA)
        if control_active and auto_lock_remaining is not None:
            # Auto-lock timer bar.
            bar_w = 180
            x0 = w // 2 - bar_w // 2
            y0 = 45
            frac = max(0.0, min(1.0, auto_lock_remaining / 5.0))
            cv2.rectangle(out, (x0, y0), (x0 + bar_w, y0 + 8), (50, 50, 50), -1)
            cv2.rectangle(out, (x0, y0), (x0 + int(bar_w * frac), y0 + 8), (0, 255, 120), -1)

        # FPS.
        cv2.putText(
            out,
            f"FPS: {self._fps_smooth:.1f}",
            (w - 150, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

        # Active indicators.
        indicator_y = 120
        if vol_active:
            cv2.putText(
                out,
                "VOL ACTIVE",
                (20, indicator_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 200, 255),
                2,
                cv2.LINE_AA,
            )
        if bri_active:
            cv2.putText(
                out,
                "BRI ACTIVE",
                (140, indicator_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 200, 0),
                2,
                cv2.LINE_AA,
            )

        # Handedness labels near wrists.
        for hand in hands or []:
            px = hand.get("landmarks_px") or []
            if not px:
                continue
            wx, wy = px[0]
            label = hand.get("handedness", "")
            cv2.putText(
                out,
                label,
                (wx + 8, wy - 8),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )

        # Help footer.
        cv2.putText(
            out,
            "q / ESC to quit",
            (20, h - 15),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (180, 180, 180),
            1,
            cv2.LINE_AA,
        )

        return out

    def _draw_bar(
        self,
        frame: np.ndarray,
        x: int,
        y: int,
        width: int,
        height: int,
        value: float,
        label: str,
        color: Tuple[int, int, int],
        active: bool,
        locked: bool = False,
    ) -> None:
        # Background.
        cv2.rectangle(frame, (x, y), (x + width, y + height), (40, 40, 40), -1)
        # Fill.
        v = max(0.0, min(100.0, float(value)))
        fill_w = int(width * (v / 100.0))
        if fill_w > 0:
            cv2.rectangle(frame, (x, y), (x + fill_w, y + height), color, -1)
        # Border.
        border_color = color if active else (120, 120, 120)
        cv2.rectangle(frame, (x, y), (x + width, y + height), border_color, 2)
        # Text.
        text = f"{label}: {v:5.1f}%"
        cv2.putText(
            frame,
            text,
            (x, y - 6),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (230, 230, 230),
            1,
            cv2.LINE_AA,
        )

    def draw_shutter_overlay(
        self,
        frame: np.ndarray,
        mode: str,
        selected_slot: Optional[str],
        countdown: Optional[float],
        flash_text: Optional[str],
    ) -> np.ndarray:
        out = frame.copy()
        h, w = out.shape[:2]
        # Dim.
        overlay = out.copy()
        cv2.rectangle(overlay, (0, 0), (w, h), (0, 0, 0), -1)
        out = cv2.addWeighted(overlay, 0.35, out, 0.65, 0)

        cv2.putText(out, "SHUTTER MODE", (20, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2, cv2.LINE_AA)

        if mode == "SHUTTER_SELECT":
            cv2.putText(out, "Press 1-4 to bind a slot, or 'c' to cancel", (20, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1, cv2.LINE_AA)
            slots = [
                ("1", "toggle_app_menu"),
                ("2", "system_shutdown"),
                ("3", "system_lock"),
                ("4", "toggle_mute"),
                ("5", "toggle_control_mode"),
            ]
            y = 110
            for key, action in slots:
                label = action
                cv2.putText(out, f"[{key}] {label}", (30, y), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (230, 230, 230), 2, cv2.LINE_AA)
                y += 40
        elif mode == "SHUTTER_COUNTDOWN":
            if countdown is not None:
                cv2.putText(out, f"Capturing '{selected_slot}' in {countdown:0.1f}s", (20, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 200, 255), 2, cv2.LINE_AA)
                cv2.putText(out, "Hold your pose steady", (20, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 180, 180), 1, cv2.LINE_AA)
        if flash_text:
            cv2.putText(out, flash_text, (w // 2 - 80, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 255, 0), 3, cv2.LINE_AA)
        return out

    def draw_shutdown_overlay(self, frame: np.ndarray, remaining: Optional[float]) -> np.ndarray:
        out = frame.copy()
        h, w = out.shape[:2]
        overlay = out.copy()
        cv2.rectangle(overlay, (0, 0), (w, h), (0, 0, 0), -1)
        out = cv2.addWeighted(overlay, 0.5, out, 0.5, 0)
        if remaining is None:
            return out
        cv2.putText(out, "SHUTTING DOWN", (w // 2 - 150, h // 2 - 20), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3, cv2.LINE_AA)
        cv2.putText(out, f"In {remaining:0.1f} seconds", (w // 2 - 120, h // 2 + 25), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(out, "ESC or repeat gesture to cancel", (w // 2 - 170, h // 2 + 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 180, 180), 1, cv2.LINE_AA)
        return out

    def _draw_hand(self, frame: np.ndarray, hand: Dict[str, Any]) -> None:
        px = hand.get("landmarks_px") or []
        if not px:
            return
        # Connections.
        for a, b in CONNECTIONS:
            if a < len(px) and b < len(px):
                cv2.line(frame, px[a], px[b], (80, 220, 120), 1, cv2.LINE_AA)
        # Points.
        for pt in px:
            cv2.circle(frame, pt, 3, (255, 255, 255), -1, cv2.LINE_AA)
        # Pinch line between thumb tip (4) and index tip (8).
        if len(px) > 8:
            cv2.line(frame, px[4], px[8], (0, 120, 255), 2, cv2.LINE_AA)
