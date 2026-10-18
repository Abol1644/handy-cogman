"""Windows system control wrappers (audio volume + display brightness)."""
from __future__ import annotations

import threading
import time
from typing import Optional

try:
    from pycaw.pycaw import AudioUtilities
except Exception:  # pragma: no cover - import guard
    AudioUtilities = None  # type: ignore

try:
    import screen_brightness_control as sbc
except Exception:  # pragma: no cover - import guard
    sbc = None  # type: ignore


class AudioController:
    """Master audio volume control via pycaw (throttled)."""

    def __init__(self) -> None:
        self._device = None
        self._endpoint = None
        self._available = False
        self._error: Optional[str] = None
        self._last_set: Optional[int] = None
        self._init()

    def _init(self) -> None:
        try:
            if AudioUtilities is None:
                raise RuntimeError("pycaw not available")
            device = AudioUtilities.GetSpeakers()
            self._device = device
            self._endpoint = device.EndpointVolume
            self._available = True
        except Exception as exc:  # noqa: BLE001
            self._available = False
            self._error = str(exc)

    @property
    def available(self) -> bool:
        return self._available

    @property
    def error(self) -> Optional[str]:
        return self._error

    def get_volume(self) -> int:
        """Return current master volume as 0-100 int. Returns -1 on failure."""
        if not self._available or self._endpoint is None:
            return -1
        try:
            scalar = float(self._endpoint.GetMasterVolumeLevelScalar())
            return int(round(scalar * 100.0))
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)
            self._available = False
            return -1

    def set_volume(self, value: int) -> bool:
        """Set master volume (0-100), only if changed by >=2%. True if applied."""
        if not self._available or self._endpoint is None:
            return False
        try:
            v = max(0, min(100, int(value)))
            if self._last_set is not None and abs(v - self._last_set) < 2:
                return False
            self._endpoint.SetMasterVolumeLevelScalar(v / 100.0, None)
            self._last_set = v
            return True
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)
            self._available = False
            return False

    def get_mute(self) -> bool:
        if not self._available or self._endpoint is None:
            return False
        try:
            return bool(self._endpoint.GetMute())
        except Exception:
            return False

    def set_mute(self, mute: bool) -> bool:
        if not self._available or self._endpoint is None:
            return False
        try:
            self._endpoint.SetMute(bool(mute), None)
            return True
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)
            return False


class BrightnessController:
    """Screen brightness control with a non-blocking background worker."""

    def __init__(self) -> None:
        self._available = False
        self._error: Optional[str] = None
        self._monitor = None
        self._current: int = -1
        self._last_applied: Optional[int] = None
        self._pending: Optional[int] = None
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._init()

    def _init(self) -> None:
        try:
            if sbc is None:
                raise RuntimeError("screen-brightness-control not available")
            monitors = sbc.list_monitors()
            self._monitor = monitors[0] if monitors else None
            if self._monitor:
                vals = sbc.get_brightness(display=self._monitor)
            else:
                vals = sbc.get_brightness()
            if isinstance(vals, (list, tuple)):
                initial = int(round(sum(vals) / len(vals))) if vals else 0
            else:
                initial = int(round(vals))
            self._current = initial
            self._last_applied = initial
            self._available = True
            self._start_worker()
        except Exception as exc:  # noqa: BLE001
            self._available = False
            self._error = str(exc)

    def _start_worker(self) -> None:
        self._thread = threading.Thread(target=self._worker, daemon=True, name="BrightnessWorker")
        self._thread.start()

    def _worker(self) -> None:
        while not self._stop_event.is_set():
            with self._cond:
                self._cond.wait(timeout=0.05)
                value = self._pending
                self._pending = None
            if value is None:
                continue
            if self._last_applied is not None and abs(value - self._last_applied) < 2:
                continue
            try:
                if self._monitor:
                    sbc.set_brightness(value, display=self._monitor)
                else:
                    sbc.set_brightness(value)
                self._last_applied = value
                self._current = value
            except Exception as exc:  # noqa: BLE001
                self._error = str(exc)

    @property
    def available(self) -> bool:
        return self._available

    @property
    def error(self) -> Optional[str]:
        return self._error

    @property
    def monitor(self):
        return self._monitor

    @property
    def current(self) -> int:
        return self._current

    def get_brightness(self) -> int:
        """Return cached brightness (non-blocking)."""
        if not self._available:
            return -1
        return int(self._current)

    def set_brightness(self, value: int) -> bool:
        """Queue brightness update if changed by >=2%. Non-blocking."""
        if not self._available:
            return False
        v = max(0, min(100, int(value)))
        with self._cond:
            if self._last_applied is None or abs(v - self._last_applied) >= 2:
                self._pending = v
                self._cond.notify()
                return True
        return False

    def close(self) -> None:
        self._stop_event.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
