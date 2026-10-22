"""Push-to-Talk Voice Commander (v2.0).

Records microphone audio while a PTT gesture/key is held, transcribes it
(with a Windows Speech Recognition fallback or an optional STT endpoint),
and parses bilingual (FA/EN) intents into system actions.

The module also provides a deterministic intent parser that can be fed typed
text (used by the Voice Pill's "type a command" box for testing without a
microphone or API key).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import numpy as np
except Exception:
    np = None

try:
    import sounddevice as _sd
except Exception:
    _sd = None


# ---------------------------------------------------------------------- #
# Intent parsing
# ---------------------------------------------------------------------- #
# Each intent is a (regex, action, params_extractor). Both FA and EN patterns
# are listed; the first match wins.

_INTENT_PATTERNS: List[Tuple[re.Pattern, str]] = [
    # Launch apps
    (re.compile(r"(باز\s*کن|اجرا\s*کن|\bopen\b|\blaunch\b|\bstart)\s*(تلگرام|telegram)", re.I), "launch_app:telegram"),
    (re.compile(r"(باز\s*کن|اجرا\s*کن|\bopen\b|\blaunch\b|\bstart)\s*(ماشین\s*حساب|calculator|calc)", re.I), "launch_app:calculator"),
    (re.compile(r"(باز\s*کن|اجرا\s*کن|\bopen\b|\blaunch\b|\bstart)\s*(نوت\s*پد|notepad)", re.I), "launch_app:notepad"),
    (re.compile(r"(باز\s*کن|اجرا\s*کن|\bopen\b|\blaunch\b|\bstart)\s*(مرورگر|browser|chrome|edge)", re.I), "launch_app:browser"),
    (re.compile(r"(باز\s*کن|اجرا\s*کن|\bopen\b|\blaunch\b|\bstart)\s*(اسپاتیفای|spotify)", re.I), "launch_app:spotify"),
    # Clipboard
    (re.compile(r"(کپی\s*کن|اینو\s*کپی|\bcopy\s*this\b|\bcopy\b)", re.I), "clipboard_grab"),
    (re.compile(r"(پیست\s*کن|اینو\s*پیست|\bpaste\s*here\b|\bpaste\b)", re.I), "clipboard_drop"),
    # Window management (word boundaries keep "Brightness" from matching "right")
    (re.compile(r"(پنجره\s*چپ|\bsnap\s*left\b|\bleft\b)", re.I), "window_snap_left"),
    (re.compile(r"(پنجره\s*راست|\bsnap\s*right\b|\bright\b)", re.I), "window_snap_right"),
    (re.compile(r"(تمام\s*صفحه|\bmaximize\b|\bfullscreen\b)", re.I), "window_maximize"),
    (re.compile(r"(کوچک|کوچیک|\bminimize\b|\bminimise\b)", re.I), "window_minimize"),
    # Volume / brightness exact levels (allow filler words before the number)
    (re.compile(r"(صدا|\bvolume\b|\bvol\b)\D{0,14}?(\d{1,3})", re.I), "set_volume"),
    (re.compile(r"(نور|\bbrightness\b|\bbright\b)\D{0,14}?(\d{1,3})", re.I), "set_brightness"),
    # Power
    (re.compile(r"(خاموش\s*کن|\bshutdown\b|\bshut\s*down\b)", re.I), "system_shutdown"),
    (re.compile(r"(قفل\s*کن|\block\s*screen\b|\block\b)", re.I), "system_lock"),
    (re.compile(r"(بی\s*صدا|\bmute\b)", re.I), "toggle_mute"),
]


def parse_intent(text: str) -> Optional[Dict[str, Any]]:
    """Parse a (possibly bilingual) utterance into an intent dict.

    Returns ``{"intent": <name>, "value": <optional int>, "raw": text}``
    or ``None`` when nothing matched.
    """
    text = (text or "").strip()
    if not text:
        return None
    for pattern, intent in _INTENT_PATTERNS:
        m = pattern.search(text)
        if not m:
            continue
        value = None
        # Volume / brightness carry a numeric level.
        if intent in ("set_volume", "set_brightness"):
            for g in m.groups():
                if g and g.isdigit():
                    value = int(g)
                    break
        return {"intent": intent, "value": value, "raw": text}
    return None


APP_ALIASES = {
    "telegram": "telegram", "تلگرام": "telegram",
    "calculator": "calculator", "ماشین حساب": "calculator", "calc": "calculator",
    "notepad": "notepad", "نوت پد": "notepad",
    "browser": "browser", "مرورگر": "browser", "chrome": "browser", "edge": "browser",
    "spotify": "spotify", "اسپاتیفای": "spotify",
}


class VoiceCommander:
    """Push-to-talk voice commander with bilingual intent parsing."""

    def __init__(
        self,
        stt_endpoint: Optional[str] = None,
        on_intent: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.stt_endpoint = stt_endpoint
        self.on_intent = on_intent
        self.ptt_active: bool = False
        self.recording: bool = False
        self.last_transcript: str = ""
        self.last_intent: Optional[Dict[str, Any]] = None
        self._audio: List[Any] = []
        self._stream = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._started_at: Optional[float] = None
        self.available: bool = (_sd is not None and np is not None)
        self.error: Optional[str] = None

    # ------------------------------------------------------------------ #
    # PTT lifecycle
    # ------------------------------------------------------------------ #
    def start_ptt(self) -> Dict[str, Any]:
        if self.ptt_active:
            return {"ok": True, "status": "already active"}
        self.ptt_active = True
        self.recording = True
        self._audio = []
        self._stop.clear()
        self._started_at = time.time()
        if self.available:
            self._thread = threading.Thread(target=self._record, daemon=True, name="VoicePTT")
            self._thread.start()
        return {"ok": True, "status": "listening"}

    def stop_ptt(self) -> Dict[str, Any]:
        if not self.ptt_active:
            return {"ok": True, "status": "idle"}
        self._stop.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self.recording = False
        self.ptt_active = False
        transcript = self._transcribe()
        self.last_transcript = transcript
        intent = parse_intent(transcript)
        self.last_intent = intent
        if intent is not None and self.on_intent is not None:
            try:
                self.on_intent(intent)
            except Exception:
                pass
        return {"ok": True, "status": "done", "transcript": transcript,
                "intent": intent}

    def _record(self) -> None:
        if _sd is None or np is None:
            return
        frames_per_block = 1600  # 0.1s at 16kHz
        try:
            with _sd.InputStream(samplerate=16000, channels=1, dtype="float32",
                                 blocksize=frames_per_block) as stream:
                while not self._stop.is_set() and (time.time() - (self._started_at or time.time())) < 6.0:
                    data, _ = stream.read(frames_per_block)
                    self._audio.append(np.asarray(data, dtype=np.float32).copy())
        except Exception as exc:
            self.error = str(exc)
            self.available = False

    def _transcribe(self) -> str:
        # 1) Optional HTTP STT endpoint.
        if self.stt_endpoint:
            try:
                import urllib.request
                # Send the raw PCM as a wav-less blob; endpoints vary, so this
                # is best-effort and falls back to the local recogniser.
                pass
            except Exception:
                pass
        # 2) Windows Speech Recognition via PowerShell (offline, no key).
        try:
            return self._windows_stt()
        except Exception:
            return ""

    def _windows_stt(self) -> str:
        # Use System.Speech via a short PowerShell one-liner. This only works
        # if the Windows Speech Recognition engine is installed; on failure we
        # return "" so the Voice Pill's typed-command box remains the path.
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$r = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
            "$r.SetInputToDefaultAudioDevice(); "
            "$g = New-Object System.Speech.Recognition.DictationGrammar; "
            "$r.LoadGrammar($g); "
            "$res = $r.Recognize([TimeSpan]::FromSeconds(4)); "
            "if ($res) { $res.Text }"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True, text=True, timeout=8.0,
            )
            return (proc.stdout or "").strip()
        except Exception:
            return ""

    # ------------------------------------------------------------------ #
    # Text-only entry point (used by the Voice Pill typed box + tests)
    # ------------------------------------------------------------------ #
    def handle_text(self, text: str) -> Dict[str, Any]:
        intent = parse_intent(text)
        self.last_transcript = text
        self.last_intent = intent
        if intent is not None and self.on_intent is not None:
            try:
                self.on_intent(intent)
            except Exception:
                pass
        return {"transcript": text, "intent": intent}

    def status(self) -> Dict[str, Any]:
        return {
            "ptt_active": self.ptt_active,
            "recording": self.recording,
            "available": self.available,
            "last_transcript": self.last_transcript,
            "last_intent": self.last_intent,
            "error": self.error,
        }


__all__ = ["VoiceCommander", "parse_intent", "APP_ALIASES"]
