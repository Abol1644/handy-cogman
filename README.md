# 🖐️ Gesture Assistant (Windows)

A real-time, low-latency **Hand Gesture System Assistant** for Windows. Control your system volume, screen brightness, launch applications, record custom gestures, and trigger system actions — all through your laptop webcam.

Powered by **MediaPipe** (vision) + **Electron / React / Framer Motion** (overlay) + a **Python WebSocket bridge**.

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white)
![MediaPipe](https://img.shields.io/badge/Vision-MediaPipe-00C4CC)
![Electron](https://img.shields.io/badge/UI-Electron%20%2B%20React-47848F?logo=electron)
![License](https://img.shields.io/badge/License-MIT-green)

---

## ✨ Features

### 🎚️ Volume & Brightness Control
- **Master Volume** (Right Hand) and **Screen Brightness** (Left Hand) via a thumb–index pinch.
- EMA smoothing + deadzones + a **2% change threshold** so values never jitter.
- **Trigger gate:** control starts **LOCKED (STANDBY)** — nothing changes until you explicitly unlock it.
- **Auto-lock:** 5 seconds after the last hand is detected, control re-locks itself.

### 🖐️ Shutter Mode — Custom Gesture Recorder
- Press `s`, pick a slot, hold your pose for a 3-second countdown, and the gesture is bound.
- Scale- and translation-invariant features (wrist-relative, palm-normalised) + cosine-similarity matching with a 0.6s hold and 1.2s cooldown.

### 🧊 App Dock & Virtual Cursor
- A 6-slot **visionOS-style glassmorphic dock**: Telegram, AI (Gemini), 3 custom `+` app slots, and Settings/Shutter.
- Custom slots open a native Windows file picker and render the app's real Windows icon.
- **Pinch-midpoint cursor:** the cursor tracks the midpoint of your thumb tip and index tip, so it stays perfectly still while you pinch.
- **Pinch-to-click:** touching thumb to index fires a click, with hysteresis so a held pinch never double-fires. A 1-second dwell ring is a secondary assist.

### 🛡️ System Actions
- Lock the workstation, safe **5-second shutdown countdown** (cancellable by button or `ESC`), mute toggle, and air-media keys (play/pause, next, prev).

### 🌐 Bilingual UI (FA / EN)
- **Persian (FA)** with RTL layout and the **IRANSansX** typeface (including Iranian digits), **English (EN)** with LTR and **Manrope**.
- Language switcher in the top island, the Shutter Studio panel, and the system tray.
- Persisted in `localStorage` **and** `config/settings.json`.

### 🖥️ Overlay Technology
- Frameless, transparent, always-on-top Electron window that stays click-through until you need it.
- Dynamic Island status capsule, neon equalizer HUD, holographic 21-point hand skeleton, and a reactor-ring shutdown modal.

---

## 🧠 v2.0 Platform (Sprint 1)

### 👏 Double-Clap Master Toggle (Wake / Sleep)
- **Clap twice** in front of the microphone to **sleep** the tracker (MediaPipe inference is skipped entirely → CPU/battery drop) or to **wake** it again.
- Detection runs on a background `sounddevice` thread: adaptive noise floor + crest factor + broadband "snap" ratio, so speech never false-triggers.
- Two transients must land **0.18 s – 0.65 s** apart, with a **1.5 s** cooldown.
- Works without a microphone (the detector simply never fires) and never crashes the gesture loop.
- Alternative triggers: `Alt+C` (global), `C` (in-window) or **Sleep / Wake Tracking** in the system tray.
- The Dynamic Island shows a sleeping **moon + zzz** while asleep and flashes a cyan **wake wave** when it wakes.

### 🧩 Action Studio & Plugin Engine
- The Shutter Studio is now a full **Action Studio** (bilingual FA/EN) with a **"+ New Custom Action"** builder.
- **7 action types:** `builtin`, `hotkey` (Windows `SendInput`), `powershell` (detached), `url` (scheme allow-list), `webhook` (async HTTP), `macro` (ordered steps + `delay_ms`) and `python_plugin`.
- Any action — built-in, custom or plugin — can be bound to a hand gesture with the 3-second Shutter countdown.
- **Drop-in plugins:** put a `.json` or `.py` file into `plugins/` and it is auto-discovered. See [`plugins/README.md`](plugins/README.md).
- User actions persist in `config/custom_actions.json`; the catalogue is streamed to the UI over the WebSocket.

### 🔊 Tactile UI Sound FX & Hand-Presence Pulse
- Zero-dependency **Web Audio API** procedural synth (`ui-electron/src/utils/soundFx.ts`): hover tick, pinch-click pop, lock/unlock chords, clap wake/sleep shimmer and a soft presence tone.
- Muting is persisted as `sound_fx_enabled` in `config/settings.json`.
- The Dynamic Island emits a **radial cyan/emerald ripple + scale pulse** the moment a hand enters the camera frame, so you *feel* the lock-on.

---

## 🧠 v2.0 Platform (Sprint 2 + 3)

### 🪟 Spatial Window Manager
- Enumerates every visible top-level window (Win32 `EnumWindows`, skipping cloaked/tool/overlay windows) and shows them as **frosted-glass cards**.
- **Wrist flick left/right** snaps the active window to that half of the work area; **two-hand spread / compress** maximises / minimises it.
- Pinching a card focuses that window and leaves `WINDOW` mode.
- Shortcut: `Alt+W` (global) · `W` (in-window).

### 📋 Air Clipboard
- Unicode-safe Windows clipboard (`CF_UNICODETEXT`) - Persian and English both work.
- **Fist grab** → `Ctrl+C` → the text is captured; **open palm** → `Ctrl+V` → the text is dropped.
- A **10-item glass ring** below the Dynamic Island shows the rolling history; pinching a card pastes it.
- History is persisted in `config/clipboard_history.json` (git-ignored - it holds your clipboard!).
- Shortcut: `Alt+B` (global) · `B` (in-window).

### 🎯 30-Second Calibration Wizard
- Four guided steps (~7 s each) with a progress ring and live neon feedback:
  **neutral palm** → **pinch touch/release** → **reach the corners** → **save & apply**.
- The resulting profile (`config/calibration.json`) adapts the **pinch thresholds**, the **cursor active box** and the **EMA smoothing** for *your* hand geometry and camera distance.
- Shortcut: `Alt+K` (global) · `K` (in-window).

### 🐞 Live Debug Dashboard
- A draggable floating HUD with live **FPS**, **inference latency (ms)**, **tick rate**, per-hand **21-landmark telemetry**, the **pinch ratio** with its threshold visualiser, the top **matched gesture + cosine score**, and **audio telemetry** (noise floor / peak RMS / clap state).
- Shortcut: `Alt+D` (global) · `D` (in-window).

### 🎙️ Push-to-Talk Voice + Gesture Fusion
- Hold the **thumb-up pose** (or `Alt+Space`) to talk; the Dynamic Island expands into a live **waveform equaliser**.
- Speech is transcribed offline (Windows `System.Speech`) or through an optional STT endpoint (`stt_endpoint` in `config/settings.json`).
- A **bilingual** intent parser understands **English and Persian**:
  *"Open Telegram" / "باز کن تلگرام"*, *"Copy this" / "اینو کپی کن"*, *"Snap left" / "پنجره چپ"*,
  *"Set volume to 50%" / "صدا ۵۰ درصد"*, *"Shutdown" / "خاموش کن"* …
- The Voice Pill also has a **text box**, so every intent can be typed and tested without a microphone or an API key.

---

## 🚀 Getting Started

### 1. Python backend

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

The MediaPipe model is **downloaded automatically** on first run to `models/hand_landmarker.task`.

### 2. Electron overlay

```powershell
cd ui-electron
npm install
npm run build
```

### 3. Run

```powershell
.\.venv\Scripts\python main.py
```

This starts the Python vision backend **and** spawns the real Electron overlay.

| Command | What it does |
| :--- | :--- |
| `python main.py` | Backend + Electron overlay (everything) |
| `python main.py --backend-only` | Python backend only (use while developing the UI) |
| `python main.py --check` | Self-test every subsystem and exit `0` |
| `python main.py --diagnose-cam` | Test the webcam and print mean B/G/R values |
| `python main.py --dry-run-power` | Never actually shut down — safe countdown testing |

---

## 🎮 Gesture Controls

| Hand | Gesture | Action |
| :--- | :--- | :--- |
| **Right Hand** | 🤏 Pinch (thumb `4` + index `8`) | Adjust **System Volume** (0%–100%) |
| **Left Hand** | 🤏 Pinch (thumb `4` + index `8`) | Adjust **Screen Brightness** (0%–100%) |

> **Tip:** Fold your middle, ring and pinky fingers while pinching to engage active control mode.
> Volume and brightness stay **locked** until you unlock control mode.

### Shutter Mode slots

| Key | Binding | What it does |
| :--- | :--- | :--- |
| `1` | `toggle_app_menu` | Open / close the App Dock |
| `2` | `system_shutdown` | Safe 5-second shutdown countdown |
| `3` | `system_lock` | Lock the Windows workstation |
| `4` | `toggle_mute` | Mute / unmute the master volume |
| `5` | `toggle_control_mode` | Unlock / lock Volume & Brightness control |

---

## ⌨️ Keyboard & Tray

| Shortcut | Action |
| :--- | :--- |
| `m` | Toggle the App Dock |
| `v` / `Space` | Toggle Volume/Brightness control mode |
| `s` | Open the Action Studio |
| `c` | Toggle hand tracking (sleep / wake) — same as a double clap |
| `w` | Toggle the Spatial Window Manager |
| `b` | Toggle the Air Clipboard ring |
| `k` | Start the 30-second Calibration Wizard |
| `d` | Toggle the Live Debug Dashboard |
| `1`–`5` | Pick a gesture slot (in Shutter mode) |
| `Esc` | Cancel shutdown → calibration → window/clipboard → shutter → dock |
| `Alt+M` / `Alt+V` / `Alt+S` / `Alt+C` | **Global** dock / control / shutter / sleep-wake (work even when the overlay has lost focus) |
| `Alt+W` / `Alt+B` / `Alt+K` / `Alt+D` / `Alt+Space` | **Global** window manager / air clipboard / calibration / debug / push-to-talk voice |

**System tray menu:** Open Dock · Shutter Studio · Unlock Vol/Bright · Sleep / Wake Tracking · Window Manager · Air Clipboard · Calibration Wizard · Debug Dashboard · Push-to-Talk Voice · Language (EN / FA) · Quit

---

## 🏗️ Project Architecture

```text
handy-cogman/
├── src/
│   ├── vision/
│   │   └── hand_tracker.py       # MediaPipe HandLandmarker wrapper (landmarks, handedness, finger states)
│   ├── gestures/
│   │   ├── gesture_engine.py     # Pinch → 0..100 mapping, EMA smoothing, deadzones
│   │   └── custom_gestures.py    # Shutter recorder: features, persistence, matching
│   ├── audio/
│   │   ├── clap_detector.py      # Double-clap wake/sleep detector (sounddevice thread + DSP)
│   │   └── voice_commander.py    # v2.0: push-to-talk recorder + bilingual (FA/EN) intent parser
│   ├── controllers/
│   │   ├── system_control.py     # Audio (pycaw) & Brightness (WMI/DDC) controllers
│   │   ├── app_launcher.py       # Pinch/tap click detection, launch helpers, system actions
│   │   ├── action_engine.py      # v2.0 action catalogue: hotkey/powershell/url/webhook/macro/plugins
│   │   ├── window_manager.py     # v2.0: Win32 window enumeration, focus, snap, maximize/minimize
│   │   ├── air_clipboard.py      # v2.0: Unicode clipboard + 10-item rolling history
│   │   ├── voice_fusion.py       # v2.0: voice intent → system action fusion
│   │   └── dock_slots.py         # Dock slot config (6 slots) + non-blocking launching
│   └── bridge/
│       └── ws_server.py          # Async WebSocket bridge (ws://127.0.0.1:8765)
├── plugins/                      # v2.0 drop-in plugins (.json / .py) — see plugins/README.md
├── ui-electron/                   # Electron + React + Vite + Tailwind + Framer Motion
│   ├── electron/main.cjs          # Transparent, frameless, always-on-top window + tray + shortcuts
│   ├── electron/preload.cjs       # IPC bridge (click-through, file dialog, commands)
│   └── src/
│       ├── components/            # DynamicIsland, AppDock, VirtualCursor, ShutterStudio, ShutdownModal,
│       │                          # WindowSwitcher, ClipboardRing, CalibrationWizard, DebugDashboard, VoicePill
│       ├── utils/soundFx.ts       # v2.0 procedural Web Audio UI sound engine
│       └── i18n.ts                # Bilingual FA/EN dictionaries
├── config/                        # apps.json, custom_gestures.json, custom_actions.json, dock_slots.json, settings.json
├── models/                        # Auto-downloaded MediaPipe model
├── main.py                        # Entry point: backend loop, WebSocket server, Electron launcher
└── requirements.txt
```

---

## ⚙️ Configuration

| File | Purpose |
| :--- | :--- |
| `config/apps.json` | App-menu entries (Calculator, Notepad, Explorer, Terminal, Browser…) |
| `config/dock_slots.json` | The 6 dock slots and their assigned applications/icons |
| `config/custom_gestures.json` | Recorded gesture feature vectors, keyed by binding name |
| `config/custom_actions.json` | v2.0 user-created actions (Action Studio) |
| `config/settings.json` | Persisted UI language (`"en"` / `"fa"`), `sound_fx_enabled`, `vision_enabled`, optional `stt_endpoint` |
| `config/calibration.json` | *Generated* calibration profile (git-ignored) |
| `config/clipboard_history.json` | *Generated* clipboard ring history (git-ignored - private!) |

---

## 🛠️ Troubleshooting

**Green / solid-colour camera frame**
Some Windows laptop camera drivers ship a broken Media Foundation (MSMF) encoder. The app already works around this by opening the camera with **DirectShow + MJPG** (`cv2.CAP_DSHOW` + `MJPG` fourcc) and discarding the first 5 warm-up frames. Verify with:

```powershell
.\.venv\Scripts\python main.py --diagnose-cam
```

**`OSError: [Errno 10048] ... bind on ('127.0.0.1', 8765)`**
Another instance of the assistant is already running. Close the old one (or kill stray `python` / `electron` processes) and start again.

**Volume / brightness don't respond**
Control mode starts **locked** by design. Press `v`, or bind and trigger the `toggle_control_mode` gesture.

---

## 📄 License

MIT
