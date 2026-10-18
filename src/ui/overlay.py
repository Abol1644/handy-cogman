"""PySide6 transparent desktop overlay for the Gesture Assistant."""
from __future__ import annotations

import json
import os
import sys
import time
from typing import Optional

import cv2
import numpy as np

from PySide6.QtCore import Qt, Signal, Slot, QThread, QRect, QPoint, QSize, QTimer
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QFont, QIcon, QPixmap, QImage, QCursor, QPolygon,
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QSystemTrayIcon, QMenu, QFileDialog, QVBoxLayout,
)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.vision.hand_tracker import HandTracker
from src.gestures.gesture_engine import GestureEngine
from src.gestures.custom_gestures import CustomGestureManager, SHUTTER_SLOTS
from src.controllers.system_control import AudioController, BrightnessController
from src.controllers.app_launcher import AppLauncher, IndexTapDetector
from src.ui.hud import HUD


DOCK_SLOTS_PATH = os.path.join(ROOT, "config", "dock_slots.json")
SVG_PATH = os.path.join(ROOT, "ui", "Screen.svg")
if not os.path.exists(SVG_PATH):
    # case-insensitive fallback
    for root, _, files in os.walk(os.path.join(ROOT, "ui")):
        for f in files:
            if f.lower() == "screen.svg":
                SVG_PATH = os.path.join(root, f)


def _default_dock_slots():
    return [
        {"id": "telegram", "type": "telegram", "name": "Telegram", "path": None},
        {"id": "ai", "type": "url", "name": "Gemini", "path": "https://gemini.google.com"},
        {"id": None, "type": "app", "name": None, "path": None},
        {"id": None, "type": "app", "name": None, "path": None},
        {"id": None, "type": "app", "name": None, "path": None},
        {"id": "settings", "type": "settings", "name": "Settings", "path": None},
    ]


def load_dock_slots():
    try:
        if os.path.exists(DOCK_SLOTS_PATH):
            with open(DOCK_SLOTS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and len(data) == 6:
                return data
    except Exception:
        pass
    slots = _default_dock_slots()
    save_dock_slots(slots)
    return slots


def save_dock_slots(slots):
    os.makedirs(os.path.dirname(DOCK_SLOTS_PATH), exist_ok=True)
    with open(DOCK_SLOTS_PATH, "w", encoding="utf-8") as f:
        json.dump(slots, f, indent=2)


def _detect_telegram():
    candidates = [
        os.path.expandvars(r"%APPDATA%\Telegram Desktop\Telegram.exe"),
        r"C:\Program Files\Telegram Desktop\Telegram.exe",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def open_camera(index=0, width=640, height=480):
    import cv2 as _cv2
    cap = None
    if sys.platform == "win32":
        cap = _cv2.VideoCapture(index, _cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = _cv2.VideoCapture(index)
    else:
        cap = _cv2.VideoCapture(index)
    if cap is None or not cap.isOpened():
        return None
    cap.set(_cv2.CAP_PROP_FOURCC, _cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(_cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(_cv2.CAP_PROP_FRAME_HEIGHT, height)
    for _ in range(5):
        cap.read()
    return cap


def _cv_to_qimage(frame):
    if frame is None:
        return None
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb.shape
    return QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy()


class OverlayWorker(QThread):
    stateChanged = Signal(dict)
    previewFrame = Signal(QImage)
    requestFileDialog = Signal(int)

    def __init__(self, dry_run_power=False):
        super().__init__()
        self.dry_run_power = dry_run_power
        self.running = True
        self.dock_open = False
        self.settings_open = False
        self.control_mode_active = False
        self.last_control_toggle = 0.0
        self.last_control_activity = time.time()
        self.shutter_selected = None
        self.shutter_deadline = None
        self.shutter_features = []
        self.shutter_flash_text = None
        self.shutter_flash_until = 0.0
        self.mode = "NORMAL"
        self.dock_slots = load_dock_slots()
        self._pending_slot = None

    def assign_slot(self, index, path):
        if index < 0 or index >= len(self.dock_slots):
            return
        slot = self.dock_slots[index]
        if path is None:
            slot["path"] = None
            slot["name"] = None
        else:
            slot["path"] = path
            slot["name"] = os.path.splitext(os.path.basename(path))[0]
        save_dock_slots(self.dock_slots)

    def launch_slot(self, index):
        if index < 0 or index >= len(self.dock_slots):
            return
        slot = self.dock_slots[index]
        stype = slot.get("type")
        if stype == "telegram":
            path = slot.get("path") or _detect_telegram()
            if not path:
                self.requestFileDialog.emit(index)
                return
            if not slot.get("path"):
                self.assign_slot(index, path)
            try:
                os.startfile(path)
            except Exception:
                pass
            self.dock_open = False
        elif stype == "url":
            path = slot.get("path") or "https://gemini.google.com"
            try:
                os.startfile(path)
            except Exception:
                pass
            self.dock_open = False
        elif stype == "settings":
            self.settings_open = not self.settings_open
            if self.settings_open:
                self.mode = "SHUTTER_SELECT"
            else:
                self.mode = "NORMAL"
        elif stype == "app":
            path = slot.get("path")
            if not path:
                self.requestFileDialog.emit(index)
                return
            try:
                if path.lower().endswith((".bat", ".cmd")):
                    import subprocess
                    subprocess.Popen([path], shell=True)
                else:
                    os.startfile(path)
            except Exception:
                try:
                    os.startfile(path)
                except Exception:
                    pass
            self.dock_open = False
        elif stype == "close":
            self.dock_open = False

    def stop(self):
        self.running = False

    def run(self):
        import cv2 as _cv2
        tracker = HandTracker(model_path=os.path.join(ROOT, "models", "hand_landmarker.task"))
        engine = GestureEngine()
        audio = AudioController()
        bright = BrightnessController()
        custom = CustomGestureManager(path=os.path.join(ROOT, "config", "custom_gestures.json"))
        app_launcher = AppLauncher(apps_path=os.path.join(ROOT, "config", "apps.json"), dry_run_power=self.dry_run_power)
        dock_tap = IndexTapDetector()
        cap = open_camera(0, 640, 480)

        mode = "NORMAL"
        shutter_selected = None
        shutter_deadline = None
        shutter_features = []
        shutter_flash_text = None
        shutter_flash_until = 0.0
        prev_time = time.time()
        fps = 0.0

        while self.running:
            now = time.time()
            if cap is not None:
                ret, frame = cap.read()
            else:
                ret, frame = False, None
            if not ret or frame is None:
                QThread.msleep(30)
                continue

            hands = tracker.process(frame)
            states = engine.process(hands, frame.shape) if mode == "NORMAL" else {
                "volume": {"active": False, "value": None, "apply": False},
                "brightness": {"active": False, "value": None, "apply": False},
            }

            # control apply
            vol_state = states["volume"]
            bri_state = states["brightness"]
            if mode == "NORMAL" and self.control_mode_active:
                if vol_state["active"] and vol_state["apply"] and vol_state["value"] is not None:
                    audio.set_volume(int(round(vol_state["value"])))
                    self.last_control_activity = now
                if bri_state["active"] and bri_state["apply"] and bri_state["value"] is not None:
                    bright.set_brightness(int(round(bri_state["value"])))
                    self.last_control_activity = now

            if vol_state["value"] is None:
                v = audio.get_volume()
                vol_state = dict(vol_state)
                vol_state["value"] = v if v >= 0 else 0
            if bri_state["value"] is None:
                b = bright.get_brightness()
                bri_state = dict(bri_state)
                bri_state["value"] = b if b >= 0 else 0

            # custom gestures in normal
            if mode == "NORMAL" and hands and not self.dock_open:
                for hand in hands:
                    action = custom.match(hand.get("landmarks_norm"), now)
                    if action:
                        if action == "toggle_control_mode":
                            if now - self.last_control_toggle >= 1.2:
                                self.control_mode_active = not self.control_mode_active
                                self.last_control_toggle = now
                                self.last_control_activity = now
                        elif action == "toggle_app_menu":
                            self.dock_open = True
                            app_launcher.menu_open = True
                            mode = "MENU"
                        elif action == "system_shutdown":
                            app_launcher.system_actions.start_shutdown()
                            mode = "SHUTDOWN_COUNTDOWN"
                        elif action == "system_lock":
                            app_launcher.system_actions.lock_workstation()
                        elif action == "toggle_mute":
                            audio.set_mute(not audio.get_mute())
                        break

            # auto-lock
            if self.control_mode_active and mode == "NORMAL":
                if hands:
                    self.last_control_activity = now
                elif now - self.last_control_activity >= 5.0:
                    self.control_mode_active = False

            # system actions update
            app_launcher.system_actions.update(now)

            # sync mode/menu
            if self.dock_open:
                mode = "MENU"
            else:
                if mode == "MENU":
                    mode = "NORMAL"
            if self.settings_open:
                mode = "SHUTTER_SELECT"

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
                        shutter_flash_until = now + 1.5
                    shutter_selected = None
                    shutter_deadline = None
                    shutter_features = []
                    mode = "NORMAL"
                    self.settings_open = False

            # pointer update for dock
            cursor_x, cursor_y = 0.5, 0.5
            hovered_index = None
            base_pointer = False
            index_extended = False
            if self.dock_open:
                # use first hand mirrored coords
                hand = None
                if hands:
                    h0 = hands[0]
                    mir = dict(h0)
                    mir["landmarks_px"] = [(frame.shape[1]-1-x, y) for (x, y) in h0.get("landmarks_px", [])]
                    mir["landmarks_norm"] = [(1.0-x, y, z) for (x, y, z) in h0.get("landmarks_norm", [])]
                    hand = mir
                app_launcher.update_pointer(hand, frame.shape, now)
                cursor_x, cursor_y = app_launcher.cursor_x, app_launcher.cursor_y
                base_pointer = app_launcher.base_pointer
                index_extended = app_launcher.index_extended
                # hovered index based on dock geometry
                hovered_index = self._dock_hit_test(cursor_x, cursor_y, QApplication.primaryScreen().size().width(), QApplication.primaryScreen().size().height())
                app_launcher.hovered_index = hovered_index
                # tap
                event = dock_tap.update(index_extended, base_pointer, now)
                if event == "click" and hovered_index is not None:
                    if hovered_index == 5:
                        self.settings_open = True
                        mode = "SHUTTER_SELECT"
                        self.dock_open = False
                    elif hovered_index == -1:
                        self.dock_open = False
                    else:
                        self.launch_slot(hovered_index)
                        self.dock_open = False

            # preview for settings
            if self.settings_open:
                qimg = _cv_to_qimage(frame)
                if qimg is not None:
                    self.previewFrame.emit(qimg)

            # state emit
            auto_lock_remaining = (5.0 - (now - self.last_control_activity)) if self.control_mode_active else None
            if shutter_flash_text and now >= shutter_flash_until:
                shutter_flash_text = None
            shutter_countdown = None
            if mode == "SHUTTER_COUNTDOWN" and shutter_deadline is not None:
                shutter_countdown = max(0.0, shutter_deadline - now)

            state = {
                "mode": mode,
                "control_active": bool(self.control_mode_active and mode == "NORMAL"),
                "auto_lock_remaining": auto_lock_remaining,
                "volume": vol_state.get("value", 0),
                "brightness": bri_state.get("value", 0),
                "dock_open": self.dock_open,
                "settings_open": self.settings_open,
                "cursor_x": cursor_x,
                "cursor_y": cursor_y,
                "hovered_index": hovered_index,
                "shutter_mode": mode if mode.startswith("SHUTTER") else None,
                "shutter_selected": shutter_selected,
                "shutter_countdown": shutter_countdown,
                "shutter_flash": shutter_flash_text,
                "shutdown_remaining": app_launcher.system_actions.shutdown_remaining(now),
                "dock_slots": self.dock_slots,
            }
            self.stateChanged.emit(state)

            # handle shutter key? keyboard handled in UI, but UI signals methods
            # We'll expose methods for UI to set shutter selection etc.

            QThread.msleep(16)

        try:
            cap.release() if cap else None
        except Exception:
            pass
        tracker.close()
        bright.close()

    def _dock_hit_test(self, cx, cy, screen_w, screen_h):
        # returns slot index 0..5 or -1 for close button, None otherwise
        scale = screen_w / 1280.0
        btn = 60 * scale
        positions = [346 + i * 106 for i in range(6)]
        y = 37 * scale
        for i, bx in enumerate(positions):
            x = bx * scale
            if x <= cx * screen_w <= x + btn and y <= cy * screen_h <= y + btn:
                return i
        # close button
        cx0 = 610 * scale
        cy0 = 128 * scale
        if cx0 <= cx * screen_w <= cx0 + btn and cy0 <= cy * screen_h <= cy0 + btn:
            return -1
        return None

    # UI-facing methods (called from main thread)
    def toggle_dock(self):
        self.dock_open = not self.dock_open
        if self.dock_open:
            self.settings_open = False

    def toggle_control(self):
        now = time.time()
        if now - self.last_control_toggle >= 1.2:
            self.control_mode_active = not self.control_mode_active
            self.last_control_toggle = now
            self.last_control_activity = now

    def start_shutter_select(self):
        self.settings_open = True
        self.mode = "SHUTTER_SELECT"
        self.shutter_selected = None
        self.shutter_deadline = None
        self.shutter_features = []

    def select_shutter_slot(self, key):
        if key in SHUTTER_SLOTS:
            self.shutter_selected = SHUTTER_SLOTS[key]
            self.shutter_deadline = time.time() + 3.0
            self.shutter_features = []
            self.mode = "SHUTTER_COUNTDOWN"

    def cancel_shutter(self):
        self.settings_open = False
        self.mode = "NORMAL"
        self.shutter_selected = None
        self.shutter_deadline = None
        self.shutter_features = []


class OverlayWindow(QWidget):
    def __init__(self, worker: OverlayWorker):
        super().__init__()
        self.worker = worker
        self.state = {}
        self.dock_slots = load_dock_slots()
        self.worker.stateChanged.connect(self.on_state)
        self.worker.previewFrame.connect(self.on_preview)
        self.worker.requestFileDialog.connect(self.on_request_file_dialog)

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        screen = QApplication.primaryScreen()
        self.setGeometry(screen.geometry())
        self.showFullScreen()

        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(self._make_icon())
        menu = QMenu()
        menu.addAction("Open Dock", self.worker.toggle_dock)
        menu.addAction("Shutter / Settings", self.worker.start_shutter_select)
        menu.addAction("Unlock Vol/Bright", self.worker.toggle_control)
        menu.addSeparator()
        menu.addAction("Quit", QApplication.quit)
        self.tray.setContextMenu(menu)
        self.tray.show()

        # settings panel
        self.settings_panel = QWidget(self)
        self.settings_panel.setStyleSheet("background: rgba(20,20,20,0.85); border-radius: 16px;")
        self.settings_panel.hide()
        lay = QVBoxLayout(self.settings_panel)
        self.preview_label = QLabel("Camera preview")
        self.preview_label.setFixedSize(240, 180)
        lay.addWidget(self.preview_label)
        self.settings_text = QLabel("Press 1-5 to bind. 'c' cancel.")
        self.settings_text.setStyleSheet("color: white;")
        lay.addWidget(self.settings_text)

    def _make_icon(self):
        pm = QPixmap(32, 32)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setBrush(QColor(80, 80, 80))
        p.drawEllipse(4, 4, 24, 24)
        p.end()
        return QIcon(pm)

    @Slot(dict)
    def on_state(self, st):
        self.state = st
        self.dock_slots = st.get("dock_slots", self.dock_slots)
        # transparent for mouse when dock closed and no settings
        click_through = not (st.get("dock_open") or st.get("settings_open"))
        self.setAttribute(Qt.WA_TransparentForMouseEvents, click_through)
        # settings panel visibility
        if st.get("settings_open"):
            self.settings_panel.show()
            self.settings_panel.move(self.width() // 2 - 120, 140)
        else:
            self.settings_panel.hide()
        self.update()

    @Slot(QImage)
    def on_preview(self, img):
        self.preview_label.setPixmap(QPixmap.fromImage(img).scaled(self.preview_label.size(), Qt.KeepAspectRatio))

    @Slot(int)
    def on_request_file_dialog(self, index):
        path, _ = QFileDialog.getOpenFileName(self, "Select Application", "", "Executables (*.exe *.lnk *.bat);;All Files (*)")
        if path:
            self.worker.assign_slot(index, path)

    def keyPressEvent(self, event):
        k = event.key()
        if k == Qt.Key_Q or k == Qt.Key_Escape:
            # cancel settings if open else quit? ESC cancels settings
            if self.state.get("settings_open"):
                self.worker.cancel_shutter()
                return
            if self.state.get("shutdown_remaining") is not None:
                # cancel handled in worker? expose
                pass
            QApplication.quit()
            return
        if k == Qt.Key_S:
            self.worker.start_shutter_select()
            return
        if k == Qt.Key_V or k == Qt.Key_Space:
            self.worker.toggle_control()
            return
        if k == Qt.Key_M:
            self.worker.toggle_dock()
            return
        # shutter selection 1-5
        if self.state.get("settings_open"):
            text = event.text()
            if text in "12345":
                self.worker.select_shutter_slot(text)
                return
            if text.lower() == "c":
                self.worker.cancel_shutter()
                return

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = event.position().toPoint()
        screen_w, screen_h = self.width(), self.height()
        scale = screen_w / 1280.0
        btn = 60 * scale
        # dock buttons
        if self.state.get("dock_open"):
            for i in range(6):
                x = (346 + i * 106) * scale
                y = 37 * scale
                if QRect(int(x), int(y), int(btn), int(btn)).contains(pos):
                    if i == 5:
                        self.worker.settings_open = True
                        self.worker.mode = "SHUTTER_SELECT"
                        self.worker.dock_open = False
                    elif i == -1:
                        pass
                    else:
                        self.worker.launch_slot(i)
                        self.worker.dock_open = False
                    return
            # close button
            x = 610 * scale
            y = 128 * scale
            if QRect(int(x), int(y), int(btn), int(btn)).contains(pos):
                self.worker.dock_open = False
                return

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        st = self.state or {}
        screen_w, screen_h = self.width(), self.height()
        scale = screen_w / 1280.0

        # dock
        if st.get("dock_open"):
            # dark island
            island_x = 328 * scale
            island_y = -83 * scale
            island_w = 625 * scale
            island_h = 167 * scale
            p.setBrush(QColor(0, 0, 0, 180))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(int(island_x), int(island_y), int(island_w), int(island_h), 80*scale, 80*scale)

            btn = 60 * scale
            radius = 12 * scale
            hovered = st.get("hovered_index")
            for i in range(6):
                x = (346 + i * 106) * scale
                y = 37 * scale
                if hovered == i:
                    p.setBrush(QColor(255, 255, 255, 230))
                else:
                    p.setBrush(QColor(217, 217, 217, 200))
                p.drawRoundedRect(int(x), int(y), int(btn), int(btn), radius, radius)
                # icon text
                p.setPen(QColor(0, 0, 0))
                font = QFont("Segoe UI", int(18 * scale))
                p.setFont(font)
                slot = self.dock_slots[i] if i < len(self.dock_slots) else {}
                if i == 0:
                    txt = "✈"
                elif i == 1:
                    txt = "✦"
                elif i == 5:
                    txt = "⚙"
                else:
                    if slot.get("name"):
                        txt = (slot.get("name") or "?")[0].upper()
                    else:
                        txt = "+"
                p.drawText(QRect(int(x), int(y), int(btn), int(btn)), Qt.AlignCenter, txt)

            # close button
            cx = 610 * scale
            cy = 128 * scale
            if hovered == -1:
                p.setBrush(QColor(255, 100, 100, 220))
            else:
                p.setBrush(QColor(217, 217, 217, 200))
            p.drawRoundedRect(int(cx), int(cy), int(btn), int(btn), radius, radius)
            p.setPen(QColor(0, 0, 0))
            p.setFont(QFont("Segoe UI", int(22 * scale)))
            p.drawText(QRect(int(cx), int(cy), int(btn), int(btn)), Qt.AlignCenter, "×")

            # cursor
            if st.get("dock_open"):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 200, 180))
                cxp = st.get("cursor_x", 0.5) * screen_w
                cyp = st.get("cursor_y", 0.5) * screen_h
                p.drawEllipse(QPoint(int(cxp), int(cyp)), int(8*scale), int(8*scale))

        # control pill
        if st.get("control_active"):
            pill_w = 260 * scale
            pill_h = 70 * scale
            px = (screen_w - pill_w) / 2
            py = 20 * scale
            p.setBrush(QColor(0, 0, 0, 180))
            p.drawRoundedRect(int(px), int(py), int(pill_w), int(pill_h), 20*scale, 20*scale)
            p.setPen(QColor(255, 255, 255))
            p.setFont(QFont("Segoe UI", int(10 * scale)))
            vol = st.get("volume", 0)
            bri = st.get("brightness", 0)
            # bars
            barw = 200 * scale
            bx = (screen_w - barw) / 2
            # volume
            p.drawText(int(bx), int(py + 18*scale), f"Volume {vol}%")
            p.setBrush(QColor(80, 80, 80))
            p.drawRect(int(bx), int(py + 22*scale), int(barw), int(6*scale))
            p.setBrush(QColor(0, 200, 255))
            p.drawRect(int(bx), int(py + 22*scale), int(barw * vol / 100.0), int(6*scale))
            # brightness
            p.drawText(int(bx), int(py + 48*scale), f"Brightness {bri}%")
            p.setBrush(QColor(80, 80, 80))
            p.drawRect(int(bx), int(py + 52*scale), int(barw), int(6*scale))
            p.setBrush(QColor(255, 200, 0))
            p.drawRect(int(bx), int(py + 52*scale), int(barw * bri / 100.0), int(6*scale))

        # settings text overlay
        if st.get("settings_open"):
            p.setPen(QColor(255, 255, 255))
            p.setFont(QFont("Segoe UI", int(12 * scale)))
            p.drawText(QRect(0, int(200*scale), screen_w, int(40*scale)), Qt.AlignCenter, "Shutter Mode: press 1-5 to bind, c to cancel")

        p.end()


def run_overlay(dry_run_power=False):
    app = QApplication.instance() or QApplication(sys.argv)
    worker = OverlayWorker(dry_run_power=dry_run_power)
    window = OverlayWindow(worker)
    worker.start()
    code = app.exec()
    worker.stop()
    worker.wait(2000)
    return code
