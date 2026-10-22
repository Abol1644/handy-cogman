"""MediaPipe Hands wrapper for the Gesture Assistant.

Returns normalized + pixel landmarks, handedness (Left/Right) and finger-up
states for each detected hand.
"""
from __future__ import annotations

import os
import time
import urllib.request
from typing import Dict, List, Optional, Tuple

import cv2
import mediapipe as mp
import numpy as np

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)


def ensure_model(model_path: str) -> None:
    """Download the hand landmarker model if it is missing."""
    if os.path.exists(model_path):
        return
    os.makedirs(os.path.dirname(model_path) or ".", exist_ok=True)
    print(f"[model] Downloading hand_landmarker.task to {model_path} ...")
    urllib.request.urlretrieve(MODEL_URL, model_path)
    print("[model] Download complete.")

from mediapipe.tasks.python import vision
from mediapipe.tasks.python.core import base_options as base_options_module
from mediapipe.tasks.python.vision.core import vision_task_running_mode as running_mode_module


# MediaPipe hand landmark indices.
THUMB_TIP = 4
THUMB_IP = 3
INDEX_TIP = 8
INDEX_PIP = 6
MIDDLE_TIP = 12
MIDDLE_PIP = 10
RING_TIP = 16
RING_PIP = 14
PINKY_TIP = 20
PINKY_PIP = 18

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]


class HandTracker:
    """Wraps MediaPipe HandLandmarker for real-time hand tracking."""

    def __init__(
        self,
        model_path: str = "models/hand_landmarker.task",
        max_num_hands: int = 2,
        min_detection_confidence: float = 0.6,
        min_tracking_confidence: float = 0.5,
        min_presence_confidence: float = 0.5,
        calibration: Optional[dict] = None,
    ) -> None:
        ensure_model(model_path)
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Hand landmarker model not found at '{model_path}'. "
                "Download hand_landmarker.task into the models/ directory."
            )
        options = vision.HandLandmarkerOptions(
            base_options=base_options_module.BaseOptions(model_asset_path=model_path),
            running_mode=running_mode_module.VisionTaskRunningMode.VIDEO,
            num_hands=max_num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_presence_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._timestamp_ms = 0
        self._last_ts = 0.0
        # v2.0 calibration: the user's measured palm size is the reference
        # for "how far is this hand from the camera".
        self.palm_size_baseline = 0.18
        if calibration:
            self.apply_calibration(calibration)

    def apply_calibration(self, profile: dict) -> None:
        """Adopt the calibrated palm-size baseline (v2.0)."""
        try:
            value = float(profile.get("palm_size_baseline", self.palm_size_baseline))
        except Exception:
            return
        if 0.01 <= value <= 1.0:
            self.palm_size_baseline = value

    def process(self, frame_bgr: np.ndarray) -> List[Dict]:
        """Process an unmirrored BGR frame and return a list of hand dicts.

        Each dict contains:
            handedness: 'Left' or 'Right'
            landmarks_norm: list of (x, y, z) normalized coords
            landmarks_px: list of (x, y) pixel coords
            finger_states: list[bool] of length 5 (thumb..pinky)
            pinch_distance_px: float distance between thumb tip (4) and index tip (8)
            pinch_distance_norm: float normalized distance
        """
        if frame_bgr is None or frame_bgr.size == 0:
            return []

        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        # Monotonically increasing timestamp (ms).
        now = time.monotonic() * 1000.0
        if now <= self._last_ts:
            now = self._last_ts + 1.0
        self._last_ts = now
        ts = int(now)

        result = self._landmarker.detect_for_video(mp_image, ts)

        hands: List[Dict] = []
        if not result or not result.hand_landmarks:
            return hands

        for idx, landmarks in enumerate(result.hand_landmarks):
            # Handedness label.
            label = "Right"
            if result.handedness and idx < len(result.handedness):
                cats = result.handedness[idx]
                if cats:
                    label = cats[0].category_name or label

            norm = [(lm.x, lm.y, lm.z) for lm in landmarks]
            px = [(int(lm.x * w), int(lm.y * h)) for lm in landmarks]

            finger_states = self._finger_states(norm, px, label)

            dx = px[THUMB_TIP][0] - px[INDEX_TIP][0]
            dy = px[THUMB_TIP][1] - px[INDEX_TIP][1]
            pinch_px = float(np.hypot(dx, dy))
            ndx = norm[THUMB_TIP][0] - norm[INDEX_TIP][0]
            ndy = norm[THUMB_TIP][1] - norm[INDEX_TIP][1]
            pinch_norm = float(np.hypot(ndx, ndy))

            # Palm size (wrist 0 -> middle MCP 9) in normalized units, plus
            # the ratio against the calibrated baseline (v2.0).
            palm_px = float(np.hypot(px[9][0] - px[0][0], px[9][1] - px[0][1]))
            palm_norm = palm_px / max(1.0, float(w))
            palm_ratio = palm_norm / max(1e-6, self.palm_size_baseline)

            hands.append(
                {
                    "handedness": label,
                    "landmarks_norm": norm,
                    "landmarks_px": px,
                    "finger_states": finger_states,
                    "pinch_distance_px": pinch_px,
                    "pinch_distance_norm": pinch_norm,
                    "palm_size": palm_norm,
                    "palm_size_px": palm_px,
                    "palm_ratio": palm_ratio,
                }
            )

        return hands

    @staticmethod
    def _finger_states(norm: List[Tuple[float, float, float]],
                       px: List[Tuple[int, int]],
                       handedness: str) -> List[bool]:
        """Return [thumb, index, middle, ring, pinky] extended flags."""
        states = [False, False, False, False, False]

        # Thumb: compare x positions (tip vs ip) depending on handedness.
        # For a right hand on a non-mirrored frame, thumb extended means tip.x < ip.x.
        if handedness == "Right":
            states[0] = norm[THUMB_TIP][0] < norm[THUMB_IP][0]
        else:
            states[0] = norm[THUMB_TIP][0] > norm[THUMB_IP][0]

        # Other fingers: tip above pip (smaller y) => extended.
        finger_tips = [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]
        finger_pips = [INDEX_PIP, MIDDLE_PIP, RING_PIP, PINKY_PIP]
        for i, (tip, pip) in enumerate(zip(finger_tips, finger_pips), start=1):
            states[i] = norm[tip][1] < norm[pip][1]

        return states

    def close(self) -> None:
        try:
            self._landmarker.close()
        except Exception:
            pass
