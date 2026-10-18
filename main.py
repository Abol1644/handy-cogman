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
    tracker = HandTracker(model_path=MODEL_PATH)
    engine = GestureEngine()
    audio = AudioController()
    bright = BrightnessController()
    hud = HUD()
    custom = CustomGestureManager(path=os.path.join(CONFIG_DIR, "custom_gestures.json"))
    app_launcher = AppLauncher(apps_path=os.path.join(CONFIG_DIR, "apps.json"), dry_run_power=dry_run_power)

    cap = open_camera(0, 640, 480)
    if cap is None or not cap.isOpened():
        print("ERROR: Could not open webcam.")
        tracker.close()
        bright.close()
        return 1

    print("Gesture Assistant running. Press 'q' or ESC to quit.")
    print(f"Audio available: {audio.available} (vol={audio.get_volume()}%)")
    print(f"Brightness available: {bright.available} (bri={bright.get_brightness()}%)")

    mode = "NORMAL"
    control_mode_active = False
    last_control_toggle = 0.0
    last_control_activity = now if False else time.time()
    shutter_selected: Optional[str] = None
    shutter_deadline: Optional[float] = None
    shutter_features: list = []
    shutter_flash_text: Optional[str] = None
    shutter_flash_until: float = 0.0

    prev_time = time.time()
    fps = 0.0

    try:
        while True:
            ret, frame = cap.read()
            if not ret or frame is None:
                break

            now = time.time()
            dt = now - prev_time
            prev_time = now
            if dt > 0:
                fps = 1.0 / dt

            hands = tracker.process(frame)
            states = engine.process(hands, frame.shape) if mode == "NORMAL" else {
                "volume": {"active": False, "value": None, "apply": False},
                "brightness": {"active": False, "value": None, "apply": False},
            }

            # Mirrored display + landmarks.
            display = cv2.flip(frame, 1)
            fh, fw = frame.shape[:2]
            mirrored_hands = []
            for hand in hands:
                nh = dict(hand)
                nh["landmarks_px"] = [(fw - 1 - x, y) for (x, y) in hand.get("landmarks_px", [])]
                nh["landmarks_norm"] = [(1.0 - x, y, z) for (x, y, z) in hand.get("landmarks_norm", [])]
                mirrored_hands.append(nh)

            # Volume/brightness apply only in NORMAL mode.
            vol_state = states["volume"]
            bri_state = states["brightness"]
            if mode == "NORMAL" and control_mode_active:
                if vol_state["active"] and vol_state["apply"] and vol_state["value"] is not None:
                    audio.set_volume(int(round(vol_state["value"])))
                    last_control_activity = now
                if bri_state["active"] and bri_state["apply"] and bri_state["value"] is not None:
                    bright.set_brightness(int(round(bri_state["value"])))
                    last_control_activity = now

            # Refresh HUD values without blocking.
            if vol_state["value"] is None:
                v = audio.get_volume()
                vol_state = dict(vol_state)
                vol_state["value"] = v if v >= 0 else 0
            if bri_state["value"] is None:
                b = bright.get_brightness()
                bri_state = dict(bri_state)
                bri_state["value"] = b if b >= 0 else 0

            # Custom gesture matching in NORMAL mode.
            if mode == "NORMAL" and hands:
                for hand in hands:
                    action = custom.match(hand.get("landmarks_norm"), now)
                    if action:
                        if action == "toggle_control_mode":
                            if now - last_control_toggle >= 1.2:
                                control_mode_active = not control_mode_active
                                last_control_toggle = now
                                last_control_activity = now
                        else:
                            mode = execute_gesture_action(action, app_launcher, audio, mode)
                        break

            # Auto-lock control mode after 5s of no hands.
            if control_mode_active and mode == "NORMAL":
                if hands:
                    last_control_activity = now
                elif now - last_control_activity >= 5.0:
                    control_mode_active = False

            # System actions update (shutdown countdown).
            action_result = app_launcher.system_actions.update(now)
            if action_result and mode == "SHUTDOWN_COUNTDOWN":
                print(f"[system] {action_result}")
                mode = "NORMAL"
                app_launcher.close_menu()

            # Sync menu state -> mode.
            if app_launcher.menu_open and mode not in ("SHUTTER_SELECT", "SHUTTER_COUNTDOWN"):
                mode = "MENU"
            if not app_launcher.menu_open and mode == "MENU":
                mode = "NORMAL"

            # Shutter mode logic.
            if mode == "SHUTTER_SELECT":
                pass
            elif mode == "SHUTTER_COUNTDOWN" and shutter_deadline is not None:
                remaining = max(0.0, shutter_deadline - now)
                # Collect features.
                if hands:
                    try:
                        feat = custom.extract_features(hands[0].get("landmarks_norm"))
                        shutter_features.append(feat)
                        if len(shutter_features) > 30:
                            shutter_features = shutter_features[-30:]
                    except Exception:
                        pass
                if remaining <= 0.0:
                    # Finalize.
                    recent = shutter_features[-10:] if len(shutter_features) >= 5 else shutter_features
                    avg = CustomGestureManager.average_features(recent)
                    if avg is not None and shutter_selected:
                        custom.save_gesture(shutter_selected, avg, metadata={"slot": shutter_selected})
                        shutter_flash_text = "SAVED!"
                        shutter_flash_until = now + 1.5
                    shutter_selected = None
                    shutter_deadline = None
                    shutter_features = []
                    mode = "NORMAL"

            # Pointer update in MENU mode.
            if mode == "MENU":
                hand_for_pointer = mirrored_hands[0] if mirrored_hands else None
                app_launcher.update_pointer(hand_for_pointer, display.shape, now)

            # Shutdown countdown cancel via ESC handled in key section.

            # Base HUD.
            auto_lock_remaining = (5.0 - (now - last_control_activity)) if control_mode_active else None
            hud_control_active = bool(control_mode_active and mode == "NORMAL")
            out = hud.draw(display, fps, vol_state, bri_state, mirrored_hands,
                           mode=mode, control_active=hud_control_active,
                           auto_lock_remaining=auto_lock_remaining)

            # Mode overlays.
            if mode == "MENU":
                out = app_launcher.draw_menu(out, now)
            elif mode in ("SHUTTER_SELECT", "SHUTTER_COUNTDOWN"):
                countdown = None
                if mode == "SHUTTER_COUNTDOWN" and shutter_deadline is not None:
                    countdown = max(0.0, shutter_deadline - now)
                flash = shutter_flash_text if now < shutter_flash_until else None
                out = hud.draw_shutter_overlay(out, mode, shutter_selected, countdown, flash)
            if app_launcher.system_actions.shutdown_pending:
                rem = app_launcher.system_actions.shutdown_remaining(now)
                out = hud.draw_shutdown_overlay(out, rem)

            # Clear flash.
            if shutter_flash_text and now >= shutter_flash_until:
                shutter_flash_text = None

            cv2.imshow("Gesture Assistant - Phase 1", out)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == 27:  # ESC
                if app_launcher.system_actions.shutdown_pending:
                    app_launcher.system_actions.cancel_shutdown()
                    mode = "NORMAL"
                    continue
                if mode == "MENU":
                    app_launcher.close_menu()
                    mode = "NORMAL"
                    continue
                break

            # Shutter keys.
            if mode == "NORMAL" and key == ord("s"):
                mode = "SHUTTER_SELECT"
                shutter_selected = None
                shutter_deadline = None
                shutter_features = []
                continue
            if mode in ("SHUTTER_SELECT", "SHUTTER_COUNTDOWN") and key == ord("c"):
                mode = "NORMAL"
                shutter_selected = None
                shutter_deadline = None
                shutter_features = []
                continue
            if mode == "SHUTTER_SELECT":
                ch = chr(key) if 0 <= key < 256 else ""
                if ch in SHUTTER_SLOTS:
                    shutter_selected = SHUTTER_SLOTS[ch]
                    shutter_deadline = now + 3.0
                    shutter_features = []
                    mode = "SHUTTER_COUNTDOWN"
                    continue
            if mode == "NORMAL" and key == ord("m"):
                app_launcher.toggle_menu()
                mode = "MENU" if app_launcher.menu_open else "NORMAL"
                continue
            if key == ord("v") or key == 32:  # SPACE
                if now - last_control_toggle >= 1.2:
                    control_mode_active = not control_mode_active
                    last_control_toggle = now
                    last_control_activity = now
                continue
    finally:
        cap.release()
        cv2.destroyAllWindows()
        tracker.close()
        bright.close()

    return 0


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
