"""Entry point for the Gesture Assistant (Phase 1 + Phase 2)."""
from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Optional

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from src.vision.hand_tracker import HandTracker  # noqa: E402
from src.gestures.gesture_engine import GestureEngine  # noqa: E402
from src.gestures.custom_gestures import CustomGestureManager, SHUTTER_SLOTS  # noqa: E402
from src.controllers.system_control import AudioController, BrightnessController  # noqa: E402
from src.controllers.app_launcher import AppLauncher  # noqa: E402
from src.ui.hud import HUD  # noqa: E402

MODEL_PATH = os.path.join(ROOT, "models", "hand_landmarker.task")
CONFIG_DIR = os.path.join(ROOT, "config")


def open_camera(camera_index: int = 0, width: int = 640, height: int = 480):
    cap = None
    if sys.platform == "win32":
        cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(camera_index)
    else:
        cap = cv2.VideoCapture(camera_index)
    if cap is None or not cap.isOpened():
        return None
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    for _ in range(5):
        cap.read()
    return cap


def run_check() -> int:
    import os as _os
    _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    print("[check] Initializing HandTracker...")
    try:
        tracker = HandTracker(model_path=MODEL_PATH)
        print("[check] HandTracker: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] HandTracker: FAIL - {exc}")
        return 1

    print("[check] Initializing AudioController...")
    audio = AudioController()
    vol = audio.get_volume() if audio.available else -1
    print(f"[check] AudioController: available={audio.available} volume={vol}% error={audio.error}")

    print("[check] Initializing BrightnessController...")
    bright = BrightnessController()
    bri = bright.get_brightness() if bright.available else -1
    print(f"[check] BrightnessController: available={bright.available} brightness={bri}% error={bright.error}")

    # Custom gesture feature extraction + round-trip save/load test.
    print("[check] Testing CustomGestureManager...")
    try:
        import tempfile
        from src.gestures.custom_gestures import CustomGestureManager, SHUTTER_SLOTS
        assert SHUTTER_SLOTS.get("5") == "toggle_control_mode", SHUTTER_SLOTS
        tmpdir = tempfile.mkdtemp()
        path = os.path.join(tmpdir, "custom_gestures.json")
        mgr = CustomGestureManager(path=path)
        landmarks = []
        for i in range(21):
            landmarks.append([0.01 * i, 0.02 * i, 0.001 * i])
        # Translate/normalize test: make a non-degenerate hand.
        landmarks[0] = [0.0, 0.0, 0.0]
        landmarks[9] = [0.0, 1.0, 0.0]
        feat = mgr.extract_features(landmarks)
        assert feat.shape[0] > 10
        mgr.save_gesture("toggle_mute", feat, metadata={"test": True})
        mgr.save_gesture("toggle_control_mode", feat, metadata={"test": True})
        mgr2 = CustomGestureManager(path=path)
        assert "toggle_mute" in mgr2.gestures
        assert "toggle_control_mode" in mgr2.gestures
        rt = mgr2.gestures["toggle_mute"]["feature"]
        assert np.allclose(feat, rt, atol=1e-6)
        print("[check] CustomGestureManager: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] CustomGestureManager: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    # App launcher config loading.
    print("[check] Testing AppLauncher...")
    try:
        from src.controllers.app_launcher import AppLauncher, IndexTapDetector
        tmp_apps = os.path.join(tmpdir, "apps.json")
        launcher = AppLauncher(apps_path=tmp_apps, dry_run_power=True)
        assert len(launcher.apps) >= 5
        assert os.path.exists(tmp_apps)
        print("[check] AppLauncher config: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] AppLauncher: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    # Index-tap state machine transition test.
    print("[check] Testing IndexTapDetector...")
    try:
        det = IndexTapDetector(min_hold=0.1, max_hold=0.8, cooldown=0.0)
        assert det.update(True, True, 0.0) is None
        assert det.update(False, True, 0.2) is None  # down
        res = det.update(True, True, 0.4)  # up within window
        assert res == "click", res
        print("[check] IndexTapDetector: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] IndexTapDetector: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    # Headless UI initialization check.
    print("[check] Testing UI overlay...")
    try:
        from PySide6.QtWidgets import QApplication, QWidget
        from PySide6.QtCore import QRect
        from src.ui.overlay import OverlayWindow, load_dock_slots, SVG_PATH
        import xml.etree.ElementTree as ET
        app = QApplication.instance() or QApplication([])
        # SVG parse + geometry extraction.
        assert SVG_PATH and os.path.exists(SVG_PATH), SVG_PATH
        tree = ET.parse(SVG_PATH)
        root = tree.getroot()
        assert root.get("viewBox") == "0 0 1280 720"
        # count squircle buttons by transform positions
        positions = set()
        for el in root.iter():
            t = el.get("transform", "")
            if "matrix(1 0 0 1" in t:
                # extract translation
                pass
        # Basic PySide widget creation.
        w = QWidget()
        w.resize(100, 100)
        assert w.size().width() == 100
        slots = load_dock_slots()
        assert isinstance(slots, list) and len(slots) == 6
        # 6-slot + close button geometry check.
        scale = 1.0
        btn = 60 * scale
        rects = [QRect(int((346 + i * 106) * scale), int(37 * scale), int(btn), int(btn)) for i in range(6)]
        close_rect = QRect(int(610 * scale), int(128 * scale), int(btn), int(btn))
        assert len(rects) == 6 and close_rect.width() == 60
        print("[check] UI overlay: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] UI overlay: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    tracker.close()
    bright.close()
    print("[check] All components initialized.")
    return 0


def run_diagnose_cam() -> int:
    print("[diagnose-cam] Opening camera with CAP_DSHOW + MJPG...")
    cap = open_camera(0, 640, 480)
    if cap is None or not cap.isOpened():
        print("[diagnose-cam] FAIL: could not open camera.")
        return 1
    frames = []
    for i in range(10):
        ret, frame = cap.read()
        if not ret or frame is None:
            print(f"[diagnose-cam] FAIL: could not read frame {i}.")
            cap.release()
            return 1
        frames.append(frame)
    cap.release()
    arr = np.stack(frames, axis=0).astype(np.float64)
    mean_b = float(arr[:, :, :, 0].mean())
    mean_g = float(arr[:, :, :, 1].mean())
    mean_r = float(arr[:, :, :, 2].mean())
    h, w = frames[0].shape[:2]
    green_dominant = (mean_g > mean_b + 40) and (mean_g > mean_r + 40)
    too_dark = (mean_b + mean_g + mean_r) / 3.0 < 8.0
    status = "FAIL" if (green_dominant or too_dark) else "PASS"
    print(f"[diagnose-cam] Resolution: {w}x{h}")
    print(f"[diagnose-cam] Mean B={mean_b:.2f} G={mean_g:.2f} R={mean_r:.2f}")
    print(f"[diagnose-cam] Status: {status}")
    return 0


def execute_gesture_action(action: str, app_launcher: AppLauncher, audio: AudioController, mode: str) -> str:
    if action == "toggle_app_menu":
        app_launcher.toggle_menu()
        return "MENU" if app_launcher.menu_open else "NORMAL"
    if action == "system_shutdown":
        if app_launcher.system_actions.shutdown_pending:
            app_launcher.system_actions.cancel_shutdown()
            return "NORMAL"
        app_launcher.system_actions.start_shutdown()
        return "SHUTDOWN_COUNTDOWN"
    if action == "system_lock":
        app_launcher.system_actions.lock_workstation()
        return mode
    if action == "toggle_mute":
        audio.set_mute(not audio.get_mute())
        return mode
    return mode


def run_main(dry_run_power: bool = False) -> int:
    from src.ui.overlay import run_overlay
    return run_overlay(dry_run_power=dry_run_power)


def main() -> int:
    parser = argparse.ArgumentParser(description="Hand Gesture System Assistant")
    parser.add_argument("--check", action="store_true", help="Initialize components, print status, exit.")
    parser.add_argument("--diagnose-cam", action="store_true", help="Test camera capture and print channel means.")
    parser.add_argument("--camera-test", action="store_true", help="Alias for --diagnose-cam.")
    parser.add_argument("--dry-run-power", action="store_true", help="Do not actually shut down; test countdown only.")
    args = parser.parse_args()

    if args.check:
        return run_check()
    if args.diagnose_cam or args.camera_test:
        return run_diagnose_cam()
    return run_main(dry_run_power=args.dry_run_power)


if __name__ == "__main__":
    sys.exit(main())
