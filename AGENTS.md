# AGENTS.md - Gesture Assistant (Windows)

## Project
Real-time hand-gesture system assistant for Windows. Phase 1: master volume (Right hand) + screen brightness (Left hand) via webcam. Phase 2+ will add HUD app-launcher and power actions.

## Architecture
```
handy-cogman/
  src/
    vision/hand_tracker.py      # MediaPipe HandLandmarker wrapper (tasks API). Returns landmarks, handedness, finger states.
    gestures/gesture_engine.py   # Pinch -> 0..100 mapping, EMA smoothing, deadzone, active-state check.
    controllers/system_control.py # AudioController (pycaw), BrightnessController (screen-brightness-control).
    ui/hud.py                  # OpenCV overlay (bars, FPS, indicators, skeletons).
  main.py                      # Webcam loop, CLI (--check).
  models/hand_landmarker.task   # MediaPipe model (downloaded).
  .venv/                       # Python virtual environment (Windows).
```

## Virtual Environment
- Python executable: `.venv\Scripts\python`
- Create: `python -m venv .venv`
- Install: `.venv\Scripts\python -m pip install -r requirements.txt`

## Run
- Check: `.venv\Scripts\python main.py --check`
- Run: `.venv\Scripts\python main.py` (press q/ESC to quit)

## Gesture Mappings (Phase 1)
| Hand | Gesture | Action |
|------|---------|--------|
| Right | Pinch (landmarks 4 & 8), middle/ring/pinky folded | System volume 0-100% |
| Left  | Pinch (landmarks 4 & 8), middle/ring/pinky folded | Screen brightness 0-100% |

Pinch distance (thumb tip 4 to index tip 8) maps to 0..100 via ratio to frame width. EMA smoothing (alpha ~0.35) + deadzone (~2%) prevent jitter. Active only when middle/ring/pinky are folded/neutral.

## Next-Gen UI Architecture
- Python backend runs vision + WebSocket bridge on ws://127.0.0.1:8765.
- Electron + React + Vite + Tailwind + Framer Motion overlay in ui-electron/.
- `python main.py` starts backend and spawns Electron; `--backend-only` for UI dev.

## Mandatory Stage-Commit Rule
- After completing each major phase/stage, create a clean atomic Git commit before starting the next stage.
- Do not mix unrelated phase changes in a single commit when avoidable.
- Commit messages should use conventional commits (`feat(...)`, `fix(...)`, `chore(...)`).

## Coding Rules for Future Phases
- Keep modules separated: vision / gestures / controllers / ui. Do not mix concerns.
- New features (app launcher, power actions) go in new modules under src/, wired in main.py.
- Controllers must handle exceptions gracefully and never crash the main loop.
- Always release webcam and destroy windows on exit.
- Use `.venv\Scripts\python` for all commands.
- Do not commit secrets or large model files? Model file may be regenerated; document download URL.
- MediaPipe uses tasks API (1.1.x) with a `.task` model file; no `mp.solutions`.
- Preserve --check contract: init HandTracker, read volume, read brightness, print status, exit 0.
- Prefer normalized landmark ratios over raw pixels for gesture thresholds (scale invariance).

## Notes
- MediaPipe handedness labels reflect the (non-mirrored) frame; we mirror the display frame only.
- Brightness support depends on monitor WMI/DDC; failures are logged, not fatal.
- MediaPipe model download URL: https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task (save as models/hand_landmarker.task).

## Phase 2 Additions
- Shutter Mode: press `s`, choose slot `1-5`, hold pose for 3s countdown; captures averaged feature vector into `config/custom_gestures.json`.
- Bindable slots: `toggle_app_menu`, `system_shutdown`, `system_lock`, `toggle_mute`, `toggle_control_mode`.
- Control mode: default STANDBY (locked); trigger via custom gesture or `v`/SPACE to unlock Vol/Bright; auto-locks after 5s no hands.
- App Launcher: `m` fallback or bound gesture toggles menu; index finger pointer with inner-margin mapping + EMA smoothing; bend/unbend index within 0.15-0.8s clicks hovered card.
- System actions: lock workstation, safe 5s shutdown countdown, mute toggle.
- Config files: `config/apps.json`, `config/custom_gestures.json`.
- Power actions support `--dry-run-power`.
