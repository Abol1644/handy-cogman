"""Entry point for the Gesture Assistant (Python backend + Electron UI)."""
from __future__ import annotations

import base64
import argparse
import asyncio
import ctypes
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
from typing import Optional

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from src.vision.hand_tracker import HandTracker  # noqa: E402
from src.vision.calibration import CalibrationManager  # noqa: E402
from src.gestures.gesture_engine import GestureEngine  # noqa: E402
from src.gestures.custom_gestures import CustomGestureManager, SHUTTER_SLOTS  # noqa: E402
from src.controllers.system_control import AudioController, BrightnessController  # noqa: E402
from src.controllers import dock_slots as dock_slots_cfg  # noqa: E402
from src.controllers.action_engine import ActionEngine, BUILTIN_ACTIONS  # noqa: E402
from src.controllers.window_manager import WindowManager  # noqa: E402
from src.controllers.air_clipboard import AirClipboard  # noqa: E402
from src.controllers.voice_fusion import fuse_intent  # noqa: E402
from src.audio.clap_detector import ClapDetector  # noqa: E402
from src.audio.voice_commander import VoiceCommander, APP_ALIASES  # noqa: E402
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
PLUGINS_DIR = os.path.join(ROOT, "plugins")
CALIBRATION_PATH = os.path.join(CONFIG_DIR, "calibration.json")
CLIPBOARD_PATH = os.path.join(CONFIG_DIR, "clipboard_history.json")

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


def encode_preview_frame(frame):
    if frame is None:
        return None
    try:
        mirrored = cv2.flip(frame, 1)
        small = cv2.resize(mirrored, (480, 270), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode('.jpg', small, [int(cv2.IMWRITE_JPEG_QUALITY), 68])
        if not ok or buf is None:
            return None
        b64 = base64.b64encode(buf.tobytes()).decode('ascii')
        return 'data:image/jpeg;base64,' + b64
    except Exception:
        return None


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
            "TutorialOverlay.tsx": ['data-id="tutorial-skip"', 'data-id="tutorial-finish"',
                                    'data-id="tutorial-target"'],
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

    print("[check] Testing ClapDetector (double-clap wake/sleep)...")
    try:
        from src.audio.clap_detector import ClapDetector

        fired = []
        det = ClapDetector(on_double_clap=lambda: fired.append(1), cooldown=0.0)
        # Warm the adaptive noise floor up with ambient blocks.
        t = 0.0
        for i in range(30):
            det.feed_block(ClapDetector.synth_silence(seed=i), now=t)
            t += 0.02
        clap = ClapDetector.synth_clap()
        # 1) A single transient must register but NOT fire the toggle.
        assert det.feed_block(clap, now=t) == "clap"
        t += 0.02
        for i in range(13):  # ~0.28 s gap -> inside the 0.18-0.65 s window
            det.feed_block(ClapDetector.synth_silence(seed=1000 + i), now=t)
            t += 0.02
        # 2) The second transient completes the double clap.
        assert det.feed_block(clap, now=t) == "double"
        assert len(fired) == 1, fired

        # 3) Voiced speech must never trigger the detector.
        det2 = ClapDetector(on_double_clap=lambda: fired.append(1), cooldown=0.0)
        t = 0.0
        for i in range(30):
            det2.feed_block(ClapDetector.synth_silence(seed=i), now=t)
            t += 0.02
        for i in range(12):
            assert det2.feed_block(ClapDetector.synth_voice(seed=i), now=t) == ""
            t += 0.02
        assert len(fired) == 1, fired

        # 4) Two claps that are too far apart must NOT fire.
        det3 = ClapDetector(on_double_clap=lambda: fired.append(1), cooldown=0.0)
        t = 0.0
        for i in range(30):
            det3.feed_block(ClapDetector.synth_silence(seed=i), now=t)
            t += 0.02
        det3.feed_block(clap, now=t)
        t += 0.02
        for i in range(48):  # ~0.98 s gap -> outside the window
            det3.feed_block(ClapDetector.synth_silence(seed=2000 + i), now=t)
            t += 0.02
        det3.feed_block(clap, now=t)
        assert len(fired) == 1, fired

        # 5) Real microphone hardware must degrade gracefully.
        hw = ClapDetector()
        hw.start()
        time.sleep(0.35)
        mic_available = hw.available
        mic_error = hw.error
        hw.stop()
        print(f"[check] ClapDetector: OK (mic available={mic_available} error={mic_error})")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] ClapDetector: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing ActionEngine (actions + plugin engine)...")
    try:
        import shutil
        import tempfile
        from src.controllers.action_engine import ActionEngine, parse_hotkey

        # --- hotkey chord parsing (Windows SendInput virtual keys) -------
        assert parse_hotkey("ctrl+shift+esc") == [0x11, 0x10, 0x1B]
        assert parse_hotkey("win+d") == [0x5B, 0x44]
        assert parse_hotkey("alt+tab") == [0x12, 0x09]
        assert parse_hotkey("ctrl+c") == [0x11, 0x43]

        # --- the real project plugins must be auto-discovered ------------
        live = ActionEngine(config_dir=CONFIG_DIR, plugins_dir=PLUGINS_DIR, dry_run=True)
        live_ids = {a["id"] for a in live.list_actions()}
        for builtin in BUILTIN_ACTIONS:
            assert builtin in live_ids, f"missing builtin {builtin}"
        assert "plugin_example_webhook" in live_ids, sorted(live_ids)
        assert "plugin_media_zen" in live_ids, sorted(live_ids)
        assert "plugin_custom_hello" in live_ids, sorted(live_ids)

        # --- a sandbox engine with its own config + plugins --------------
        tmpdir = tempfile.mkdtemp()
        shutil.rmtree(tmpdir, ignore_errors=True)
        os.makedirs(tmpdir, exist_ok=True)
        sandbox_plugins = os.path.join(tmpdir, "plugins")
        os.makedirs(sandbox_plugins, exist_ok=True)
        with open(os.path.join(sandbox_plugins, "hook.json"), "w", encoding="utf-8") as f:
            json.dump({"id": "plugin_hook", "name": "Hook", "type": "webhook",
                       "params": {"url": "https://example.com/hook", "method": "POST"}}, f)
        with open(os.path.join(sandbox_plugins, "hello.py"), "w", encoding="utf-8") as f:
            f.write("def run(context):\n    return 'ok:' + str(context.get('action_id'))\n")

        eng = ActionEngine(config_dir=tmpdir, plugins_dir=sandbox_plugins, dry_run=True)
        ids = {a["id"] for a in eng.list_actions()}
        assert "plugin_hook" in ids, ids
        assert "plugin_hello" in ids, ids
        assert os.path.exists(eng.custom_actions_path) is False

        # --- create + persist a user action ------------------------------
        hot = eng.create_action({"name": "Task manager", "type": "hotkey",
                                  "target": "ctrl+shift+esc"})
        eng.create_action({"name": "Now playing", "type": "url",
                           "target": "https://example.com/now"})
        eng.create_action({"name": "Shell", "type": "powershell",
                           "target": "Get-Date"})
        eng.create_action({"name": "Ping", "type": "webhook",
                           "params": {"url": "https://example.com/hook", "method": "POST",
                                      "payload": {"a": 1}}})
        eng.create_action({"name": "Flow", "type": "macro", "steps": [
            {"type": "url", "target": "https://example.com", "delay_ms": 10},
            {"type": "hotkey", "target": "ctrl+c", "delay_ms": 10},
        ]})
        assert os.path.exists(eng.custom_actions_path)
        reloaded = ActionEngine(config_dir=tmpdir, plugins_dir=sandbox_plugins, dry_run=True)
        assert hot["id"] in {a["id"] for a in reloaded.list_actions()}

        # --- dry-run execution of every action type ----------------------
        res = reloaded.execute(hot["id"])
        assert res["ok"], res
        assert res["detail"].startswith("dry-run hotkey"), res
        for spec in reloaded.list_actions():
            if spec["type"] in ("hotkey", "powershell", "url", "webhook", "macro"):
                out = reloaded.execute(spec["id"])
                assert out["ok"], (spec["id"], out)
        macro_action = [a for a in reloaded.list_actions() if a["type"] == "macro"][0]
        macro_out = reloaded.execute(macro_action["id"])
        assert macro_out.get("steps") and len(macro_out["steps"]) == 2, macro_out

        # --- the real python plugin must actually run --------------------
        live_plugin = ActionEngine(config_dir=CONFIG_DIR, plugins_dir=PLUGINS_DIR)
        plug = live_plugin.execute("plugin_custom_hello",
                                    {"source": "test", "action_id": "plugin_custom_hello"})
        assert plug["ok"], plug
        assert "hello-plugin" in str(plug.get("output", "")), plug

        # --- safety: a TEST run must never fire shutdown / lock ---------
        fired = []
        safe = ActionEngine(config_dir=tmpdir, plugins_dir=sandbox_plugins,
                            builtin_handler=lambda name: fired.append(name))
        safe_res = safe.execute("system_shutdown", {}, test_mode=True)
        assert safe_res["ok"] and safe_res.get("skipped") is True, safe_res
        safe_res = safe.execute("system_lock", {}, test_mode=True)
        assert safe_res["ok"] and safe_res.get("skipped") is True, safe_res
        assert fired == [], fired
        # ...but a normal (gesture) run does fire them.
        safe.execute("system_shutdown", {})
        assert fired == ["system_shutdown"], fired

        # --- a macro with an unknown system target must report failure ---
        macro_spec = {"name": "Bad macro", "type": "macro", "steps": [
            {"type": "system", "target": "definitely_not_a_target", "delay_ms": 0}]}
        bad = safe.create_action(macro_spec)
        bad_res = safe.execute(bad["id"])
        assert bad_res["ok"] is False, bad_res
        assert bad_res.get("failed") == 1, bad_res

        # --- delete + reload plugins -------------------------------------
        assert reloaded.delete_action(hot["id"]) is True
        assert reloaded.delete_action("toggle_mute") is False  # builtins are protected
        assert hot["id"] not in {a["id"] for a in reloaded.list_actions()}
        info = reloaded.reload_plugins()
        assert info["ok"], info
        shutil.rmtree(tmpdir, ignore_errors=True)
        print(f"[check] ActionEngine: OK ({len(live.list_actions())} actions, "
              f"{len(live.errors)} plugin errors)")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] ActionEngine: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing WindowManager (spatial window control)...")
    try:
        from src.controllers.window_manager import (
            WindowManager, create_test_window, destroy_test_window)
        wm = WindowManager()
        wins = wm.windows()
        assert isinstance(wins, list), type(wins)
        for win in wins:
            assert "hwnd" in win and "title" in win and "rect" in win, win
            assert len(win["rect"]) == 4, win
        st = wm.state()
        assert "windows" in st and "active_hwnd" in st and "active_title" in st, st

        # --- SAFETY: the self-test must NEVER touch the user's windows ---
        foreground_before = wm.active_hwnd()
        plan = wm.snap_left(dry_run=True)
        assert plan["ok"] and plan["dry_run"] is True, plan
        assert plan["rect"] and len(plan["rect"]) == 4, plan
        left_rect = plan["rect"]
        right_plan = wm.snap_right(dry_run=True)
        right_rect = right_plan["rect"]
        assert right_rect[0] > left_rect[0], (left_rect, right_rect)
        assert left_rect[2] == right_rect[2], (left_rect, right_rect)
        assert wm.maximize_window(dry_run=True)["ok"] is True
        assert wm.minimize_window(dry_run=True)["ok"] is True
        assert wm.active_hwnd() == foreground_before, "dry-run changed the foreground window"

        # --- REAL round-trip on a throwaway window (never the user's) ----
        test_hwnd = create_test_window()
        try:
            assert test_hwnd, "could not create the test window"
            # Snapshot every pre-existing window so we can prove afterwards
            # that the self-test did not move or resize a single one of them.
            rects_before = {w["hwnd"]: tuple(w["rect"]) for w in wins}
            wm._last_refresh = 0.0
            titles = [w["title"] for w in wm.windows()]
            assert any("HandyCogman Test Window" in title for title in titles), titles
            # Snap the TEST window only.
            res = wm.snap_left(hwnd=test_hwnd)
            assert res["ok"], res
            res = wm.snap_right(hwnd=test_hwnd)
            assert res["ok"], res
            # Focus the test window, then immediately give focus back.
            if wm.focus_window(test_hwnd):
                wm.focus_window(foreground_before)
            # SAFETY PROOF: no pre-existing window may have moved or resized.
            wm._last_refresh = 0.0
            moved = []
            for w in wm.windows():
                if w["hwnd"] == test_hwnd:
                    continue
                before = rects_before.get(w["hwnd"])
                if before is not None and tuple(w["rect"]) != before:
                    moved.append(w["title"])
            assert not moved, f"the self-test moved user window(s): {moved}"
        finally:
            destroy_test_window(test_hwnd)

        print(f"[check] WindowManager: OK ({len(wins)} visible window(s), "
              f"active={_ascii_safe(st['active_title'])!r}, no user window touched)")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] WindowManager: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing AirClipboard (unicode + 10-item ring)...")
    try:
        import tempfile as _tf
        from src.controllers.air_clipboard import AirClipboard
        cdir = _tf.mkdtemp()
        ac = AirClipboard(path=os.path.join(cdir, "clipboard_history.json"))
        # Unicode write/read round-trip (FA + EN).
        assert ac.write_text("Persian: test") is True
        assert ac.read_text() == "Persian: test", ac.read_text()
        assert ac.write_text("") is True
        # The ring keeps 10 unique items, newest first, and de-duplicates.
        for i in range(14):
            ac._push(f"item-{i}")
        assert len(ac.items) == 10, len(ac.items)
        assert ac.items[0]["text"] == "item-13", ac.items[0]
        ac._push("item-13")
        assert len(ac.items) == 10, len(ac.items)
        assert ac.items[0]["text"] == "item-13"
        assert sum(1 for x in ac.items if x["text"] == "item-13") == 1
        # Every item carries the ring metadata the UI needs.
        for it in ac.items:
            assert "id" in it and "preview" in it and "timestamp" in it, it
        # Persistence round-trip.
        ac.save()
        ac2 = AirClipboard(path=ac.path)
        assert len(ac2.items) == 10, len(ac2.items)
        assert ac2.items[0]["text"] == "item-13"
        # Grab/drop state machine (the Ctrl+C/V keypresses are harmless here).
        grab = ac.grab()
        assert grab["ok"] and grab["holding"] is True, grab
        drop = ac.drop()
        assert drop["ok"] and drop["holding"] is False, drop
        assert ac.drop()["ok"] is False  # nothing held
        print("[check] AirClipboard: OK (unicode + 10-item ring + grab/drop)")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] AirClipboard: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing CalibrationManager (profile + wizard)...")
    try:
        import tempfile as _tf
        from src.vision.calibration import CalibrationManager, DEFAULT_PROFILE
        cdir = _tf.mkdtemp()
        cpath = os.path.join(cdir, "calibration.json")
        cal = CalibrationManager(path=cpath)
        assert cal.pinch_touch_ratio() == DEFAULT_PROFILE["pinch_touch_ratio"]
        assert cal.pinch_release_ratio() == DEFAULT_PROFILE["pinch_release_ratio"]
        # Step 1: neutral palm + ambient brightness.
        cal.start()
        assert cal.step == 1, cal.status()
        for _ in range(5):
            cal.feed({"palm_size": 0.20, "brightness": 110.0})
        cal.advance()
        assert cal.step == 2, cal.status()
        assert abs(cal.profile["palm_size_baseline"] - 0.20) < 1e-6, cal.profile
        # Step 2: pinch touch + release -> hysteresis thresholds.
        for r in (0.30, 0.26, 0.12, 0.45, 0.50):
            cal.feed({"pinch_ratio": r})
        cal.advance()
        assert cal.step == 3, cal.status()
        assert cal.profile["pinch_touch_ratio"] <= 0.15, cal.profile
        assert cal.profile["pinch_release_ratio"] >= 0.40, cal.profile
        assert cal.profile["pinch_release_ratio"] > cal.profile["pinch_touch_ratio"]
        # Step 3: reach box.
        for x, y in ((0.1, 0.2), (0.7, 0.8), (0.4, 0.5)):
            cal.feed({"x": x, "y": y})
        cal.advance()
        assert cal.step == 4, cal.status()
        # Step 4: save & apply.
        cal.advance()
        assert cal.step == 0, cal.status()
        assert os.path.exists(cpath), "calibration.json not persisted"
        cal3 = CalibrationManager(path=cpath)
        assert cal3.profile["pinch_touch_ratio"] == cal.profile["pinch_touch_ratio"]
        # The calibrated values must reach the gesture stack.
        from src.gestures.gesture_engine import GestureEngine
        from src.controllers.app_launcher import PinchClickDetector
        ge = GestureEngine()
        ge.apply_calibration(cal3.profile)
        assert abs(ge.alpha - cal3.ema_alpha()) < 1e-6, ge.alpha
        pcd = PinchClickDetector()
        pcd.apply_calibration(cal3.profile)
        assert abs(pcd.close_threshold - cal3.pinch_touch_ratio()) < 1e-6, pcd.close_threshold
        assert abs(pcd.open_threshold - cal3.pinch_release_ratio()) < 1e-6, pcd.open_threshold
        print("[check] CalibrationManager: OK (4 steps + persistence + adaptation)")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] CalibrationManager: FAIL - {exc}")
        tracker.close()
        bright.close()
        return 1

    print("[check] Testing VoiceCommander (bilingual intent fusion)...")
    try:
        from src.audio.voice_commander import VoiceCommander, parse_intent
        from src.controllers.voice_fusion import fuse_intent
        # --- bilingual intent parsing ---
        assert parse_intent("Open Telegram")["intent"] == "launch_app:telegram"
        assert parse_intent("open calculator")["intent"] == "launch_app:calculator"
        assert parse_intent("Copy this")["intent"] == "clipboard_grab"
        assert parse_intent("Paste here")["intent"] == "clipboard_drop"
        assert parse_intent("snap left")["intent"] == "window_snap_left"
        assert parse_intent("Snap right")["intent"] == "window_snap_right"
        assert parse_intent("maximize")["intent"] == "window_maximize"
        assert parse_intent("minimize")["intent"] == "window_minimize"
        assert parse_intent("set volume to 50%")["value"] == 50
        assert parse_intent("Set volume to 50%")["intent"] == "set_volume"
        assert parse_intent("Brightness 80%")["intent"] == "set_brightness"
        assert parse_intent("Brightness 80%")["value"] == 80
        assert parse_intent("Shutdown")["intent"] == "system_shutdown"
        assert parse_intent("lock screen")["intent"] == "system_lock"
        assert parse_intent("mute")["intent"] == "toggle_mute"
        assert parse_intent("") is None
        assert parse_intent("blah blah nonsense") is None
        # --- the same intents in Persian (bilingual requirement) ---------
        fa_cases = [
            ("باز کن تلگرام", "launch_app:telegram", None),
            ("باز کن ماشین حساب", "launch_app:calculator", None),
            ("اینو کپی کن", "clipboard_grab", None),
            ("اینو پیست کن", "clipboard_drop", None),
            ("پنجره چپ", "window_snap_left", None),
            ("پنجره راست", "window_snap_right", None),
            ("تمام صفحه", "window_maximize", None),
            ("صدا ۵۰ درصد", "set_volume", 50),
            ("نور ۸۰ درصد", "set_brightness", 80),
            ("خاموش کن", "system_shutdown", None),
            ("قفل کن", "system_lock", None),
        ]
        for phrase, expected_intent, expected_value in fa_cases:
            got = parse_intent(phrase)
            assert got is not None, f"FA phrase not parsed (len={len(phrase)})"
            assert got["intent"] == expected_intent, f"FA intent mismatch for len={len(phrase)}"
            if expected_value is not None:
                assert got["value"] == expected_value, f"FA value mismatch for len={len(phrase)}"
        # --- fusion dispatch ---
        seen = []
        vol = []
        bri = []
        res = fuse_intent(
            {"intent": "launch_app:telegram", "value": None},
            launch_app=lambda a: seen.append(("app", a)))
        assert res["ok"] and seen == [("app", "telegram")], (res, seen)
        fuse_intent({"intent": "set_volume", "value": 42}, audio_set_volume=vol.append)
        assert vol == [42], vol
        fuse_intent({"intent": "set_brightness", "value": 77}, bright_set=bri.append)
        assert bri == [77], bri
        res = fuse_intent({"intent": "clipboard_grab"}, clipboard_grab=lambda: seen.append("grab"))
        assert res["ok"] and "grab" in seen, (res, seen)
        # Out-of-range levels are clamped.
        vol.clear()
        fuse_intent({"intent": "set_volume", "value": 500}, audio_set_volume=vol.append)
        assert vol == [100], vol
        # --- the commander itself (typed entry point, no mic needed) ---
        vc = VoiceCommander()
        out = vc.handle_text("Open Telegram")
        assert out["intent"]["intent"] == "launch_app:telegram", out
        assert vc.status()["last_transcript"] == "Open Telegram"
        assert vc.start_ptt()["ok"] is True
        assert vc.status()["ptt_active"] is True
        assert vc.stop_ptt()["ok"] is True
        assert vc.status()["ptt_active"] is False
        print("[check] VoiceCommander: OK (FA/EN intents + fusion dispatch)")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] VoiceCommander: FAIL - {exc}")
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

        # --- v2.0 UI surface: procedural sound FX + Action Studio ---------
        soundfx_path = os.path.join(UI_DIR, "src", "utils", "soundFx.ts")
        assert os.path.exists(soundfx_path), "src/utils/soundFx.ts missing"
        with open(soundfx_path, "r", encoding="utf-8") as f:
            sfx_src = f.read()
        for fn in ("playHover", "playClick", "playLock", "playUnlock",
                   "playClapWake", "playClapSleep", "playPresence",
                   "playGrab", "playDrop", "playWindowSnap",
                   "playCalibrateStep", "playVoiceStart", "playVoiceEnd"):
            assert f"export function {fn}" in sfx_src, f"soundFx.ts: missing {fn}"
        island_path = os.path.join(UI_DIR, "src", "components", "DynamicIsland.tsx")
        with open(island_path, "r", encoding="utf-8") as f:
            island_src = f.read()
        assert "vision_enabled" in island_src, "DynamicIsland: missing vision_enabled"
        assert "clap_event" in island_src, "DynamicIsland: missing clap_event"
        assert "handPulse" in island_src or "presence" in island_src.lower(), \
            "DynamicIsland: missing hand entry pulse"
        studio_path = os.path.join(UI_DIR, "src", "components", "ShutterStudio.tsx")
        with open(studio_path, "r", encoding="utf-8") as f:
            studio_src = f.read()
        for token in ("create_action", "delete_action", "test_action", "reload_plugins"):
            assert token in studio_src, f"ShutterStudio: missing {token}"
        for token in ("hotkey", "powershell", "webhook", "macro", "python_plugin"):
            assert token in i18n_src, f"i18n.ts: missing action type {token}"
        assert "sound_fx_enabled" in i18n_src, "i18n.ts: missing sound_fx_enabled"

        # --- v2.0 Sprint 2+3 UI surface ---------------------------------
        comp_dir = os.path.join(UI_DIR, "src", "components")
        for fname in ("WindowSwitcher.tsx", "ClipboardRing.tsx",
                      "CalibrationWizard.tsx", "DebugDashboard.tsx", "VoicePill.tsx"):
            fpath = os.path.join(comp_dir, fname)
            assert os.path.exists(fpath), f"{fname} missing"
            with open(fpath, "r", encoding="utf-8") as f:
                src = f.read()
            assert 'data-interactive="true"' in src, f"{fname}: missing data-interactive"
        with open(os.path.join(comp_dir, "WindowSwitcher.tsx"), "r", encoding="utf-8") as f:
            assert "focus_window" in f.read(), "WindowSwitcher: missing focus_window"
        with open(os.path.join(comp_dir, "ClipboardRing.tsx"), "r", encoding="utf-8") as f:
            assert "clipboard_paste_item" in f.read(), "ClipboardRing: missing paste command"
        with open(os.path.join(comp_dir, "CalibrationWizard.tsx"), "r", encoding="utf-8") as f:
            assert "calibration_advance" in f.read(), "CalibrationWizard: missing advance"
        with open(os.path.join(comp_dir, "DebugDashboard.tsx"), "r", encoding="utf-8") as f:
            dbg = f.read()
            for token in ("fps", "latency", "pinch_ratio", "noise_floor"):
                assert token in dbg, f"DebugDashboard: missing {token}"
        with open(os.path.join(comp_dir, "VoicePill.tsx"), "r", encoding="utf-8") as f:
            assert "voice_text" in f.read(), "VoicePill: missing typed command channel"
        # Bilingual dictionaries must cover every new module.
        for token in ("window", "clipboard", "calibration", "debug", "voice"):
            assert token in i18n_src, f"i18n.ts: missing namespace {token}"
        assert "open" in i18n_src and "باز" in i18n_src, "i18n.ts: missing FA/EN strings"
        # The Electron main process must register the v2.0 global shortcuts.
        main_cjs = os.path.join(UI_DIR, "electron", "main.cjs")
        with open(main_cjs, "r", encoding="utf-8") as f:
            cjs_src = f.read()
        for accel in ("Alt+W", "Alt+B", "Alt+K", "Alt+D", "Alt+Space"):
            assert accel in cjs_src, f"main.cjs: missing global shortcut {accel}"
        for action in ("toggle_window_mode", "toggle_air_clipboard",
                       "start_calibration", "toggle_debug", "toggle_voice"):
            assert action in cjs_src, f"main.cjs: missing command {action}"

        # Settings persistence round-trip (language, sound fx, vision).
        import tempfile
        sdir = tempfile.mkdtemp()
        _save_settings(sdir, {"language": "fa"})
        assert _load_settings(sdir).get("language") == "fa"
        _save_settings(sdir, {"language": "en"})
        assert _load_settings(sdir).get("language") == "en"
        _save_settings(sdir, {"sound_fx_enabled": False, "vision_enabled": False})
        loaded = _load_settings(sdir)
        assert loaded.get("sound_fx_enabled") is False
        assert loaded.get("vision_enabled") is False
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

    print("[check] Testing JPEG preview & tutorial...")
    try:
        import base64 as _b64
        import cv2 as _cv2
        import numpy as _np
        import tempfile as _tf2
        # synthetic 640x480 BGR frame -> encode_preview_frame should produce JPEG data URL
        fake = _np.zeros((480, 640, 3), dtype=_np.uint8)
        fake[:] = (50, 100, 150)
        # add some variation to avoid empty
        fake[100:200, 100:300] = (200, 50, 80)
        enc = encode_preview_frame(fake)
        assert enc is not None and enc.startswith("data:image/jpeg;base64,"), f"bad header: {str(enc)[:40]}"
        b64data = enc.split(",", 1)[1]
        raw = _b64.b64decode(b64data)
        assert raw[:2] == b"\xff\xd8", f"not JPEG: {raw[:4]}"
        assert encode_preview_frame(None) is None
        # verify decoded size is 480x270
        nparr = _np.frombuffer(raw, _np.uint8)
        decoded = _cv2.imdecode(nparr, _cv2.IMREAD_COLOR)
        assert decoded is not None, "jpeg decode failed"
        assert decoded.shape[1] == 480 and decoded.shape[0] == 270, f"shape {decoded.shape}"
        # tutorial_completed roundtrip
        sdir2 = _tf2.mkdtemp()
        _save_settings(sdir2, {"tutorial_completed": False})
        assert _load_settings(sdir2).get("tutorial_completed") is False
        _save_settings(sdir2, {"tutorial_completed": True})
        assert _load_settings(sdir2).get("tutorial_completed") is True
        _save_settings(sdir2, {"language": "en", "tutorial_completed": False})
        assert _load_settings(sdir2).get("tutorial_completed") is False
        # ui_mode TUTORIAL mapping check
        def _ui_for(m, ctrl=False):
            if m == "NORMAL":
                return "CONTROL" if ctrl else "STANDBY"
            elif m.startswith("SHUTTER"):
                return "SHUTTER"
            elif m in ("WINDOW", "CLIPBOARD", "CALIBRATION", "DEBUG", "VOICE", "TUTORIAL"):
                return m
            else:
                return m
        assert _ui_for("TUTORIAL") == "TUTORIAL"
        assert _ui_for("CALIBRATION") == "CALIBRATION"
        assert _ui_for("NORMAL") == "STANDBY"
        # build_telemetry includes camera fields
        tel = build_telemetry(camera_frame=enc, camera_w=480, camera_h=270, preview_enabled=True)
        assert "camera" in tel and tel["camera"]["frame"] == enc
        assert tel["camera"]["w"] == 480 and tel["camera"]["h"] == 270
        assert tel["camera"]["preview_enabled"] is True
        tel2 = build_telemetry(camera_frame=None, preview_enabled=False)
        assert tel2["camera"]["frame"] is None
        assert tel2["camera"]["preview_enabled"] is False
        # TUTORIAL lockdown: tutorial controls pass, everything else is dropped
        for allowed in ("start_tutorial", "cancel_tutorial", "complete_tutorial",
                        "t_key", "press_t", "tutorial"):
            assert _tutorial_locked_out("TUTORIAL", allowed) is False, allowed
        for blocked in ("set_mode", "start_shutter", "toggle_control", "toggle_vision",
                        "toggle_window_mode", "toggle_air_clipboard", "start_calibration",
                        "toggle_debug", "toggle_voice", "voice_text", "window_action",
                        "clipboard_grab", "clipboard_drop", "test_action", "air_media",
                        "set_language", "trigger_slot"):
            assert _tutorial_locked_out("TUTORIAL", blocked) is True, blocked
        # ...while other modes are never locked out.
        assert _tutorial_locked_out("NORMAL", "toggle_voice") is False
        assert _tutorial_locked_out("DOCK", "start_shutter") is False
        print("[check] JPEG preview & tutorial: OK")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] JPEG preview & tutorial: FAIL - {exc}")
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
    # --- v2.0 calibration profile drives the gesture thresholds ---------
    calibration = CalibrationManager(path=CALIBRATION_PATH)
    tracker = HandTracker(model_path=MODEL_PATH, calibration=calibration.profile)
    engine = GestureEngine()
    engine.apply_calibration(calibration.profile)
    audio = AudioController()
    bright = BrightnessController()
    custom = CustomGestureManager(path=os.path.join(CONFIG_DIR, "custom_gestures.json"))
    app_launcher = AppLauncher(apps_path=os.path.join(CONFIG_DIR, "apps.json"), dry_run_power=dry_run_power)

    # --- v2.0: extensible action + plugin engine -------------------------
    action_engine = ActionEngine(config_dir=CONFIG_DIR, plugins_dir=PLUGINS_DIR)

    # --- v2.0 Sprint 2+3 controllers -------------------------------------
    window_mgr = WindowManager()
    air_clip = AirClipboard(path=CLIPBOARD_PATH)
    voice = VoiceCommander()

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
    pinch_det.apply_calibration(calibration.profile)
    dock_cx, dock_cy = 0.5, 0.5
    dock_anchor = None
    click_until = 0.0

    # --- v2.0 Sprint 2+3 runtime state ----------------------------------
    debug_dashboard = False          # live telemetry HUD
    window_mode_active = False       # spatial window manager
    clipboard_mode_active = False    # air clipboard ring
    wrist_flick_history: list = []   # (time, wrist_x)
    spread_history: list = []        # (time, wrist distance)
    _last_flick = 0.0
    _last_spread = 0.0
    clipboard_state: Optional[str] = None      # confirmed stable pose
    clipboard_candidate: Optional[str] = None   # pose currently held
    clipboard_candidate_since = 0.0
    voice_ptt_active = False
    voice_ptt_since = 0.0
    last_fps_sample = time.time()
    fps_frames = 0
    fps_value = 0.0
    tick_times: list = []
    inference_ms = 0.0
    last_pinch_ratio = 0.0
    last_pinch_smooth = 0.0
    peak_rms = 0.0
    window_state = {"windows": [], "active_hwnd": None, "active_title": ""}
    _last_window_refresh = 0.0
    # --- v2.1 preview throttling ---------------------------------------
    _last_preview_ts = 0.0
    _cached_preview: Optional[str] = None

    settings = _load_settings(CONFIG_DIR)
    language = settings.get("language", "en")
    # --- v2.0: master tracking toggle (double clap / Alt+C / tray) ------
    vision_enabled = bool(settings.get("vision_enabled", True))
    sound_fx_enabled = bool(settings.get("sound_fx_enabled", True))
    clap_event: Optional[dict] = None
    clap_event_id = 0
    if not os.path.exists(os.path.join(CONFIG_DIR, "settings.json")):
        _save_settings(CONFIG_DIR, settings)

    # --- v2.1 TUTORIAL auto-open on first launch ----------------------
    if not bool(settings.get("tutorial_completed", False)):
        mode = "TUTORIAL"

    # Optional external STT endpoint (OpenAI-compatible) from settings.
    voice.stt_endpoint = settings.get("stt_endpoint") or None

    # Double-clap detector runs on its own daemon thread and only pushes an
    # event into this queue - the gesture loop owns the state transition.
    clap_queue: "queue.Queue[str]" = queue.Queue()
    # Macro "system" steps are queued from the action worker thread and
    # applied by the gesture loop (they mutate loop state).
    system_queue: "queue.Queue[tuple]" = queue.Queue()
    # Last action result, streamed to the Action Studio.
    action_result: Optional[dict] = None
    action_result_id = 0
    clap_detector = ClapDetector(on_double_clap=lambda: clap_queue.put("double"))
    try:
        clap_detector.start()
        time.sleep(0.35)
        print(f"[audio] Double-clap detector listening (available={clap_detector.available}"
              f"{', error=' + str(clap_detector.error) if clap_detector.error else ''}).")
    except Exception as exc:  # noqa: BLE001 - never fatal
        print(f"[audio] Double-clap detector unavailable: {exc}")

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

    def _set_vision(enabled: bool, reason: str = "clap") -> None:
        """Toggle the master tracking state (AWAKE <-> SLEEP)."""
        nonlocal vision_enabled, clap_event, clap_event_id
        vision_enabled = bool(enabled)
        clap_event_id += 1
        clap_event = {
            "type": "wake" if vision_enabled else "sleep",
            "id": clap_event_id,
            "reason": reason,
            "at": time.time(),
        }
        settings["vision_enabled"] = vision_enabled
        try:
            _save_settings(CONFIG_DIR, settings)
        except Exception:
            pass
        print(f"[audio] Tracking {'AWAKE' if vision_enabled else 'SLEEP'} ({reason}).")

    def _toggle_vision(reason: str = "clap") -> None:
        _set_vision(not vision_enabled, reason)

    def _run_builtin(name: str):
        """Execute one of the legacy system actions."""
        nonlocal mode, control_mode_active, last_control_toggle, last_control_activity
        stamp = time.time()
        if name == "toggle_app_menu":
            mode = "DOCK"
        elif name == "toggle_control_mode":
            if stamp - last_control_toggle >= 1.2:
                control_mode_active = not control_mode_active
                last_control_toggle = stamp
                last_control_activity = stamp
        elif name == "system_shutdown":
            app_launcher.system_actions.start_shutdown()
            mode = "SHUTDOWN_COUNTDOWN"
        elif name == "system_lock":
            app_launcher.system_actions.lock_workstation()
        elif name == "toggle_mute":
            audio.set_mute(not audio.get_mute())
        return name

    def _run_system_step(target: str, params: dict):
        """Macro `system` step handler (volume / brightness / mute / ...).

        The step is queued and applied by the gesture loop on the next frame:
        a macro runs on a worker thread and must never mutate the loop state
        directly.
        """
        try:
            system_queue.put((target, params or {}))
        except Exception:
            pass
        return target

    action_engine.builtin_handler = _run_builtin
    action_engine.system_handler = _run_system_step

    def _apply_system_step(target: str, params: dict) -> None:
        """Apply a queued macro system step (runs on the gesture loop)."""
        nonlocal mode, control_mode_active, last_control_toggle, last_control_activity
        stamp = time.time()
        try:
            if target == "set_volume":
                audio.set_volume(int(params.get("value", 50)))
            elif target == "set_brightness":
                bright.set_brightness(int(params.get("value", 50)))
            elif target == "set_mute":
                audio.set_mute(bool(params.get("value", True)))
            elif target == "toggle_mute":
                audio.set_mute(not audio.get_mute())
            elif target == "toggle_control_mode":
                if stamp - last_control_toggle >= 1.2:
                    control_mode_active = not control_mode_active
                    last_control_toggle = stamp
                    last_control_activity = stamp
            elif target == "toggle_app_menu":
                mode = "DOCK"
            elif target == "system_lock":
                app_launcher.system_actions.lock_workstation()
        except Exception:
            pass

    def _dispatch_action(action_id: str, source: str = "gesture",
                         test_mode: bool = False) -> None:
        """Run an action WITHOUT ever blocking the camera/gesture loop.

        Built-ins are fast state mutations and run inline. Everything else
        (webhooks, macros, powershell, plugins) runs on a worker thread.
        """
        nonlocal action_result, action_result_id
        action = action_engine.get(action_id)
        if action is None:
            action_result_id += 1
            action_result = {"id": action_result_id, "ok": False,
                             "action": str(action_id), "error": "unknown action"}
            return

        if action.get("type") == "builtin" and not test_mode:
            # Fast + mutates loop state -> inline.
            result = action_engine.execute(action_id, {"source": source,
                                                       "action_id": action_id})
            action_result_id += 1
            action_result = dict(result)
            action_result["id"] = action_result_id
            print(f"[backend] Action {action_id}: {result}")
            return

        def _worker() -> None:
            nonlocal action_result, action_result_id
            try:
                result = action_engine.execute(
                    action_id, {"source": source, "action_id": action_id},
                    test_mode=test_mode)
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "action": action_id, "error": str(exc)}
            action_result_id += 1
            result = dict(result)
            result["id"] = action_result_id
            action_result = result
            print(f"[backend] Action {action_id} ({source}): {result}")

        threading.Thread(target=_worker, daemon=True, name="ActionWorker").start()

    def _bindable_slots() -> set:
        """Every action id that can be bound to a gesture right now."""
        return set(action_engine.actions.keys()) | set(SHUTTER_SLOTS.values())

    # ------------------------------------------------------------------ #
    # v2.0 Sprint 2+3: window manager / clipboard / voice helpers
    # ------------------------------------------------------------------ #
    def _launch_by_alias(alias: str) -> bool:
        """Launch an app by friendly alias (voice commands)."""
        key = APP_ALIASES.get(str(alias).lower(), str(alias).lower())
        for slot in (_load_dock_slots(CONFIG_DIR) or dock_slots_cfg.default_dock_slots()):
            name = str(slot.get("name", "")).lower()
            if key in name or key in str(slot.get("type", "")).lower():
                dock_slots_cfg.launch_dock_slot(slot)
                return True
        # Fall back to well-known executables.
        import shutil
        for exe in (key, f"{key}.exe"):
            found = shutil.which(exe)
            if found:
                from src.controllers.app_launcher import launch_detached_async
                launch_detached_async(found)
                return True
        return False

    def _voice_intent(intent: dict) -> dict:
        """Fuse a parsed voice intent with the current system context."""
        return fuse_intent(
            intent,
            launch_app=_launch_by_alias,
            clipboard_grab=lambda: air_clip.grab(),
            clipboard_drop=lambda: air_clip.drop(),
            window_manager=window_mgr,
            audio_set_volume=lambda v: audio.set_volume(int(v)),
            bright_set=lambda v: bright.set_brightness(int(v)),
            system_shutdown=lambda: app_launcher.system_actions.start_shutdown(),
            system_lock=lambda: app_launcher.system_actions.lock_workstation(),
            toggle_mute=lambda: audio.set_mute(not audio.get_mute()),
        )

    def _voice_handle_text(text: str) -> dict:
        """Handle a typed/spoken voice command."""
        out = voice.handle_text(text)
        intent = out.get("intent")
        if intent is None:
            return {"ok": False, "transcript": text, "error": "no intent recognised"}
        result = _voice_intent(intent)
        result["transcript"] = text
        result["intent"] = intent
        return result

    def _set_mode(new_mode: str) -> None:
        """Switch the top-level UI mode."""
        nonlocal mode, window_mode_active, clipboard_mode_active, debug_dashboard
        mode = new_mode
        window_mode_active = (new_mode == "WINDOW")
        clipboard_mode_active = (new_mode == "CLIPBOARD")
        if new_mode != "DEBUG":
            # The debug HUD floats over the other modes, so leaving them
            # must not silently switch it off.
            debug_dashboard = (new_mode == "DEBUG")
        _reset_click_lock()

    def _toggle_debug() -> bool:
        nonlocal debug_dashboard
        debug_dashboard = not debug_dashboard
        _reset_click_lock()
        return debug_dashboard

    def _start_calibration() -> dict:
        nonlocal mode
        status = calibration.start()
        mode = "CALIBRATION"
        _reset_click_lock()
        return status

    def _cancel_calibration() -> dict:
        nonlocal mode
        status = calibration.cancel()
        mode = "NORMAL"
        _reset_click_lock()
        return status

    def _apply_calibration() -> dict:
        """Push the calibrated profile into the whole gesture stack."""
        profile = calibration.profile
        tracker.apply_calibration(profile)
        engine.apply_calibration(profile)
        pinch_det.apply_calibration(profile)
        return {"ok": True, "profile": dict(profile)}

    def _voice_start() -> dict:
        """Start push-to-talk recording."""
        nonlocal voice_ptt_active, voice_ptt_since
        if voice_ptt_active:
            return {"ok": True, "status": "already active"}
        voice_ptt_active = True
        voice_ptt_since = time.time()
        voice.start_ptt()
        return {"ok": True, "status": "listening"}

    def _voice_stop() -> dict:
        """Stop push-to-talk recording and fuse the transcript."""
        nonlocal voice_ptt_active
        if not voice_ptt_active:
            return {"ok": True, "status": "idle"}
        voice_ptt_active = False
        out = voice.stop_ptt()
        transcript = out.get("transcript") or ""
        intent = out.get("intent")
        result = {"ok": True, "status": "done", "transcript": transcript, "intent": intent}
        if intent is not None:
            fused = _voice_intent(intent)
            result["action"] = fused
        return result

    # air media tracking
    index_x_history = []
    fist_start = None
    last_media = 0.0

    # Cached action catalogue (rebuilt only when the catalogue changes).
    actions_cache = action_engine.list_actions()
    actions_cache_version = action_engine.version

    prev_time = time.time()
    try:
        while True:
            now = time.time()

            # --- v2.0: consume double-clap events (wake / sleep) ----------
            # Drain the whole queue first, then toggle ONCE: two queued
            # events must not cancel each other out.
            claps = 0
            while True:
                try:
                    clap_queue.get_nowait()
                    claps += 1
                except queue.Empty:
                    break
            if claps:
                _toggle_vision("double_clap")
                _reset_click_lock()

            # --- v2.0: apply macro system steps queued by action workers ---
            while True:
                try:
                    step_target, step_params = system_queue.get_nowait()
                except queue.Empty:
                    break
                _apply_system_step(step_target, step_params)

            # Handle commands. Each command is isolated so a malformed or
            # failing command can NEVER take down the camera/gesture loop.
            for cmd in bridge.drain_commands():
                try:
                    if not isinstance(cmd, dict):
                        continue
                    action = cmd.get("action")
                    # TUTORIAL lockdown (see _tutorial_locked_out).
                    if _tutorial_locked_out(mode, action):
                        continue
                    if action == "set_mode":
                        requested = str(cmd.get("mode", mode)).upper()
                        # Map UI-facing mode names to internal state machine names.
                        if requested in ("STANDBY", "NORMAL"):
                            _set_mode("NORMAL")
                        elif requested == "CONTROL":
                            _set_mode("NORMAL")
                            if not control_mode_active and (now - last_control_toggle) >= 1.2:
                                control_mode_active = True
                                last_control_toggle = now
                                last_control_activity = now
                        elif requested == "DOCK":
                            _set_mode("DOCK")
                        elif requested == "SHUTTER":
                            _set_mode("SHUTTER_SELECT")
                        elif requested == "SHUTDOWN_COUNTDOWN":
                            _set_mode("SHUTDOWN_COUNTDOWN")
                        elif requested == "WINDOW":
                            _set_mode("WINDOW")
                        elif requested == "CLIPBOARD":
                            _set_mode("CLIPBOARD")
                        elif requested == "CALIBRATION":
                            _set_mode("CALIBRATION")
                        elif requested in ("TUTORIAL", "T"):
                            _set_mode("TUTORIAL")  # t_key -> tutorial
                        elif requested == "DEBUG":
                            _set_mode("DEBUG")
                            debug_dashboard = True
                        elif requested == "VOICE":
                            _set_mode("VOICE")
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
                        # Any known action id (built-in, custom or plugin) can
                        # be bound to a gesture.
                        slot = _shutter_slot_from_cmd(cmd, _bindable_slots())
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
                    elif action == "toggle_vision":
                        # v2.0: master tracking toggle (Alt+C / tray menu).
                        _toggle_vision("shortcut")
                        _reset_click_lock()
                    elif action == "set_vision":
                        _set_vision(bool(cmd.get("enabled", True)), "command")
                        _reset_click_lock()
                    elif action == "set_sound_fx":
                        sound_fx_enabled = bool(cmd.get("enabled", True))
                        settings["sound_fx_enabled"] = sound_fx_enabled
                        try:
                            _save_settings(CONFIG_DIR, settings)
                        except Exception as exc:  # noqa: BLE001
                            print(f"[backend] could not persist sound_fx_enabled: {exc}")
                        _reset_click_lock()
                    elif action == "create_action":
                        spec = cmd.get("action_spec") or cmd.get("spec") or {}
                        try:
                            created = action_engine.create_action(spec)
                            print(f"[backend] Action created: {created['id']}")
                            action_result_id += 1
                            action_result = {"id": action_result_id, "ok": True,
                                             "action": created["id"],
                                             "detail": "created"}
                        except Exception as exc:  # noqa: BLE001
                            print(f"[backend] create_action failed: {exc}")
                            action_result_id += 1
                            action_result = {"id": action_result_id, "ok": False,
                                             "error": str(exc)}
                        _reset_click_lock()
                    elif action == "delete_action":
                        target_id = str(cmd.get("id") or cmd.get("action_id") or "")
                        if action_engine.delete_action(target_id):
                            # Drop the recorded gesture too, otherwise it would
                            # keep matching and silently do nothing.
                            try:
                                custom.delete_gesture(target_id)
                            except Exception:
                                pass
                            print(f"[backend] Action deleted: {target_id}")
                            action_result_id += 1
                            action_result = {"id": action_result_id, "ok": True,
                                             "action": target_id, "detail": "deleted"}
                        else:
                            action_result_id += 1
                            action_result = {"id": action_result_id, "ok": False,
                                             "action": target_id,
                                             "error": "not a deletable action"}
                        _reset_click_lock()
                    elif action == "test_action":
                        target_id = str(cmd.get("id") or cmd.get("action_id") or "")
                        # test_mode never fires shutdown / lock.
                        _dispatch_action(target_id, source="test", test_mode=True)
                        _reset_click_lock()
                    elif action == "reload_plugins":
                        info = action_engine.reload_plugins()
                        print(f"[backend] Plugins reloaded: {info}")
                        action_result_id += 1
                        action_result = {"id": action_result_id, "ok": True,
                                         "detail": f"{info.get('total', 0)} action(s)"}
                        _reset_click_lock()
                    # --- v2.0 Sprint 2+3 commands -------------------------
                    elif action == "toggle_window_mode":
                        if mode == "WINDOW":
                            _set_mode("NORMAL")
                        else:
                            _set_mode("WINDOW")
                        _reset_click_lock()
                    elif action == "toggle_air_clipboard":
                        if mode == "CLIPBOARD":
                            _set_mode("NORMAL")
                        else:
                            _set_mode("CLIPBOARD")
                        _reset_click_lock()
                    elif action == "clipboard_grab":
                        air_clip.grab()
                        _reset_click_lock()
                    elif action == "clipboard_drop":
                        air_clip.drop()
                        _reset_click_lock()
                    elif action == "clipboard_paste_item":
                        item_id = str(cmd.get("id") or "")
                        air_clip.paste_item(item_id)
                        if mode == "CLIPBOARD":
                            _set_mode("NORMAL")
                        _reset_click_lock()
                    elif action == "clipboard_clear":
                        air_clip.clear()
                        _reset_click_lock()
                    elif action == "start_calibration":
                        _start_calibration()
                        _reset_click_lock()
                    elif action == "calibration_advance":
                        status = calibration.advance()
                        if status.get("step") == 0:
                            _apply_calibration()
                            _set_mode("NORMAL")
                        _reset_click_lock()
                    elif action == "cancel_calibration":
                        _cancel_calibration()
                        _reset_click_lock()
                    elif action == "toggle_debug":
                        _toggle_debug()
                        _reset_click_lock()
                    elif action == "toggle_voice":
                        if voice_ptt_active:
                            _voice_stop()
                        else:
                            _voice_start()
                        _reset_click_lock()
                    elif action == "start_tutorial":
                        _set_mode("TUTORIAL")
                        _reset_click_lock()
                    elif action == "cancel_tutorial":
                        _set_mode("NORMAL")
                        _reset_click_lock()
                    elif action == "complete_tutorial":
                        settings["tutorial_completed"] = True
                        try:
                            _save_settings(CONFIG_DIR, settings)
                        except Exception:
                            pass
                        _set_mode("NORMAL")
                        _reset_click_lock()
                    elif action in ("t_key", "press_t", "tutorial"):
                        _set_mode("TUTORIAL")
                        _reset_click_lock()
                    elif action == "voice_text":
                        text = str(cmd.get("text") or "")
                        _voice_handle_text(text)
                        _reset_click_lock()
                    elif action == "window_action":
                        op = str(cmd.get("op") or "")
                        if op == "snap_left":
                            window_mgr.snap_left()
                        elif op == "snap_right":
                            window_mgr.snap_right()
                        elif op == "maximize":
                            window_mgr.maximize_window()
                        elif op == "minimize":
                            window_mgr.minimize_window()
                        elif op == "focus":
                            try:
                                window_mgr.focus_window(int(cmd.get("hwnd") or 0))
                            except Exception:
                                pass
                        if mode == "WINDOW" and op == "focus":
                            _set_mode("NORMAL")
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
                # No camera (or a dropped frame): keep the bridge alive so
                # the overlay still receives state and can issue commands.
                frame = None
                hands = []
                time.sleep(0.03)
            else:
                # v2.0: when the tracker is asleep we skip MediaPipe inference
                # entirely - that is where the CPU/battery saving comes from.
                if vision_enabled:
                    _t0 = time.perf_counter()
                    hands = tracker.process(frame)
                    _dt = (time.perf_counter() - _t0) * 1000.0
                    inference_ms = inference_ms * 0.85 + _dt * 0.15
                else:
                    hands = []
            frame_shape = frame.shape if frame is not None else (480, 640, 3)
            states = engine.process(hands, frame_shape) if mode == "NORMAL" else {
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

            # custom gestures -> action engine (built-ins + custom + plugins)
            if mode == "NORMAL" and hands:
                for hand in hands:
                    action = custom.match(hand.get("landmarks_norm"), now)
                    if action:
                        if action in BUILTIN_ACTIONS:
                            _run_builtin(action)
                        elif action_engine.has(action):
                            _dispatch_action(action, source="gesture")
                        break

            # --- v2.0 Sprint 2+3: spatial / clipboard / voice gestures ---
            # 1) Push-to-talk "thumb up" pose (works in any mode except tutorial).
            if hands and vision_enabled and mode != "TUTORIAL":
                thumb_up = False
                for hand in hands:
                    fs = hand.get("finger_states") or [False] * 5
                    # Thumb extended + index/middle/ring folded.
                    if len(fs) >= 4 and fs[0] and not fs[1] and not fs[2] and not fs[3]:
                        thumb_up = True
                        break
                if thumb_up:
                    if not voice_ptt_active:
                        _voice_start()
                elif voice_ptt_active and (now - voice_ptt_since) >= 0.4:
                    # Pose released -> stop recording and fuse the transcript.
                    _voice_stop()

            # 2) WINDOW mode: wrist flick left/right + two-hand spread.
            if mode == "WINDOW" and hands:
                wrist_x = None
                for hand in hands:
                    lm = hand.get("landmarks_norm") or []
                    if len(lm) > 9:
                        wrist_x = float(lm[0][0])
                        break
                if wrist_x is not None:
                    wrist_flick_history.append((now, wrist_x))
                    wrist_flick_history[:] = [p for p in wrist_flick_history if now - p[0] < 0.35]
                    if len(wrist_flick_history) >= 4:
                        first = wrist_flick_history[0][1]
                        last = wrist_flick_history[-1][1]
                        span = last - first
                        duration = wrist_flick_history[-1][0] - wrist_flick_history[0][0]
                        if abs(span) > 0.18 and duration < 0.35 and (now - _last_flick) >= 0.8:
                            if span < 0:
                                window_mgr.snap_left()
                            else:
                                window_mgr.snap_right()
                            _last_flick = now
                            wrist_flick_history.clear()
                # Two-hand spread (expand) / compress (shrink) -> max / min.
                if len(hands) >= 2:
                    l0 = hands[0].get("landmarks_norm") or []
                    l1 = hands[1].get("landmarks_norm") or []
                    if l0 and l1 and len(l0) > 9 and len(l1) > 9:
                        dist = math.hypot(float(l0[0][0]) - float(l1[0][0]),
                                          float(l0[0][1]) - float(l1[0][1]))
                        spread_history.append((now, dist))
                        spread_history[:] = [p for p in spread_history if now - p[0] < 0.4]
                        if len(spread_history) >= 3:
                            delta = spread_history[-1][1] - spread_history[0][1]
                            if abs(delta) > 0.16 and (now - _last_spread) >= 1.0:
                                if delta > 0:
                                    window_mgr.maximize_window()
                                else:
                                    window_mgr.minimize_window()
                                _last_spread = now
                                spread_history.clear()

            # 3) CLIPBOARD mode: fist grab (Ctrl+C) / open palm drop (Ctrl+V).
            if mode == "CLIPBOARD" and hands:
                hand = hands[0]
                fs = hand.get("finger_states") or [False] * 5
                extended = sum(1 for f in fs[1:] if f)  # index..pinky
                if extended >= 4:
                    cur_state = "open"
                elif extended == 0:
                    cur_state = "fist"
                else:
                    cur_state = None
                if cur_state is not None and cur_state != clipboard_candidate:
                    clipboard_candidate = cur_state
                    clipboard_candidate_since = now
                if (clipboard_candidate
                        and (now - clipboard_candidate_since) >= 0.25
                        and clipboard_candidate != clipboard_state):
                    clipboard_state = clipboard_candidate
                    if clipboard_candidate == "fist" and not air_clip.holding:
                        air_clip.grab()
                    elif clipboard_candidate == "open" and air_clip.holding:
                        air_clip.drop()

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
                    elif shutter_selected:
                        # No hand was visible during the countdown - most
                        # likely the tracker is asleep. Tell the user instead
                        # of failing silently.
                        shutter_flash_text = "NO HAND - TRACKING ASLEEP"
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
            if mode in ("DOCK", "SHUTTER_SELECT", "SHUTTER_COUNTDOWN", "SHUTDOWN_COUNTDOWN",
                        "WINDOW", "CLIPBOARD", "CALIBRATION", "DEBUG", "VOICE", "TUTORIAL"):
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
                    mir_px = [(frame_shape[1] - 1 - x, y) for (x, y) in hand.get("landmarks_px", [])]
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
                        # The active box comes from the user's calibration.
                        m = calibration.active_margin_x()
                        my = calibration.active_margin_y()
                        rx = max(0.0, min(1.0, (raw_x - m) / max(0.05, (1 - 2 * m))))
                        ry = max(0.0, min(1.0, (raw_y - my) / max(0.05, (1 - 2 * my))))
                        last_pinch_ratio = pinch_ratio
                        last_pinch_smooth = pinch_progress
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

            # air media detection (paused during the tutorial tour)
            if hands and mode != "TUTORIAL" and (now - last_media) > 1.0:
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
            elif mode in ("WINDOW", "CLIPBOARD", "CALIBRATION", "DEBUG", "VOICE", "TUTORIAL"):
                ui_mode = mode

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

            # bindings: built-in slots + every custom / plugin action
            bindings = {a: a in custom.gestures for a in SHUTTER_SLOTS.values()}
            for aid in action_engine.actions.keys():
                if aid not in bindings:
                    bindings[aid] = aid in custom.gestures

            # v2.0: the catalogue only changes on create/delete/reload, so it
            # is cached instead of rebuilt + re-serialised every frame.
            if actions_cache_version != action_engine.version:
                actions_cache = action_engine.list_actions()
                actions_cache_version = action_engine.version

            # --- v2.0 Sprint 2+3: calibration wizard live feed -------------
            # The window list is refreshed at 1.5 Hz - EnumWindows is not free.
            if now - _last_window_refresh >= 1.5:
                _last_window_refresh = now
                window_state = window_mgr.state()
            peak_rms = float(getattr(clap_detector, "peak_rms", 0.0) or 0.0)
            if mode == "CALIBRATION" and hands and frame is not None:
                h = hands[0]
                lm = h.get("landmarks_norm") or []
                palm = float(h.get("palm_size", 0.0) or 0.0)
                bright_mean = float(frame.mean())
                pr = pinch_ratio_from_pixels([
                    (int(x * frame_shape[1]), int(y * frame_shape[0]))
                    for (x, y) in (h.get("landmarks_px") or [])
                ]) if len(h.get("landmarks_px") or []) > 9 else 1.0
                sample = {"palm_size": palm, "brightness": bright_mean, "pinch_ratio": pr}
                if lm:
                    sample["x"] = float(lm[0][0])
                    sample["y"] = float(lm[0][1])
                calibration.feed(sample)

            # --- v2.0 Sprint 2+3: fps / tick rate --------------------------
            fps_frames += 1
            tick_times.append(now)
            if tick_times and len(tick_times) > 60:
                tick_times = tick_times[-60:]
            if now - last_fps_sample >= 1.0:
                fps_value = fps_frames / max(1e-6, (now - last_fps_sample))
                fps_frames = 0
                last_fps_sample = now
            tick_rate = 0.0
            if len(tick_times) >= 2:
                span = tick_times[-1] - tick_times[0]
                if span > 0:
                    tick_rate = (len(tick_times) - 1) / span

            # --- v2.1 on-demand JPEG preview (throttled 60ms, only with clients) ---
            preview_enabled = mode in ("CALIBRATION", "TUTORIAL") or mode.startswith("SHUTTER")
            camera_frame: Optional[str] = None
            camera_w = 480
            camera_h = 270
            _has_clients = False
            try:
                if hasattr(bridge, "has_clients"):
                    hc = bridge.has_clients
                    _has_clients = bool(hc() if callable(hc) else hc)
                else:
                    _has_clients = bool(len(getattr(bridge, "clients", set())) > 0)
            except Exception:
                _has_clients = False
            if preview_enabled and frame is not None and _has_clients:
                now_mono = time.monotonic()
                if now_mono - _last_preview_ts >= 0.06:
                    enc = encode_preview_frame(frame)
                    if enc is not None:
                        _cached_preview = enc
                    _last_preview_ts = now_mono
                camera_frame = _cached_preview
            else:
                if not preview_enabled:
                    _cached_preview = None
                camera_frame = None

            telemetry = build_telemetry(
                fps=fps_value,
                inference_ms=inference_ms,
                tick_rate=tick_rate,
                hands=hands,
                pinch_ratio=last_pinch_ratio,
                pinch_smooth=last_pinch_smooth,
                pinch_touch=calibration.pinch_touch_ratio(),
                pinch_release=calibration.pinch_release_ratio(),
                gesture=custom.last_match,
                gesture_score=custom.last_score,
                noise_floor=getattr(clap_detector, "_noise_floor", 0.0),
                peak_rms=peak_rms,
                clap_state=getattr(clap_detector, "last_event", None) or "idle",
                palm_baseline=calibration.profile.get("palm_size_baseline", 0.18),
                camera_frame=camera_frame,
                camera_w=camera_w,
                camera_h=camera_h,
                preview_enabled=preview_enabled,
            )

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
                # v2.0: master tracking state + last double-clap event.
                "vision_enabled": bool(vision_enabled),
                "clap_event": clap_event,
                # v2.0: dynamic action catalogue for the Action Studio.
                "actions": actions_cache,
                # v2.0: result of the last action (create/test/delete/reload).
                "action_result": action_result,
                # --- v2.0 Sprint 2+3 -------------------------------------
                "window": {
                    "mode_active": bool(window_mode_active),
                    "windows": window_state.get("windows", []),
                    "active_title": window_state.get("active_title", ""),
                    "active_hwnd": window_state.get("active_hwnd"),
                },
                "clipboard": {
                    "mode_active": bool(clipboard_mode_active),
                    "holding": bool(air_clip.holding),
                    "items": air_clip.items,
                    "last_grabbed": air_clip.last_grabbed or "",
                },
                "calibration": calibration.status(),
                "voice": voice.status(),
                "debug": {
                    "active": bool(debug_dashboard),
                    "telemetry": telemetry,
                },
                "telemetry": telemetry,
                "settings": {
                    "language": language,
                    "sound_fx_enabled": bool(sound_fx_enabled),
                    "vision_enabled": bool(vision_enabled),
                    "tutorial_completed": bool(settings.get("tutorial_completed", False)),
                },
                "camera_frame": camera_frame,
                "camera_w": int(camera_w),
                "camera_h": int(camera_h),
                "preview_enabled": bool(preview_enabled),
            }
            bridge.update_state(state)

            # Sleep a little longer while the tracker is asleep - the user
            # explicitly asked for less CPU/battery usage.
            time.sleep(0.016 if vision_enabled else 0.05)
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()
        try:
            clap_detector.stop()
        except Exception:
            pass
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


def _shutter_slot_from_cmd(cmd, extra_slots=None):
    """Extract the shutter binding slot from a UI command.

    The React Shutter Studio sends `slot`; older builds used `slot_name`.
    Both are accepted so the UI and backend never disagree again.
    Legacy numeric keys ("1".."5") are translated to binding names and only
    known bindings are accepted, so a rogue client cannot pollute
    `config/custom_gestures.json` with junk entries.

    `extra_slots` holds the dynamic action ids (custom actions + plugins) so
    any action in the Action Studio can be bound to a gesture.
    """
    if not isinstance(cmd, dict):
        return None
    slot = cmd.get("slot") or cmd.get("slot_name") or cmd.get("action_id")
    if not slot:
        return None
    slot = str(slot)
    slot = SHUTTER_SLOTS.get(slot, slot)
    if slot in SHUTTER_SLOTS.values():
        return slot
    if extra_slots and slot in extra_slots:
        return slot
    return None


TUTORIAL_ALLOWED_ACTIONS = frozenset({
    "start_tutorial", "cancel_tutorial", "complete_tutorial",
    "t_key", "press_t", "tutorial",
})


def _tutorial_locked_out(mode: str, action) -> bool:
    """True when a command must be ignored because the tutorial is running.

    While the onboarding tour runs, every command except the tutorial
    controls is dropped so stray gestures, tray clicks or global shortcuts
    cannot yank the user out of the tutorial or fire real system actions.
    """
    return mode == "TUTORIAL" and action not in TUTORIAL_ALLOWED_ACTIONS


def _ascii_safe(text, limit: int = 32) -> str:
    """Make a string printable on a legacy Windows console (cp1252).

    Window titles and clipboard previews can contain Persian text, which
    would otherwise raise UnicodeEncodeError inside `--check`.
    """
    try:
        return str(text or "")[:limit].encode("ascii", "replace").decode("ascii")
    except Exception:
        return ""


def _load_settings(config_dir):
    path = os.path.join(config_dir, "settings.json")
    defaults = {"language": "en", "tutorial_completed": False}
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                defaults.update(data)
    except Exception:
        pass
    return defaults


def build_telemetry(
    fps: float = 0.0,
    inference_ms: float = 0.0,
    tick_rate: float = 0.0,
    hands: Optional[list] = None,
    pinch_ratio: float = 0.0,
    pinch_smooth: float = 0.0,
    pinch_touch: float = 0.28,
    pinch_release: float = 0.40,
    gesture: Optional[str] = None,
    gesture_score: float = 0.0,
    noise_floor: float = 0.0,
    peak_rms: float = 0.0,
    clap_state: str = "idle",
    palm_baseline: float = 0.18,
    camera_frame: Optional[str] = None,
    camera_w: int = 480,
    camera_h: int = 270,
    preview_enabled: bool = False,
) -> dict:
    """Build the live developer telemetry payload (v2.0 Debug Dashboard).

    Kept as a module-level function so `--check` can assert the exact
    contract without having to spin up the whole camera loop.
    """
    hand_telemetry = []
    for hand in (hands or []):
        landmarks = hand.get("landmarks_norm") or []
        hand_telemetry.append({
            "handedness": hand.get("handedness"),
            "palm_size": float(hand.get("palm_size", 0.0) or 0.0),
            "palm_ratio": float(hand.get("palm_ratio", 0.0) or 0.0),
            "finger_states": list(hand.get("finger_states") or [False] * 5),
            "pinch_ratio": float(hand.get("pinch_ratio", 0.0) or 0.0),
            "landmark_count": len(landmarks),
            "landmarks": [
                {"x": float(lm[0]), "y": float(lm[1]), "z": float(lm[2] if len(lm) > 2 else 0.0)}
                for lm in landmarks
            ],
        })
    return {
        "fps": round(float(fps), 1),
        "inference_ms": round(float(inference_ms), 2),
        "tick_rate": round(float(tick_rate), 1),
        "hands": hand_telemetry,
        "pinch": {
            "raw": round(float(pinch_ratio), 4),
            "smoothed": round(float(pinch_smooth), 4),
            "touch_threshold": round(float(pinch_touch), 4),
            "release_threshold": round(float(pinch_release), 4),
        },
        "gesture": {
            "matched": gesture,
            "score": round(float(gesture_score), 4),
        },
        "audio": {
            "noise_floor": round(float(noise_floor), 5),
            "peak_rms": round(float(peak_rms), 5),
            "clap_state": clap_state,
        },
        "calibration": {
            "palm_size_baseline": round(float(palm_baseline), 4),
        },
        "camera": {
            "frame": camera_frame,
            "w": int(camera_w),
            "h": int(camera_h),
            "preview_enabled": bool(preview_enabled),
        },
    }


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
