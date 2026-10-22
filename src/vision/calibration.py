"""Calibration Manager (v2.0).

Stores a personalised calibration profile in ``config/calibration.json`` and
adapts the pinch thresholds + cursor margins + EMA alpha used by the
HandTracker / GestureEngine / PinchClickDetector.

The wizard drives the measurements; this module only owns the math + persistence.
"""
from __future__ import annotations

import json
import math
import os
import time
from typing import Any, Dict, Optional

DEFAULT_PROFILE = {
    "palm_size_baseline": 0.18,
    "pinch_touch_ratio": 0.28,
    "pinch_release_ratio": 0.40,
    "active_margin_x": 0.12,
    "active_margin_y": 0.12,
    "ambient_brightness_mean": 128.0,
    "ema_alpha": 0.35,
    "calibrated_at": None,
}


class CalibrationManager:
    def __init__(self, path: str = "config/calibration.json") -> None:
        self.path = os.path.abspath(path)
        self.profile: Dict[str, Any] = dict(DEFAULT_PROFILE)
        self.step: int = 0          # 0 = not started, 1..4 = in progress
        self.total_steps: int = 4
        self.started_at: Optional[float] = None
        self._samples: Dict[str, list] = {
            "palm": [], "pinch_touch": [], "pinch_release": [],
            "reach_x": [], "reach_y": [], "brightness": [],
        }
        self.load()

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def load(self) -> None:
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for key in DEFAULT_PROFILE:
                        if key in data:
                            self.profile[key] = data[key]
        except Exception:
            self.profile = dict(DEFAULT_PROFILE)

    def save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            payload = dict(self.profile)
            payload["calibrated_at"] = time.time()
            self.profile["calibrated_at"] = payload["calibrated_at"]
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # Wizard state machine
    # ------------------------------------------------------------------ #
    def start(self) -> Dict[str, Any]:
        self.step = 1
        self.started_at = time.time()
        for k in self._samples:
            self._samples[k] = []
        return self.status()

    def cancel(self) -> Dict[str, Any]:
        self.step = 0
        self.started_at = None
        for k in self._samples:
            self._samples[k] = []
        return self.status()

    def feed(self, sample: Dict[str, Any]) -> Dict[str, Any]:
        """Ingest one live sample during a step. Returns updated status."""
        if self.step == 0:
            return self.status()
        if self.step == 1:
            if "palm_size" in sample:
                self._samples["palm"].append(float(sample["palm_size"]))
            if "brightness" in sample:
                self._samples["brightness"].append(float(sample["brightness"]))
        elif self.step == 2:
            if "pinch_ratio" in sample:
                r = float(sample["pinch_ratio"])
                # Track the minimum (touch) and maximum (release) seen.
                self._samples["pinch_touch"].append(r)
                self._samples["pinch_release"].append(r)
        elif self.step == 3:
            if "x" in sample:
                self._samples["reach_x"].append(float(sample["x"]))
            if "y" in sample:
                self._samples["reach_y"].append(float(sample["y"]))
        return self.status()

    def advance(self) -> Dict[str, Any]:
        """Commit the current step and move to the next (or finish)."""
        if self.step == 1:
            if self._samples["palm"]:
                self.profile["palm_size_baseline"] = _median(self._samples["palm"])
            if self._samples["brightness"]:
                self.profile["ambient_brightness_mean"] = _median(self._samples["brightness"])
        elif self.step == 2:
            touches = self._samples["pinch_touch"]
            if touches:
                touch = min(touches)
                release = max(touches)
                # Hysteresis: keep a gap between touch and release.
                if release - touch < 0.05:
                    release = touch + 0.08
                self.profile["pinch_touch_ratio"] = round(max(0.10, min(0.45, touch)), 3)
                self.profile["pinch_release_ratio"] = round(max(0.25, min(0.60, release)), 3)
        elif self.step == 3:
            xs = self._samples["reach_x"]
            ys = self._samples["reach_y"]
            if xs:
                span = max(xs) - min(xs)
                self.profile["active_margin_x"] = round(max(0.05, min(0.20, span / 2.0)), 3)
            if ys:
                span = max(ys) - min(ys)
                self.profile["active_margin_y"] = round(max(0.05, min(0.20, span / 2.0)), 3)
        elif self.step == 4:
            self.save()
            self.step = 0
            self.started_at = None
            return self.status()

        self.step += 1
        if self.step > self.total_steps:
            self.step = self.total_steps
        if self.step == self.total_steps:
            # Final step auto-saves.
            self.save()
        return self.status()

    def status(self) -> Dict[str, Any]:
        elapsed = 0.0
        if self.started_at:
            elapsed = time.time() - self.started_at
        return {
            "active": self.step > 0,
            "step": self.step,
            "total_steps": self.total_steps,
            "elapsed": round(elapsed, 1),
            "profile": dict(self.profile),
        }

    # ------------------------------------------------------------------ #
    # Adaptation helpers consumed by the rest of the system
    # ------------------------------------------------------------------ #
    def pinch_touch_ratio(self) -> float:
        return float(self.profile.get("pinch_touch_ratio", 0.28))

    def pinch_release_ratio(self) -> float:
        return float(self.profile.get("pinch_release_ratio", 0.40))

    def active_margin_x(self) -> float:
        return float(self.profile.get("active_margin_x", 0.12))

    def active_margin_y(self) -> float:
        return float(self.profile.get("active_margin_y", 0.12))

    def ema_alpha(self) -> float:
        return float(self.profile.get("ema_alpha", 0.35))


def _median(values) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    if n % 2:
        return float(s[n // 2])
    return float((s[n // 2 - 1] + s[n // 2]) / 2.0)


__all__ = ["CalibrationManager", "DEFAULT_PROFILE"]
