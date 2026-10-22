"""Gesture recognition & state machine with smoothing and deadzones."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

# MediaPipe landmark indices.
THUMB_TIP = 4
INDEX_TIP = 8

# Finger-state indices: [thumb, index, middle, ring, pinky].
MIDDLE_IDX = 2
RING_IDX = 3
PINKY_IDX = 4


class GestureEngine:
    """Maps hand pinches to volume/brightness with EMA smoothing + deadzone."""

    def __init__(
        self,
        alpha: float = 0.35,
        deadzone: float = 2.0,
        pinch_min_ratio: float = 0.04,
        pinch_max_ratio: float = 0.30,
    ) -> None:
        self.alpha = float(alpha)
        self.deadzone = float(deadzone)
        self.pinch_min_ratio = float(pinch_min_ratio)
        self.pinch_max_ratio = float(pinch_max_ratio)

        # Smoothed values (None until first sample).
        self._vol_smooth: Optional[float] = None
        self._bri_smooth: Optional[float] = None
        self._vol_last_applied: Optional[float] = None
        self._bri_last_applied: Optional[float] = None

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def reset(self) -> None:
        self._vol_smooth = None
        self._bri_smooth = None
        self._vol_last_applied = None
        self._bri_last_applied = None

    def process(self, hands: List[Dict], frame_shape: Tuple[int, int, int]) -> Dict:
        """Process detected hands and return desired control updates.

        Returns:
            {
              'volume': {'active': bool, 'value': float|None, 'apply': bool},
              'brightness': {'active': bool, 'value': float|None, 'apply': bool},
            }
        """
        h, w = frame_shape[0], frame_shape[1]
        vol_active = False
        vol_value: Optional[float] = None
        vol_apply = False
        bri_active = False
        bri_value: Optional[float] = None
        bri_apply = False

        for hand in hands or []:
            handedness = hand.get("handedness", "Right")
            finger_states = hand.get("finger_states") or [False] * 5
            pinch_px = float(hand.get("pinch_distance_px", 0.0))

            # Active-state check: middle, ring and pinky must be folded/neutral.
            middle_up = bool(finger_states[MIDDLE_IDX]) if len(finger_states) > MIDDLE_IDX else False
            ring_up = bool(finger_states[RING_IDX]) if len(finger_states) > RING_IDX else False
            pinky_up = bool(finger_states[PINKY_IDX]) if len(finger_states) > PINKY_IDX else False
            active_pinch = not (middle_up or ring_up or pinky_up)

            if not active_pinch:
                continue

            ratio = pinch_px / max(1.0, float(w))
            raw = self._map_pinch(ratio)

            if handedness == "Right":
                vol_active = True
                self._vol_smooth = self._ema(self._vol_smooth, raw)
                vol_value = self._vol_smooth
                if self._vol_last_applied is None or abs(self._vol_smooth - self._vol_last_applied) >= self.deadzone:
                    vol_apply = True
                    self._vol_last_applied = self._vol_smooth
            else:  # Left (and any non-right treated as brightness)
                bri_active = True
                self._bri_smooth = self._ema(self._bri_smooth, raw)
                bri_value = self._bri_smooth
                if self._bri_last_applied is None or abs(self._bri_smooth - self._bri_last_applied) >= self.deadzone:
                    bri_apply = True
                    self._bri_last_applied = self._bri_smooth

        # If no active hand for a channel, keep state but mark inactive.
        if not vol_active:
            vol_value = self._vol_smooth
        if not bri_active:
            bri_value = self._bri_smooth

        return {
            "volume": {"active": vol_active, "value": vol_value, "apply": vol_apply},
            "brightness": {"active": bri_active, "value": bri_value, "apply": bri_apply},
        }

    # ------------------------------------------------------------------ #
    # Calibration (v2.0)
    # ------------------------------------------------------------------ #
    def apply_calibration(self, profile: dict) -> None:
        """Adopt the user's calibrated EMA alpha + pinch mapping range."""
        try:
            alpha = float(profile.get("ema_alpha", self.alpha))
        except Exception:
            alpha = self.alpha
        self.alpha = max(0.05, min(0.95, alpha))
        try:
            touch = float(profile.get("pinch_touch_ratio", 0.28))
        except Exception:
            touch = 0.28
        # The 0..100 mapping range scales with the user's pinch geometry.
        scale = max(0.5, min(2.0, touch / 0.28))
        self.pinch_min_ratio = 0.04 * scale
        self.pinch_max_ratio = 0.30 * scale

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _map_pinch(self, ratio: float) -> float:
        """Map pinch ratio to 0-100."""
        lo = self.pinch_min_ratio
        hi = self.pinch_max_ratio
        if hi <= lo:
            return 0.0
        t = (ratio - lo) / (hi - lo)
        t = max(0.0, min(1.0, t))
        return t * 100.0

    def _ema(self, prev: Optional[float], new: float) -> float:
        if prev is None:
            return float(new)
        return self.alpha * float(new) + (1.0 - self.alpha) * float(prev)
