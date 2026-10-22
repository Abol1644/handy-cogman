"""Custom gesture recorder and matcher (Shutter Mode)."""
from __future__ import annotations

import json
import math
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


SHUTTER_SLOTS = {
    "1": "toggle_app_menu",
    "2": "system_shutdown",
    "3": "system_lock",
    "4": "toggle_mute",
    "5": "toggle_control_mode",
}

SLOT_LABELS = {
    "toggle_app_menu": "Toggle App Menu",
    "system_shutdown": "System Shutdown",
    "system_lock": "Lock Workstation",
    "toggle_mute": "Toggle Mute",
}


def _landmarks_to_array(landmarks) -> np.ndarray:
    if isinstance(landmarks, np.ndarray):
        arr = landmarks.astype(float)
    else:
        arr = np.array(landmarks, dtype=float)
    if arr.ndim == 1:
        # Allow flat list of 63 values.
        arr = arr.reshape(21, 3)
    if arr.shape != (21, 3):
        raise ValueError("landmarks must have shape (21, 3)")
    return arr


class CustomGestureManager:
    """Extract, persist, and match custom hand gestures."""

    def __init__(self, path: str = "config/custom_gestures.json",
                 similarity_threshold: float = 0.92,
                 hold_time: float = 0.6,
                 cooldown: float = 1.2) -> None:
        self.path = path
        self.similarity_threshold = float(similarity_threshold)
        self.hold_time = float(hold_time)
        self.cooldown = float(cooldown)
        self.gestures: Dict[str, Dict[str, Any]] = {}
        # Matching state.
        self._current_action: Optional[str] = None
        self._match_start: Optional[float] = None
        self._last_trigger: float = 0.0
        # v2.0: live telemetry for the debug dashboard.
        self.last_match: Optional[str] = None
        self.last_score: float = 0.0
        self.load()

    # ------------------------------------------------------------------ #
    # Feature extraction
    # ------------------------------------------------------------------ #
    @staticmethod
    def extract_features(landmarks) -> np.ndarray:
        """Scale/translation-invariant feature vector from 21 landmarks."""
        pts = _landmarks_to_array(landmarks).copy()
        wrist = pts[0].copy()
        pts -= wrist  # translate relative to wrist

        palm_size = float(np.linalg.norm(pts[9]))  # wrist->middle MCP (wrist now origin)
        if palm_size < 1e-6:
            palm_size = 1.0
        pts /= palm_size

        features: List[float] = []
        # 1) Normalized landmark coordinates (excluding wrist, which is zero).
        features.extend(pts[1:].reshape(-1).tolist())

        # 2) Normalized pairwise distances between fingertips (thumb, index, middle, ring, pinky).
        tips = [4, 8, 12, 16, 20]
        for i in range(len(tips)):
            for j in range(i + 1, len(tips)):
                d = float(np.linalg.norm(pts[tips[i]] - pts[tips[j]]))
                features.append(d)

        # 3) Finger extension ratios: tip distance from wrist / pip distance from wrist.
        finger_chains = [(4, 3, 2), (8, 6, 5), (12, 10, 9), (16, 14, 13), (20, 18, 17)]
        for tip_idx, pip_idx, mcp_idx in finger_chains:
            tip_d = float(np.linalg.norm(pts[tip_idx]))
            pip_d = float(np.linalg.norm(pts[pip_idx]))
            mcp_d = float(np.linalg.norm(pts[mcp_idx]))
            denom = pip_d if pip_d > 1e-6 else 1.0
            features.append(tip_d / denom)
            features.append(mcp_d)  # normalized mcp distance

        # 4) Simple angle proxies: dot products between adjacent finger vectors.
        for a, b in [(5, 9), (9, 13), (13, 17)]:
            va = pts[a]
            vb = pts[b]
            na = float(np.linalg.norm(va))
            nb = float(np.linalg.norm(vb))
            if na > 1e-6 and nb > 1e-6:
                features.append(float(np.dot(va, vb) / (na * nb)))
            else:
                features.append(0.0)

        vec = np.array(features, dtype=float)
        # L2-normalize for cosine similarity.
        n = float(np.linalg.norm(vec))
        if n > 1e-9:
            vec = vec / n
        return vec

    @staticmethod
    def average_features(feature_list: List[np.ndarray]) -> Optional[np.ndarray]:
        if not feature_list:
            return None
        stack = np.stack([np.asarray(f, dtype=float).ravel() for f in feature_list], axis=0)
        avg = stack.mean(axis=0)
        n = float(np.linalg.norm(avg))
        if n > 1e-9:
            avg = avg / n
        return avg

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def load(self) -> None:
        self.gestures = {}
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                raw = data.get("gestures", data if isinstance(data, dict) else {})
                for action, rec in raw.items():
                    if isinstance(rec, dict) and "feature" in rec:
                        self.gestures[action] = {
                            "feature": np.array(rec["feature"], dtype=float),
                            "metadata": rec.get("metadata", {}),
                            "created_at": rec.get("created_at"),
                        }
        except Exception:
            self.gestures = {}

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        data = {"gestures": {}}
        for action, rec in self.gestures.items():
            data["gestures"][action] = {
                "feature": np.asarray(rec["feature"], dtype=float).tolist(),
                "metadata": rec.get("metadata", {}),
                "created_at": rec.get("created_at"),
            }
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def save_gesture(self, action: str, features, metadata: Optional[Dict[str, Any]] = None) -> None:
        vec = np.asarray(features, dtype=float).ravel()
        n = float(np.linalg.norm(vec))
        if n > 1e-9:
            vec = vec / n
        self.gestures[action] = {
            "feature": vec,
            "metadata": metadata or {},
            "created_at": time.time(),
        }
        self.save()

    def delete_gesture(self, action: str) -> bool:
        if action in self.gestures:
            del self.gestures[action]
            self.save()
            return True
        return False

    def list_gestures(self) -> List[str]:
        return sorted(self.gestures.keys())

    # ------------------------------------------------------------------ #
    # Matching
    # ------------------------------------------------------------------ #
    def _cosine(self, a: np.ndarray, b: np.ndarray) -> float:
        a = np.asarray(a, dtype=float).ravel()
        b = np.asarray(b, dtype=float).ravel()
        if a.shape != b.shape:
            return -1.0
        na = float(np.linalg.norm(a))
        nb = float(np.linalg.norm(b))
        if na < 1e-9 or nb < 1e-9:
            return -1.0
        return float(np.dot(a, b) / (na * nb))

    def match(self, landmarks, now: Optional[float] = None) -> Optional[str]:
        """Return a triggered action if a gesture is held for hold_time."""
        if now is None:
            now = time.time()
        if not self.gestures:
            self._current_action = None
            self._match_start = None
            return None

        try:
            feat = self.extract_features(landmarks)
        except Exception:
            return None

        # Find best matching template.
        best_action = None
        best_score = -1.0
        for action, rec in self.gestures.items():
            score = self._cosine(feat, rec["feature"])
            if score > best_score:
                best_score = score
                best_action = action

        if best_action is None or best_score < self.similarity_threshold:
            self._current_action = None
            self._match_start = None
            self.last_match = best_action
            self.last_score = float(best_score)
            return None

        if best_action != self._current_action:
            self._current_action = best_action
            self._match_start = now
            self.last_match = best_action
            self.last_score = float(best_score)
            return None

        # Same action held.
        if self._match_start is None:
            self._match_start = now
            return None

        if (now - self._match_start) >= self.hold_time:
            if (now - self._last_trigger) >= self.cooldown:
                self._last_trigger = now
                self._current_action = None
                self._match_start = None
                return best_action
        return None

    def reset_match(self) -> None:
        self._current_action = None
        self._match_start = None
