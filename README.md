# 🖐️ Gesture Assistant (Windows)

A real-time, low-latency **Hand Gesture System Assistant** for Windows powered by **MediaPipe** and **OpenCV**. Control your system volume, screen brightness, launch applications, and trigger system actions effortlessly using just your laptop webcam.

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white)
![MediaPipe](https://img.shields.io/badge/Vision-MediaPipe-00C4CC)
![License](https://img.shields.io/badge/License-MIT-green)

---

## ✨ Features

### Phase 1 (Current)
- 🔊 **Master Volume Control:** Smooth, jitter-free Windows audio control via `pycaw`.
- 🔆 **Screen Brightness Control:** Real-time display brightness adjustment via `screen-brightness-control` (WMI/DDC).
- 🎯 **Anti-Jitter & Lock Mechanism:** Exponential Moving Average (EMA) smoothing and deadzones to prevent accidental triggers during casual hand movements.
- 🖥️ **Sleek HUD Overlay:** On-screen visual feedback displaying active gestures, percentage bars, landmark tracking, and live FPS.

### Bilingual UI (FA / EN)
- Persian (FA, RTL, IRANSansX) and English (EN, LTR, Manrope) with an in-app language switcher.
- Language persists in localStorage and config/settings.json.
- Shortcuts: m Dock,  Control, s Shutter (plus global Alt+M / Alt+V / Alt+S).

### Next-Gen UI (Current)
- Electron + React + Vite + Tailwind + Framer Motion overlay in ui-electron/.
- Python backend streams state over WebSocket ws://127.0.0.1:8765.
- Run python main.py (backend + Electron) or python main.py --backend-only.

### Phase 2 (Current)
- Shutter Mode: press s, choose slots 1-4, hold pose for 3s to record a custom gesture.
- Interactive App Launcher: gesture or m toggles menu; index-finger pointer + index tap click.
- System Actions: lock workstation, safe 5s shutdown countdown, mute toggle.
- Trigger Mode: default STANDBY; press `v`/SPACE or bind `toggle_control_mode` to unlock Vol/Bright; auto-locks after 5s idle.
- Config files: config/apps.json, config/custom_gestures.json.

### Roadmap (Upcoming)
- [ ] **Phase 2 — Interactive App Launcher:** Summon an on-screen radial/grid menu with a gesture and pinch-to-select favorite apps.
- [ ] **Phase 3 — System Power & Media Actions:** Quick gestures for Play/Pause, Next/Prev track, Lock Screen, and safe Shutdown confirmation.
- [ ] **Phase 4 — Background Tray Mode:** Run headless in the Windows System Tray with customizable JSON keybindings/app paths.

---

##  gesture Controls (Phase 1)

| Hand | Gesture | Action |
| :--- | :--- | :--- |
| **Right Hand** | 🤏 Pinch (Thumb `4` + Index `8`) | Adjust **System Volume** (0% – 100%) |
| **Left Hand** | 🤏 Pinch (Thumb `4` + Index `8`) | Adjust **Screen Brightness** (0% – 100%) |

> **Tip:** Keep your middle, ring, and pinky fingers folded while pinching to engage active control mode.

---

## 🏗️ Project Architecture

```text
gesture-assistant/
├── src/
│   ├── vision/
│   │   └── hand_tracker.py      # MediaPipe Hands wrapper & landmark extraction
│   ├── gestures/
│   │   └── gesture_engine.py    # State machine, distance math & EMA smoothing
│   ├── controllers/
│   │   └── system_control.py    # Windows Audio (Pycaw) & Brightness APIs
│   └── ui/
│       └── hud.py               # OpenCV HUD overlay & visual bars
├── main.py                      # Application entry point & webcam loop
├── requirements.txt             # Python dependencies
└── AGENTS.md                    # Architecture & rules for AI coding agents