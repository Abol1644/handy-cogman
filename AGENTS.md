# AGENTS.md - Gesture Assistant (Windows)

## Project
Real-time hand-gesture system assistant for Windows. Phase 1: master volume (Right hand) + screen brightness (Left hand) via webcam. Phase 2+ will add HUD app-launcher and power actions.

## Architecture
```
handy-cogman/
  src/
    vision/hand_tracker.py      # MediaPipe HandLandmarker wrapper (tasks API). Returns landmarks, handedness, finger states.
    gestures/gesture_engine.py   # Pinch -> 0..100 mapping, EMA smoothing, deadzone, active-state check.
    gestures/custom_gestures.py  # Shutter recorder: scale-invariant features, persistence, matching.
    audio/clap_detector.py       # v2.0: double-clap wake/sleep detector (sounddevice thread + DSP).
    audio/voice_commander.py     # v2.0: push-to-talk recorder + bilingual (FA/EN) intent parser.
    controllers/system_control.py # AudioController (pycaw), BrightnessController (screen-brightness-control).
    controllers/app_launcher.py   # Index/pinch click detection, launch helpers, system actions.
    controllers/action_engine.py  # v2.0: action catalogue (hotkey/powershell/url/webhook/macro/plugin).
    controllers/window_manager.py # v2.0: Win32 window enumeration, focus, snap, maximize/minimize.
    controllers/air_clipboard.py  # v2.0: Unicode clipboard + 10-item rolling history.
    controllers/voice_fusion.py   # v2.0: voice intent -> system action fusion.
    controllers/dock_slots.py     # Dock slot config (6 slots) + non-blocking launching.
    bridge/ws_server.py         # Async WebSocket bridge (ws://127.0.0.1:8765).
    vision/calibration.py       # v2.0: personalised calibration profile (config/calibration.json).
  plugins/                      # v2.0 drop-in plugins (*.json / *.py) - auto-discovered.
  ui-electron/                  # Electron + React + Vite + Tailwind + Framer Motion overlay.
  main.py                       # Backend loop, CLI (--check / --diagnose-cam / --backend-only).
  models/hand_landmarker.task   # MediaPipe model (auto-downloaded if missing).
  .venv/                        # Python virtual environment (Windows).
```
Note: the legacy PySide6/OpenCV overlay (`src/ui/overlay.py`, `src/ui/hud.py`) was removed - the Electron overlay is the only UI.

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

## Fonts & i18n
- Source fonts live in `src/assets/` (user-provided) and are mirrored to `ui-electron/src/assets/fonts/` for Vite bundling.
  - `font-en` -> Manrope-VariableFont_wght.ttf (Latin/English)
  - `font-fa` -> IRANSansX-Regular/DemiBold/Bold.woff2 + IRANSansXFaNum-Regular.woff (Persian + Iranian digits)
- Translations live in `ui-electron/src/i18n.ts` (`en` / `fa` dictionaries). `dir` is set to `rtl` for `fa`, `ltr` for `en`.
- Selected language persists in `localStorage` (`ga-lang`) AND `config/settings.json` (`{"language": "fa"|"en"}`).
- Language switcher pill: top Dynamic Island, Shutter Studio panel, and Electron tray menu.

## Virtual Cursor Interaction (Pinch Midpoint)
- Cursor position = midpoint of Thumb Tip (4) and Index Tip (8) -> `pinch_midpoint()` in `src/controllers/app_launcher.py`.
- Click = pinch thumb+index together: `pinch_ratio = |4-8| / palm_size < 0.28` (rising edge, hysteresis re-arm at `> 0.40`).
- Cursor freezes at the pre-pinch threshold (`< 0.36`) so the final pinch causes zero drift.
- `cursor.pinch_progress` (0 = open, 1 = touching) is streamed to the UI for the shrinking ring.

## Shutter Command Contract
- The React Shutter Studio sends `{"action": "start_shutter", "slot": "<slot_key>"}`.
- The backend accepts `slot` OR `slot_name` (via `_shutter_slot_from_cmd`) and immediately starts the 3s countdown.
- Without a slot the backend just enters `SHUTTER_SELECT`.

## Shortcuts & Non-Blocking Rules
- In-window keys: `m` (Dock), `v` (Control Mode), `s` (Shutter Studio).
- Global shortcuts (Electron `globalShortcut`): `Alt+M`, `Alt+V`, `Alt+S`, `Alt+C` - required because the overlay loses keyboard focus after an external app launches or when `setIgnoreMouseEvents(true)` is active.
- NEVER launch apps synchronously in the camera/gesture loop: use `launch_detached_async()` (background thread + `DETACHED_PROCESS`).
- After any action: reset the click lock (`_reset_click_lock()`) so the dwell timer / anchor / tap detector cannot stay stuck.

## v2.0 Sprint 1 Additions
- **Double-Clap Master Toggle** (`src/audio/clap_detector.py`): `sounddevice` thread sampling 20 ms blocks at 16 kHz. A clap = energy ratio over an adaptive noise floor AND crest factor AND a broadband (HF) ratio AND a sharp attack vs. the previous block. Two transients 0.18-0.65 s apart fire `on_double_clap` (1.5 s cooldown). The callback only pushes into a `queue.Queue` - the gesture loop owns the state transition.
- **Master tracking state** `vision_enabled`: persisted in `config/settings.json`, toggled by double-clap / `Alt+C` / `C` / tray. When `False` the loop SKIPS `tracker.process(frame)` entirely (CPU/battery saving) and streams `vision_enabled: false` + a `clap_event` (`{"type": "sleep"|"wake", "id": <monotonic counter>}`) to the UI.
- **Action Engine** (`src/controllers/action_engine.py`): 7 types - `builtin`, `hotkey` (Windows `SendInput`, chord strings like `ctrl+shift+esc`), `powershell` (detached `Popen`), `url` (scheme allow-list), `webhook` (async `urllib` on a worker thread), `macro` (ordered steps + `delay_ms`), `python_plugin` (`run(context)` from `plugins/*.py`). `dry_run=True` makes every execution a no-op plan (used by `--check`).
- **Plugin discovery**: `plugins/*.json` (one action, a list, or `{"actions": [...]}`) and `plugins/*.py` (module-level `run(context)`) are auto-loaded. User actions live in `config/custom_actions.json`.
- **New WebSocket commands**: `toggle_vision`, `set_vision`, `set_sound_fx`, `create_action`, `delete_action`, `test_action`, `reload_plugins`. `start_shutter` now accepts ANY action id (not just the 5 legacy slots).
- **UI sound FX** (`ui-electron/src/utils/soundFx.ts`): zero-dependency Web Audio API synth - `playHover`, `playClick`, `playLock`, `playUnlock`, `playClapWake`, `playClapSleep`, `playPresence`. Muted via `sound_fx_enabled` in `config/settings.json`.
- **Hand-presence pulse** (`DynamicIsland.tsx`): rising edge on `hands.length` (0 -> >=1) triggers a radial cyan/emerald ripple + scale pulse + a soft presence tone.
- The Action Studio (formerly `ShutterStudio.tsx`) is bilingual FA/EN and must keep the `data-id="shutter-cancel"` / `data-id="shutter-lang"` hit-test hooks (asserted by `--check`).

## v2.0 Sprint 2+3 Additions
- **Spatial Window Manager** (`src/controllers/window_manager.py`): Win32 `EnumWindows` (skips cloaked DWM windows, tool windows and our overlay), `GetForegroundWindow`, `SetWindowPos` snapping to the work-area half, `ShowWindow` max/min, and `focus_window()` with the `AttachThreadInput` + Alt-key focus-lock workaround. ctypes prototypes MUST declare 64-bit `restype`s - the default truncates HWNDs.
- **WINDOW mode** (`Alt+W`): horizontal wrist flick (>= 0.18 normalised span, < 0.35 s, 0.8 s cooldown) snaps left/right; two-hand wrist-distance spread/compress (> 0.16 delta, 1 s cooldown) maximises/minimises.
- **Air Clipboard** (`src/controllers/air_clipboard.py`): `CF_UNICODETEXT` read/write via `GlobalAlloc`/`GlobalLock` (64-bit `restype` required). 10-item de-duplicated ring persisted to `config/clipboard_history.json` (git-ignored - it holds private clipboard data).
- **Clipboard grab/drop FSM**: open palm (>= 4 fingers) held 0.25 s -> `Ctrl+C` + read; fist (0 fingers) held 0.25 s while holding -> `Ctrl+V`.
- **Calibration** (`src/vision/calibration.py`): 4-step wizard (palm size + ambient brightness -> pinch touch/release hysteresis -> reach box -> save). The profile is applied via `apply_calibration(profile)` on `HandTracker`, `GestureEngine` and `PinchClickDetector`.
- **Voice** (`src/audio/voice_commander.py` + `src/controllers/voice_fusion.py`): push-to-talk via the thumb-up pose or `Alt+Space`; a deterministic FA/EN regex intent parser + `fuse_intent()` dispatcher. The typed-command box in `VoicePill.tsx` exercises the same path (no mic / no API key needed).
- **Telemetry**: `build_telemetry()` in `main.py` produces the `telemetry` state field (fps, inference_ms, tick_rate, per-hand landmarks, pinch raw/smoothed + thresholds, matched gesture + score, audio noise floor / peak RMS / clap state). `--check` asserts the exact contract.
- **New global shortcuts**: `Alt+W`, `Alt+B`, `Alt+K`, `Alt+D`, `Alt+Space` (Electron `globalShortcut`) + matching tray entries.
- **New WS commands**: `toggle_window_mode`, `toggle_air_clipboard`, `clipboard_grab`, `clipboard_drop`, `clipboard_paste_item`, `clipboard_clear`, `start_calibration`, `calibration_advance`, `cancel_calibration`, `toggle_debug`, `toggle_voice`, `voice_text`, `window_action`.
- **New SFX**: `playGrab`, `playDrop`, `playWindowSnap`, `playCalibrateStep`, `playVoiceStart`, `playVoiceEnd`.
- `config/calibration.json` and `config/clipboard_history.json` are RUNTIME files and must stay git-ignored.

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
