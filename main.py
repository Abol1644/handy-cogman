"""Entry point for the Gesture Assistant (Python backend + Electron UI)."""
from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import math
import os
import subprocess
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
from src.controllers import dock_slots as dock_slots_cfg  # noqa: E402
from src.controllers.app_launcher import (  # noqa: E402
    AppLauncher,
    IndexTapDetector,
    PinchClickDetector,
    pinch_midpoint,
    pinch_ratio_from_pixels,
)
from src.bridge.ws_server import BridgeServer  # noqa: E402

MODEL_PATH = os.path.join(ROOT, "models", "hand_landmarker.task")
CONFIG_DIR = os.path.join(ROOT, "config")
UI_DIR = os.path.join(ROOT, "ui-electron")

# Pinch interaction constants (normalised pinch ratio = |thumb tip - index tip| / palm size)
PINCH_CLOSE_RATIO = 0.28     # tips touching -> click
PINCH_OPEN_RATIO = 0.40      # must re-open past this before another click
PINCH_PREPINCH_RATIO = 0.36  # cursor freezes here (pre-pinch) -> zero click drift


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

    print("[check] Testing CustomGestureManager...")
    try:
        import tempfile
        from src.gestures.custom_gestures import CustomGestureManager
        tmpdir = tempfile.mkdtemp()
        path = os.path.join(tmpdir, "custom_gestures.json")
        mgr = CustomGestureManager(path=path)
        landmarks = []
        for i in range(21):
            landmarks.append([0.01 * i, 0.02 * i, 0.001 * i])
        landmarks[0] = [0.0, 0.0, 0.0]
        landmarks[9] = [0.0, 1.0, 0.0]
        feat = mgr.extract_features(landmarks)
        assert feat.shape[0] > 10
        assert SHUTTER_SLOTS.get("5") == "toggle_control_mode"
        mgr.save_gesture("toggle_mute", feat, metadata={"test": True})
        mgr.save_gesture("toggle_control_mode", feat, metadata={"test": True})
        mgr2 = CustomGestureManager(path=path)
        assert "toggle_mute" in mgr2.gestures
        assert "toggle_control_mode" in mgr2.gestures
        print("[check] CustomGestureManager: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] CustomGestureManager: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing AppLauncher...")
    try:
        from src.controllers.app_launcher import AppLauncher, IndexTapDetector
        tmp_apps = os.path.join(tmpdir, "apps.json")
        launcher = AppLauncher(apps_path=tmp_apps, dry_run_power=True)
        assert len(launcher.apps) >= 5
        assert os.path.exists(tmp_apps)
        det = IndexTapDetector(min_hold=0.1, max_hold=0.8, cooldown=0.0)
        assert det.update(True, True, 0.0) is None
        assert det.update(False, True, 0.2) is None
        res = det.update(True, True, 0.4)
        assert res == "click", res
        print("[check] AppLauncher config: OK")
        print("[check] IndexTapDetector: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] AppLauncher/IndexTap: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing UI overlay (Electron)...")
    try:
        import xml.etree.ElementTree as ET
        from src.controllers.dock_slots import default_dock_slots, load_dock_slots

        # 1) The Electron project + entrypoint must exist.
        pkg_path = os.path.join(UI_DIR, "package.json")
        assert os.path.exists(pkg_path), "ui-electron/package.json missing"
        import json as _json
        with open(pkg_path, "r", encoding="utf-8") as f:
            pkg = _json.load(f)
        main_entry = pkg.get("main", "")
        assert main_entry == "electron/main.cjs", f"unexpected electron entry: {main_entry}"
        assert os.path.exists(os.path.join(UI_DIR, "electron", "main.cjs"))
        assert os.path.exists(os.path.join(UI_DIR, "electron", "preload.cjs"))
        assert os.path.exists(os.path.join(UI_DIR, "dist", "index.html")), "dist/index.html missing"

        # 2) The Figma reference SVG must still parse.
        svg_path = None
        for root_dir, _dirs, files in os.walk(os.path.join(ROOT, "ui")):
            for fname in files:
                if fname.lower() == "screen.svg":
                    svg_path = os.path.join(root_dir, fname)
                    break
        assert svg_path and os.path.exists(svg_path), "ui/screen.svg missing"
        tree = ET.parse(svg_path)
        svg_root = tree.getroot()
        assert svg_root.get("viewBox") == "0 0 1280 720", svg_root.get("viewBox")

        # 3) Dock geometry: 6 slots + 1 close button.
        slots = load_dock_slots() or default_dock_slots()
        assert isinstance(slots, list) and len(slots) == 6, len(slots)
        btn = 60
        rects = [(int(346 + i * 106), int(37), btn, btn) for i in range(6)]
        close_rect = (int(610), int(128), btn, btn)
        assert len(rects) == 6 and close_rect[2] == 60
        # Slot roles: telegram, ai, 3x custom, settings.
        assert slots[0].get("type") == "telegram"
        assert slots[1].get("type") == "url"
        assert slots[5].get("type") == "settings"

        # 4) Every React clickable must carry the hand-cursor hit-test hooks.
        comp_dir = os.path.join(UI_DIR, "src", "components")
        expected_hooks = {
            "AppDock.tsx": ['data-id={`dock-${i}`}', 'data-id="dock-close"'],
            "ShutterStudio.tsx": ['data-id="shutter-cancel"', 'data-id="shutter-lang"'],
            "ShutdownModal.tsx": ['data-id="shutdown-cancel"'],
            "DynamicIsland.tsx": ['data-id="lang-toggle"'],
        }
        for fname, hooks in expected_hooks.items():
            fpath = os.path.join(comp_dir, fname)
            assert os.path.exists(fpath), f"{fname} missing"
            with open(fpath, "r", encoding="utf-8") as f:
                src = f.read()
            assert 'data-interactive="true"' in src, f"{fname}: missing data-interactive"
            for hook in hooks:
                assert hook in src, f"{fname}: missing {hook}"
        print("[check] UI overlay (Electron): OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] UI overlay (Electron): FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing WebSocket bridge...")
    try:
        from src.bridge.ws_server import BridgeServer
        import websockets
        import threading

        server = BridgeServer(port=8799)
        server.start()
        time.sleep(0.5)

        async def _handshake():
            async with websockets.connect("ws://127.0.0.1:8799") as ws:
                await ws.send(json.dumps({"action": "ping"}))
                return True

        ok = asyncio.run(_handshake())
        assert ok is True
        server.stop()
        print("[check] WebSocket bridge: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] WebSocket bridge: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing pinch-click detector & shutter routing...")
    try:
        from src.controllers.app_launcher import PinchClickDetector
        det = PinchClickDetector(close_threshold=0.28, open_threshold=0.40, cooldown=0.0)
        # Wide open: no click.
        assert det.update(0.90, True, 0.0) is None
        # Pinch closed -> single rising-edge click.
        assert det.update(0.20, True, 0.1) == "click"
        # Still held: must NOT fire again.
        assert det.update(0.18, True, 0.2) is None
        assert det.update(0.15, True, 0.3) is None
        # Still not re-armed (0.35 < 0.40 open threshold).
        assert det.update(0.35, True, 0.4) is None
        # Fully open -> re-arm, then close again -> new click.
        assert det.update(0.55, True, 0.5) is None
        assert det.update(0.20, True, 0.6) == "click"
        # Progress: 0 when wide open -> 1 when touching.
        assert PinchClickDetector.progress(0.60) == 0.0
        assert PinchClickDetector.progress(0.28) == 1.0
        mid = PinchClickDetector.progress(0.44)
        assert 0.0 < mid < 1.0, mid
        # Pointer lost resets the latch.
        det2 = PinchClickDetector(cooldown=0.0)
        assert det2.update(0.20, True, 0.0) == "click"
        det2.update(0.20, False, 0.1)
        assert det2.pressed is False
        # Midpoint cursor: thumb(4) + index(8) average.
        from src.controllers.app_launcher import pinch_midpoint, pinch_ratio_from_pixels
        lm = [[0.0, 0.0, 0.0]] * 21
        lm[4] = [0.40, 0.30, 0.0]   # thumb tip
        lm[8] = [0.60, 0.50, 0.0]   # index tip
        mx, my = pinch_midpoint(lm)
        assert abs(mx - 0.50) < 1e-9 and abs(my - 0.40) < 1e-9, (mx, my)
        # Moving the thumb towards the index keeps the midpoint exactly halfway.
        lm[4] = [0.55, 0.35, 0.0]
        mx2, my2 = pinch_midpoint(lm)
        assert abs(mx2 - 0.575) < 1e-9 and abs(my2 - 0.425) < 1e-9, (mx2, my2)
        # Pinch ratio from pixels: touching tips -> small ratio.
        px = [[0, 0]] * 21
        px[0] = [0, 0]
        px[9] = [0, 100]      # palm size = 100
        px[4] = [50, 50]
        px[8] = [52, 52]      # tips ~2.8px apart -> ratio ~0.028
        assert pinch_ratio_from_pixels(px) < 0.05, pinch_ratio_from_pixels(px)
        px[8] = [300, 300]    # far apart -> large ratio
        assert pinch_ratio_from_pixels(px) > 1.0, pinch_ratio_from_pixels(px)
        # Shutter command routing: both key names resolve to the same slot.
        assert _shutter_slot_from_cmd({"action": "start_shutter", "slot": "toggle_mute"}) == "toggle_mute"
        assert _shutter_slot_from_cmd({"action": "start_shutter", "slot_name": "system_lock"}) == "system_lock"
        assert _shutter_slot_from_cmd({"action": "start_shutter"}) is None
        print("[check] Pinch detector & shutter routing: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] Pinch detector & shutter routing: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing fonts, i18n & settings...")
    try:
        fonts_dir = os.path.join(UI_DIR, "src", "assets", "fonts")
        expected_fonts = [
            "IRANSansX-Regular.woff2",
            "IRANSansX-DemiBold.woff2",
            "IRANSansX-Bold.woff2",
            "IRANSansXFaNum-Regular.woff",
            "Manrope-VariableFont_wght.ttf",
        ]
        for fname in expected_fonts:
            assert os.path.exists(os.path.join(fonts_dir, fname)), fname
        i18n_path = os.path.join(UI_DIR, "src", "i18n.ts")
        assert os.path.exists(i18n_path), "i18n.ts missing"
        with open(i18n_path, "r", encoding="utf-8") as f:
            i18n_src = f.read()
        assert "toggle_control_mode" in i18n_src and "system_shutdown" in i18n_src
        css_path = os.path.join(UI_DIR, "src", "index.css")
        with open(css_path, "r", encoding="utf-8") as f:
            css_src = f.read()
        assert "font-family: 'font-fa'" in css_src, "font-fa @font-face missing"
        assert "font-family: 'font-en'" in css_src, "font-en @font-face missing"
        # Settings persistence round-trip (language).
        import tempfile
        sdir = tempfile.mkdtemp()
        _save_settings(sdir, {"language": "fa"})
        assert _load_settings(sdir).get("language") == "fa"
        _save_settings(sdir, {"language": "en"})
        assert _load_settings(sdir).get("language") == "en"
        # Non-blocking launcher must return immediately.
        from src.controllers.app_launcher import launch_detached_async
        t0 = time.time()
        launch_detached_async(os.path.join(tempfile.gettempdir(), "nonexistent-ga-probe.exe"))
        elapsed = time.time() - t0
        assert elapsed < 0.2, f"launch blocked for {elapsed:.3f}s"
        print(f"[check] Fonts & i18n: OK ({len(expected_fonts)} fonts, launcher {elapsed*1000:.1f}ms)")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] Fonts & i18n: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Checking Electron build...")
    try:
        dist = os.path.join(UI_DIR, "dist")
        # Do not force build here; just verify npm exists and project scaffolded.
        assert os.path.exists(os.path.join(UI_DIR, "package.json")), "ui-electron/package.json missing"
        electron_bin = os.path.join(UI_DIR, "node_modules", ".bin", "electron.cmd")
        assert os.path.exists(electron_bin), f"electron binary missing: {electron_bin}"
        ver = subprocess.run([electron_bin, "--version"], cwd=UI_DIR, capture_output=True, text=True, shell=True)
        assert ver.returncode == 0, f"electron --version failed: {ver.stderr}"
        # Run production build to ensure zero TS/Vite errors.
        build = subprocess.run(["npm", "run", "build"], cwd=UI_DIR, capture_output=True, text=True, shell=True)
        if build.returncode != 0:
            raise RuntimeError(build.stderr[-500:] or build.stdout[-500:])
        assert os.path.exists(os.path.join(UI_DIR, "dist", "index.html")), "dist/index.html missing"
        print(f"[check] Electron binary: {ver.stdout.strip()}")
        print("[check] Electron project: build OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] Electron project: FAIL - {exc}")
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


def send_media_key(vk: int) -> None:
    if sys.platform != "win32":
        return
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, 2, 0)


VK_PLAY_PAUSE = 0xB3
VK_NEXT = 0xB0
VK_PREV = 0xB1


def run_backend(dry_run_power: bool = False, backend_only: bool = False) -> int:
    tracker = HandTracker(model_path=MODEL_PATH)
    engine = GestureEngine()
    audio = AudioController()
    bright = BrightnessController()
    custom = CustomGestureManager(path=os.path.join(CONFIG_DIR, "custom_gestures.json"))
    app_launcher = AppLauncher(apps_path=os.path.join(CONFIG_DIR, "apps.json"), dry_run_power=dry_run_power)

    bridge = BridgeServer()
    bridge.start()
    time.sleep(0.5)

    electron_proc = None
    if not backend_only:
        try:
            electron_bin = os.path.join(UI_DIR, "node_modules", ".bin", "electron.cmd")
            dist_index = os.path.join(UI_DIR, "dist", "index.html")
            if not os.path.exists(dist_index):
                print("[backend] Building Electron renderer...")
                subprocess.run(["npm", "run", "build"], cwd=UI_DIR, shell=True, check=False)
            if os.path.exists(electron_bin):
                electron_proc = subprocess.Popen([electron_bin, "."], cwd=UI_DIR, shell=True)
                print("[backend] Electron overlay launched.")
            else:
                print(f"[backend] Electron binary not found at {electron_bin}")
        except Exception as exc:
            print(f"[backend] Failed to spawn Electron: {exc}")

    cap = open_camera(0, 640, 480)
    print("Gesture Assistant backend running. Press Ctrl+C to quit.")
    print(f"Audio available: {audio.available} (vol={audio.get_volume()}%)")
    print(f"Brightness available: {bright.available} (bri={bright.get_brightness()}%)")

    mode = "NORMAL"
    control_mode_active = False
    last_control_toggle = 0.0
    last_control_activity = time.time()
    shutter_selected = None
    shutter_deadline = None
    shutter_features = []
    shutter_flash_text = None
    shutter_flash_until = 0.0

    # dock virtual cursor state (thumb-tip <-> index-tip midpoint + pinch click)
    dock_tap = IndexTapDetector(min_hold=0.12, max_hold=1.0, cooldown=0.4)
    pinch_det = PinchClickDetector(close_threshold=0.28, open_threshold=0.40, cooldown=0.35)
    dock_cx, dock_cy = 0.5, 0.5
    dock_anchor = None
    click_until = 0.0

    settings = _load_settings(CONFIG_DIR)
    language = settings.get("language", "en")
    if not os.path.exists(os.path.join(CONFIG_DIR, "settings.json")):
        _save_settings(CONFIG_DIR, settings)

    def _reset_click_lock():
        """Clear any stuck click / dwell / anchor state after an action."""
        nonlocal click_until, dock_anchor
        click_until = 0.0
        dock_anchor = None
        try:
            dock_tap._reset()
        except Exception:
            pass
        try:
            pinch_det.reset()
        except Exception:
            pass

    # air media tracking
    index_x_history = []
    fist_start = None
    last_media = 0.0

    prev_time = time.time()
    try:
        while True:
            now = time.time()
            # Handle commands. Each command is isolated so a malformed or
            # failing command can NEVER take down the camera/gesture loop.
            for cmd in bridge.drain_commands():
                try:
                    if not isinstance(cmd, dict):
                        continue
                    action = cmd.get("action")
                    if action == "set_mode":
                        requested = str(cmd.get("mode", mode)).upper()
                        # Map UI-facing mode names to internal state machine names.
                        if requested in ("STANDBY", "NORMAL"):
                            mode = "NORMAL"
                        elif requested == "CONTROL":
                            mode = "NORMAL"
                            if not control_mode_active and (now - last_control_toggle) >= 1.2:
                                control_mode_active = True
                                last_control_toggle = now
                                last_control_activity = now
                        elif requested == "DOCK":
                            mode = "DOCK"
                        elif requested == "SHUTTER":
                            mode = "SHUTTER_SELECT"
                        elif requested == "SHUTDOWN_COUNTDOWN":
                            mode = "SHUTDOWN_COUNTDOWN"
                        else:
                            mode = requested
                        _reset_click_lock()
                    elif action == "trigger_slot":
                        idx = int(cmd.get("index", -1))
                        result = _launch_dock_slot(idx, CONFIG_DIR)
                        if result == "settings":
                            mode = "SHUTTER_SELECT"
                        else:
                            # Close the dock after an action so gestures resume cleanly.
                            mode = "NORMAL"
                        _reset_click_lock()
                    elif action == "assign_slot":
                        idx = int(cmd.get("index", -1))
                        path = cmd.get("path")
                        icon = cmd.get("icon")
                        if 0 <= idx < 6 and path:
                            _assign_dock_slot(idx, path, icon, CONFIG_DIR)
                        _reset_click_lock()
                    elif action == "start_shutter":
                        # Accept both `slot` and `slot_name` for robustness.
                        slot = _shutter_slot_from_cmd(cmd)
                        if slot:
                            # Start the 3s capture countdown for that binding slot.
                            shutter_selected = slot
                            shutter_deadline = now + 3.0
                            shutter_features = []
                            mode = "SHUTTER_COUNTDOWN"
                        else:
                            mode = "SHUTTER_SELECT"
                        _reset_click_lock()
                    elif action == "cancel_shutter":
                        mode = "NORMAL"
                        shutter_selected = None
                        shutter_deadline = None
                        shutter_features = []
                        _reset_click_lock()
                    elif action == "cancel_shutdown":
                        app_launcher.system_actions.cancel_shutdown()
                        mode = "NORMAL"
                        _reset_click_lock()
                    elif action == "toggle_control":
                        if now - last_control_toggle >= 1.2:
                            control_mode_active = not control_mode_active
                            last_control_toggle = now
                            last_control_activity = now
                        _reset_click_lock()
                    elif action == "set_language":
                        lang = str(cmd.get("lang", "en")).lower()
                        if lang in ("en", "fa"):
                            settings["language"] = lang
                            _save_settings(CONFIG_DIR, settings)
                            language = lang
                        _reset_click_lock()
                    elif action == "air_media":
                        c = cmd.get("command")
                        if c == "play_pause":
                            send_media_key(VK_PLAY_PAUSE)
                        elif c == "next":
                            send_media_key(VK_NEXT)
                        elif c == "prev":
                            send_media_key(VK_PREV)
                except Exception as exc:  # noqa: BLE001
                    print(f"[backend] command error (ignored): {exc}")

            # camera
            ret, frame = (cap.read() if cap is not None else (False, None))
            if not ret or frame is None:
                time.sleep(0.03)
                continue

            hands = tracker.process(frame)
            states = engine.process(hands, frame.shape) if mode == "NORMAL" else {
                "volume": {"active": False, "value": None, "apply": False},
                "brightness": {"active": False, "value": None, "apply": False},
            }
            vol_state = states["volume"]
            bri_state = states["brightness"]

            # control apply
            if mode == "NORMAL" and control_mode_active:
                if vol_state["active"] and vol_state["apply"] and vol_state["value"] is not None:
                    audio.set_volume(int(round(vol_state["value"])))
                    last_control_activity = now
                if bri_state["active"] and bri_state["apply"] and bri_state["value"] is not None:
                    bright.set_brightness(int(round(bri_state["value"])))
                    last_control_activity = now

            if vol_state["value"] is None:
                v = audio.get_volume()
                vol_state = dict(vol_state)
                vol_state["value"] = v if v >= 0 else 0
            if bri_state["value"] is None:
                b = bright.get_brightness()
                bri_state = dict(bri_state)
                bri_state["value"] = b if b >= 0 else 0

            # custom gestures
            if mode == "NORMAL" and hands:
                for hand in hands:
                    action = custom.match(hand.get("landmarks_norm"), now)
                    if action:
                        if action == "toggle_control_mode":
                            if now - last_control_toggle >= 1.2:
                                control_mode_active = not control_mode_active
                                last_control_toggle = now
                                last_control_activity = now
                        elif action == "toggle_app_menu":
                            mode = "DOCK"
                        elif action == "system_shutdown":
                            app_launcher.system_actions.start_shutdown()
                            mode = "SHUTDOWN_COUNTDOWN"
                        elif action == "system_lock":
                            app_launcher.system_actions.lock_workstation()
                        elif action == "toggle_mute":
                            audio.set_mute(not audio.get_mute())
                        break

            # auto-lock
            if control_mode_active and mode == "NORMAL":
                if hands:
                    last_control_activity = now
                elif now - last_control_activity >= 5.0:
                    control_mode_active = False

            # system actions
            app_launcher.system_actions.update(now)
            if app_launcher.system_actions.shutdown_pending is False and mode == "SHUTDOWN_COUNTDOWN":
                mode = "NORMAL"

            # shutter logic
            if mode == "SHUTTER_SELECT":
                pass
            elif mode == "SHUTTER_COUNTDOWN" and shutter_deadline is not None:
                if hands:
                    try:
                        feat = custom.extract_features(hands[0].get("landmarks_norm"))
                        shutter_features.append(feat)
                        if len(shutter_features) > 30:
                            shutter_features = shutter_features[-30:]
                    except Exception:
                        pass
                if now >= shutter_deadline:
                    recent = shutter_features[-10:] if len(shutter_features) >= 5 else shutter_features
                    avg = CustomGestureManager.average_features(recent)
                    if avg is not None and shutter_selected:
                        custom.save_gesture(shutter_selected, avg, metadata={"slot": shutter_selected})
                        shutter_flash_text = "SAVED!"
                        shutter_flash_until = now + 3.0
                    shutter_selected = None
                    shutter_deadline = None
                    shutter_features = []
                    mode = "NORMAL"

            # Virtual cursor: midpoint of Thumb Tip (4) and Index Tip (8).
            cursor_active = False
            cursor_x, cursor_y = 0.5, 0.5
            cursor_clicking = False
            pinch_progress = 0.0
            pinch_pressed = False
            hovered_slot = None
            if mode in ("DOCK", "SHUTTER_SELECT", "SHUTTER_COUNTDOWN", "SHUTDOWN_COUNTDOWN"):
                # Support either/both hands: pick the first hand in pointer posture.
                hand = None
                for h in hands:
                    fs = h.get("finger_states") or [False] * 5
                    if not (fs[2] or fs[3] or fs[4]):
                        hand = h
                        break
                if hand is None and hands:
                    hand = hands[0]
                base_pointer = False
                pinch_ratio = 1.0
                if hand:
                    fs = hand.get("finger_states") or [False] * 5
                    base_pointer = not (fs[2] or fs[3] or fs[4])
                    lm = hand.get("landmarks_norm") or []
                    mir_px = [(frame.shape[1] - 1 - x, y) for (x, y) in hand.get("landmarks_px", [])]
                    if len(lm) > 8 and len(mir_px) > 8:
                        # --- Pinch ratio: |thumb tip - index tip| / palm size ---
                        pinch_ratio = pinch_ratio_from_pixels(mir_px)
                        pinch_progress = PinchClickDetector.progress(pinch_ratio)

                        # --- Cursor = midpoint of thumb tip (4) and index tip (8) ---
                        # The midpoint stays rock-steady while pinching.
                        mid = pinch_midpoint(lm)
                        if mid is None:
                            mid = (0.5, 0.5)
                        # Mirror X to match the mirrored display.
                        raw_x = 1.0 - mid[0]
                        raw_y = mid[1]
                        m = 0.12
                        rx = max(0.0, min(1.0, (raw_x - m) / (1 - 2 * m)))
                        ry = max(0.0, min(1.0, (raw_y - m) / (1 - 2 * m)))
                        if base_pointer:
                            # Freeze the cursor once a pre-pinch starts so the
                            # final pinch motion causes ZERO cursor drift.
                            if pinch_ratio < PINCH_PREPINCH_RATIO:
                                if dock_anchor is None:
                                    dock_anchor = (dock_cx, dock_cy)
                                dock_cx, dock_cy = dock_anchor
                            else:
                                dock_anchor = None
                                dock_cx = 0.35 * rx + 0.65 * dock_cx
                                dock_cy = 0.35 * ry + 0.65 * dock_cy
                    cursor_active = base_pointer
                    cursor_x, cursor_y = dock_cx, dock_cy
                    hovered_slot = _dock_hit_test(cursor_x, cursor_y)
                    event = pinch_det.update(pinch_ratio, base_pointer, now)
                    pinch_pressed = pinch_det.pressed
                    if event == "click":
                        click_until = now + 0.15
                cursor_clicking = now < click_until
            else:
                # Leaving the panels: clear stale pointer/anchor/tap state.
                dock_anchor = None
                pinch_det.reset()

            # air media detection
            if hands and (now - last_media) > 1.0:
                h0 = hands[0]
                lm = h0.get("landmarks_norm", [])
                if lm:
                    # fist detection
                    fingers = h0.get("finger_states", [])
                    if len(fingers) >= 5 and not any(fingers[1:]):
                        if fist_start is None:
                            fist_start = now
                        elif now - fist_start >= 0.6:
                            send_media_key(VK_PLAY_PAUSE)
                            last_media = now
                            fist_start = None
                    else:
                        fist_start = None
                    # swipe detection using index tip x history
                    if len(lm) > 8:
                        ix = lm[8][0]
                        index_x_history.append((now, ix))
                        index_x_history[:] = [p for p in index_x_history if now - p[0] < 0.4]
                        if len(index_x_history) >= 2:
                            dx = index_x_history[-1][1] - index_x_history[0][1]
                            if abs(dx) > 0.25:
                                if dx > 0:
                                    send_media_key(VK_NEXT)
                                else:
                                    send_media_key(VK_PREV)
                                last_media = now
                                index_x_history.clear()

            # build state payload
            ui_mode = "STANDBY"
            if mode == "NORMAL":
                ui_mode = "CONTROL" if control_mode_active else "STANDBY"
            elif mode == "DOCK":
                ui_mode = "DOCK"
            elif mode.startswith("SHUTTER"):
                ui_mode = "SHUTTER"
            elif mode == "SHUTDOWN_COUNTDOWN":
                ui_mode = "SHUTDOWN_COUNTDOWN"

            # hands payload
            hands_payload = []
            for h in hands:
                hands_payload.append({
                    "handedness": h.get("handedness"),
                    "landmarks": [{"x": lm[0], "y": lm[1], "z": lm[2]} for lm in h.get("landmarks_norm", [])],
                })

            # dock slots (fall back to the built-in defaults when the config
            # file is missing or malformed, so the dock is never empty).
            dock_slot_list = _load_dock_slots(CONFIG_DIR) or dock_slots_cfg.default_dock_slots()

            # Clear the transient "SAVED!" status once its window expires.
            if shutter_flash_text and now >= shutter_flash_until:
                shutter_flash_text = None

            # shutter countdown
            shutter_countdown = 0.0
            if mode == "SHUTTER_COUNTDOWN" and shutter_deadline is not None:
                shutter_countdown = max(0.0, shutter_deadline - now)

            # bindings
            bindings = {a: a in custom.gestures for a in SHUTTER_SLOTS.values()}

            state = {
                "mode": ui_mode,
                "volume": {"value": int(vol_state.get("value", 0)), "locked": not control_mode_active, "active_hand": bool(vol_state.get("active", False))},
                "brightness": {"value": int(bri_state.get("value", 0)), "locked": not control_mode_active, "active_hand": bool(bri_state.get("active", False))},
                "auto_lock_remaining": float(5.0 - (now - last_control_activity)) if control_mode_active else 0.0,
                "cursor": {
                    "active": cursor_active,
                    "x": float(cursor_x),
                    "y": float(cursor_y),
                    "clicking": cursor_clicking,
                    "hovered_slot": hovered_slot,
                    "pinch_progress": float(pinch_progress),
                    "pinch_pressed": bool(pinch_pressed),
                },
                "hands": hands_payload,
                "shutter": {
                    "active": mode.startswith("SHUTTER"),
                    "selected_slot": shutter_selected,
                    "countdown": float(shutter_countdown),
                    "status": shutter_flash_text or "",
                    "state": (
                        "COUNTDOWN" if mode == "SHUTTER_COUNTDOWN"
                        else ("SAVED" if shutter_flash_text else "SELECT")
                    ) if mode.startswith("SHUTTER") else "IDLE",
                    "bindings": bindings,
                },
                "shutdown": {
                    "active": bool(app_launcher.system_actions.shutdown_pending),
                    "remaining": float(app_launcher.system_actions.shutdown_remaining(now) or 0.0),
                    "dry_run": bool(app_launcher.system_actions.dry_run),
                },
                "dock_slots": dock_slot_list,
                "settings": {"language": language},
            }
            bridge.update_state(state)

            time.sleep(0.016)
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()
        if cap is not None:
            cap.release()
        tracker.close()
        bright.close()
        if electron_proc is not None:
            try:
                electron_proc.terminate()
            except Exception:
                pass
    return 0


def _load_dock_slots(config_dir):
    return dock_slots_cfg.load_dock_slots(os.path.join(config_dir, "dock_slots.json"))


def _save_dock_slots(config_dir, slots):
    dock_slots_cfg.save_dock_slots(slots, os.path.join(config_dir, "dock_slots.json"))


def _assign_dock_slot(index, path, icon, config_dir):
    slots = _load_dock_slots(config_dir)
    if slots is None:
        slots = dock_slots_cfg.default_dock_slots()
    dock_slots_cfg.assign_dock_slot(slots, index, path, icon)
    _save_dock_slots(config_dir, slots)


def _launch_dock_slot(index, config_dir):
    """Launch a dock slot WITHOUT blocking the camera/gesture loop."""
    slots = _load_dock_slots(config_dir) or dock_slots_cfg.default_dock_slots()
    if index < 0 or index >= len(slots):
        return "none"
    return dock_slots_cfg.launch_dock_slot(slots[index])


def _shutter_slot_from_cmd(cmd):
    """Extract the shutter binding slot from a UI command.

    The React Shutter Studio sends `slot`; older builds used `slot_name`.
    Both are accepted so the UI and backend never disagree again.
    Legacy numeric keys ("1".."5") are translated to binding names and only
    known bindings are accepted, so a rogue client cannot pollute
    `config/custom_gestures.json` with junk entries.
    """
    if not isinstance(cmd, dict):
        return None
    slot = cmd.get("slot") or cmd.get("slot_name")
    if not slot:
        return None
    slot = str(slot)
    slot = SHUTTER_SLOTS.get(slot, slot)
    if slot not in SHUTTER_SLOTS.values():
        return None
    return slot


def _load_settings(config_dir):
    path = os.path.join(config_dir, "settings.json")
    defaults = {"language": "en"}
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                defaults.update(data)
    except Exception:
        pass
    return defaults


def _save_settings(config_dir, settings):
    path = os.path.join(config_dir, "settings.json")
    os.makedirs(config_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)


def _dock_hit_test(cx, cy):
    scale = 1.0
    btn = 60
    for i in range(6):
        x = 346 + i * 106
        y = 37
        if x <= cx * 1280 <= x + btn and y <= cy * 720 <= y + btn:
            return i
    # close button
    if 610 <= cx * 1280 <= 610 + btn and 128 <= cy * 720 <= 128 + btn:
        return -1
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Hand Gesture System Assistant")
    parser.add_argument("--check", action="store_true", help="Initialize components, print status, exit.")
    parser.add_argument("--diagnose-cam", action="store_true", help="Test camera capture and print channel means.")
    parser.add_argument("--camera-test", action="store_true", help="Alias for --diagnose-cam.")
    parser.add_argument("--backend-only", action="store_true", help="Run Python backend only.")
    parser.add_argument("--dry-run-power", action="store_true", help="Do not actually shut down; test countdown only.")
    args = parser.parse_args()

    if args.check:
        return run_check()
    if args.diagnose_cam or args.camera_test:
        return run_diagnose_cam()
    return run_backend(dry_run_power=args.dry_run_power, backend_only=args.backend_only)


if __name__ == "__main__":
    sys.exit(main())
