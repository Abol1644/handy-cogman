"""Double-clap detector: an audio wake/sleep trigger for the gesture engine.

The detector listens to the default microphone on a lightweight daemon thread
and fires ``on_double_clap`` when two sharp acoustic transients ("claps")
happen close enough together in time.

Design notes
------------
A clap is a *broadband, impulsive* transient, so the detector combines four
complementary cues. Ordinary speech and room noise fail at least one of them:

1. **Energy ratio** - block RMS compared against a slowly adapting noise
   floor. A clap is a sudden burst of energy well above the ambience.
2. **Crest factor** - peak amplitude over RMS. A clap concentrates its energy
   into a very short spike, so the peak dwarfs the average.
3. **Attack (rise)** - the block must be much louder than the *previous*
   block. Claps have a near-instantaneous attack; vowels and steady noise do
   not.
4. **Broadband snap** - the fraction of spectral energy above 2 kHz. A hand
   slap has a bright, wideband "snap"; voiced speech concentrates its energy
   below 1 kHz. A zero-crossing-rate sanity bound additionally rejects
   low-frequency rumble, which is not a clap.

**Double-clap logic** - two transients separated by ``min_gap`` ..
``max_gap`` seconds trigger the callback. A ``cooldown`` afterwards
prevents machine-gun clapping from spamming the toggle.

**Graceful degradation** - if ``sounddevice``/``numpy`` are missing or the
machine has no microphone, the detector reports ``available == False`` and
simply never fires. It never raises into the main loop.

The pure DSP part (:meth:`ClapDetector.feed_block`) is fully decoupled from
the hardware so it can be unit-tested with synthetic waveforms.
"""
from __future__ import annotations

import threading
import time
from typing import Callable, List, Optional

try:  # numpy is already a hard dependency of the project, but stay defensive.
    import numpy as np
except Exception:  # pragma: no cover - numpy missing is a broken install
    np = None  # type: ignore[assignment]

try:
    import sounddevice as _sd
except Exception:  # pragma: no cover - optional dependency
    _sd = None  # type: ignore[assignment]


# Default tuning. These values are deliberately conservative: a missed clap
# is annoying, a false positive (sleeping the tracker mid-work) is worse.
DEFAULT_SAMPLE_RATE = 16000
DEFAULT_BLOCK_MS = 20
DEFAULT_MIN_GAP = 0.18
DEFAULT_MAX_GAP = 0.65
DEFAULT_COOLDOWN = 1.5

# A clap must be at least this many times louder than the noise floor.
DEFAULT_ENERGY_RATIO = 5.0
# Peak / RMS of the block. Noise and voiced speech sit lower.
DEFAULT_CREST = 2.0
# Fraction of spectral energy above HF_CUTOFF_HZ (the "snap" of a clap).
DEFAULT_HF_RATIO = 0.12
# The block must be this much louder than the *previous* block (sharp attack).
DEFAULT_RISE = 1.5
# Absolute RMS floor so a silent room never produces "claps".
DEFAULT_MIN_RMS = 0.004
# Initial value of the adaptive noise floor.
DEFAULT_NOISE_FLOOR = 0.01
# How fast the noise floor follows the ambient level.
NOISE_FLOOR_ALPHA = 0.05
# Spectral split used for the broadband-snap test.
HF_CUTOFF_HZ = 2000.0
# A block whose energy is almost entirely sub-100 Hz is rumble, not a clap.
DEFAULT_MAX_ZCR = 0.60
DEFAULT_MIN_ZCR = 0.02


class ClapDetector:
    """Detects a double clap (two sharp transients) from microphone audio.

    Parameters
    ----------
    on_double_clap:
        Optional callback invoked with no arguments when a double clap is
        detected. It is called on the detector thread, so it must be cheap
        and thread safe.
    sample_rate / block_ms:
        Capture geometry. 16 kHz / 20 ms is plenty for transients and keeps
        the CPU cost negligible.
    min_gap / max_gap:
        Valid window between the first and the second clap.
    cooldown:
        Minimum time between two *fired* double claps.
    """

    def __init__(
        self,
        on_double_clap: Optional[Callable[[], None]] = None,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        block_ms: int = DEFAULT_BLOCK_MS,
        min_gap: float = DEFAULT_MIN_GAP,
        max_gap: float = DEFAULT_MAX_GAP,
        cooldown: float = DEFAULT_COOLDOWN,
        energy_ratio: float = DEFAULT_ENERGY_RATIO,
        crest_threshold: float = DEFAULT_CREST,
        hf_ratio_threshold: float = DEFAULT_HF_RATIO,
        rise_threshold: float = DEFAULT_RISE,
        min_rms: float = DEFAULT_MIN_RMS,
        max_zcr: float = DEFAULT_MAX_ZCR,
        min_zcr: float = DEFAULT_MIN_ZCR,
        device: Optional[int] = None,
    ) -> None:
        self.on_double_clap = on_double_clap
        self.sample_rate = int(sample_rate)
        self.block_ms = int(block_ms)
        self.min_gap = float(min_gap)
        self.max_gap = float(max_gap)
        self.cooldown = float(cooldown)
        self.energy_ratio = float(energy_ratio)
        self.crest_threshold = float(crest_threshold)
        self.hf_ratio_threshold = float(hf_ratio_threshold)
        self.rise_threshold = float(rise_threshold)
        self.min_rms = float(min_rms)
        self.max_zcr = float(max_zcr)
        self.min_zcr = float(min_zcr)
        self.device = device

        # Adaptive state.
        self._noise_floor = DEFAULT_NOISE_FLOOR
        self._prev_rms = DEFAULT_NOISE_FLOOR
        self._clap_times: List[float] = []
        self._last_fire = 0.0
        self._lock = threading.Lock()

        # Live telemetry (consumed by the Debug Dashboard).
        self.peak_rms = 0.0
        self.blocks_seen = 0

        # Thread / capture state.
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._stream = None
        self.available = False
        self.error: Optional[str] = None
        self.last_event: Optional[str] = None  # "clap" | "double"

    # ------------------------------------------------------------------ #
    # Feature extraction (pure, testable)
    # ------------------------------------------------------------------ #
    @staticmethod
    def block_features(samples, sample_rate: int = DEFAULT_SAMPLE_RATE) -> dict:
        """Return per-block features: rms, peak, crest, zcr, hf_ratio."""
        if np is None:
            raise RuntimeError("numpy is required for clap detection")
        arr = np.asarray(samples, dtype=np.float64).ravel()
        if arr.size == 0:
            return {"rms": 0.0, "peak": 0.0, "crest": 0.0, "zcr": 0.0, "hf_ratio": 0.0}
        rms = float(np.sqrt(np.mean(np.square(arr))))
        peak = float(np.max(np.abs(arr)))
        crest = peak / rms if rms > 1e-9 else 0.0
        if arr.size > 1:
            signs = np.signbit(arr)
            zcr = float(np.count_nonzero(signs[1:] != signs[:-1]) / float(arr.size - 1))
        else:
            zcr = 0.0
        return {
            "rms": rms,
            "peak": peak,
            "crest": crest,
            "zcr": zcr,
            "hf_ratio": ClapDetector._hf_ratio(arr, sample_rate),
        }

    @staticmethod
    def _hf_ratio(arr, sample_rate: int = DEFAULT_SAMPLE_RATE) -> float:
        """Fraction of the block's energy above ``HF_CUTOFF_HZ``."""
        n = arr.size
        if n < 8:
            return 0.0
        windowed = arr * np.hanning(n)
        spectrum = np.fft.rfft(windowed)
        power = np.abs(spectrum) ** 2
        total = float(power.sum())
        if total <= 1e-12:
            return 0.0
        freqs = np.fft.rfftfreq(n, d=1.0 / float(sample_rate))
        high = power[freqs >= HF_CUTOFF_HZ].sum()
        return float(high / total)

    def is_clap(self, features: dict) -> bool:
        """Classify a block of features as a clap transient."""
        rms = float(features.get("rms", 0.0))
        if rms < self.min_rms:
            return False
        floor = max(self._noise_floor, 1e-6)
        if rms < floor * self.energy_ratio:
            return False
        if float(features.get("crest", 0.0)) < self.crest_threshold:
            return False
        if float(features.get("hf_ratio", 0.0)) < self.hf_ratio_threshold:
            return False
        prev = max(self._prev_rms, 1e-6)
        if rms < prev * self.rise_threshold:
            return False
        zcr = float(features.get("zcr", 0.5))
        if zcr < self.min_zcr or zcr > self.max_zcr:
            return False
        return True

    # ------------------------------------------------------------------ #
    # Streaming API
    # ------------------------------------------------------------------ #
    def feed_block(self, samples, now: Optional[float] = None) -> str:
        """Process one audio block.

        Returns ``"double"`` when a double clap just completed, ``"clap"``
        when a single transient was registered, and ``""`` otherwise.
        """
        if now is None:
            now = time.time()
        feats = self.block_features(samples, self.sample_rate)

        # The whole classification + state update runs under the lock so a
        # concurrent reset() can never interleave with it.
        with self._lock:
            self.blocks_seen += 1
            if feats["rms"] > self.peak_rms:
                self.peak_rms = feats["rms"]
            clap = self.is_clap(feats)
            if not clap:
                # Ambient noise: let the floor follow the room.
                self._noise_floor = (
                    (1.0 - NOISE_FLOOR_ALPHA) * self._noise_floor
                    + NOISE_FLOOR_ALPHA * feats["rms"]
                )
                self._prev_rms = feats["rms"]
                return ""

            self._prev_rms = feats["rms"]
            # NOTE: the noise floor is intentionally *not* updated on a clap,
            # otherwise a loud clap would raise the floor and hide the second
            # clap of the very same double-clap gesture.
            self._clap_times.append(now)
            # Drop stale claps so the window stays meaningful.
            self._clap_times = [t for t in self._clap_times if now - t <= self.max_gap]

            if len(self._clap_times) >= 2:
                first, last = self._clap_times[-2], self._clap_times[-1]
                gap = last - first
                if self.min_gap <= gap <= self.max_gap:
                    if (now - self._last_fire) >= self.cooldown:
                        self._last_fire = now
                        self._clap_times.clear()
                        self.last_event = "double"
                        fired = True
                    else:
                        fired = False
                elif gap < self.min_gap:
                    # Too early: this transient starts a brand new pair.
                    self._clap_times = [now]
                    fired = False
                else:
                    fired = False
            else:
                fired = False
            if not fired:
                self.last_event = "clap"

        # The callback runs OUTSIDE the lock: it may call back into the
        # detector (reset()) and must never deadlock.
        if fired:
            self._fire()
            return "double"
        return "clap"

    def _fire(self) -> None:
        cb = self.on_double_clap
        if cb is None:
            return
        try:
            cb()
        except Exception:  # noqa: BLE001 - a broken callback must not kill the thread
            pass

    def reset(self) -> None:
        """Clear the transient detection state (used by the self-tests)."""
        with self._lock:
            self._clap_times.clear()
            self._prev_rms = DEFAULT_NOISE_FLOOR
            self._noise_floor = DEFAULT_NOISE_FLOOR
            self._last_fire = 0.0
            self.last_event = None

    # ------------------------------------------------------------------ #
    # Microphone capture
    # ------------------------------------------------------------------ #
    def start(self) -> bool:
        """Start the background capture thread. Returns True when listening."""
        if self._thread is not None and self._thread.is_alive():
            return self.available
        if np is None or _sd is None:
            self.available = False
            self.error = "sounddevice/numpy unavailable"
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="ClapDetector")
        self._thread.start()
        return True

    def stop(self) -> None:
        """Stop the capture thread and release the microphone."""
        self._stop_event.set()
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self.available = False

    def _run(self) -> None:
        frames_per_block = max(1, int(self.sample_rate * self.block_ms / 1000))

        def callback(indata, _frames, _time_info, status):  # noqa: ANN001
            if status:  # pragma: no cover - only on underruns
                try:
                    print(f"[audio] stream status: {status}")
                except Exception:
                    pass
            if self._stop_event.is_set():
                return
            try:
                self.feed_block(np.asarray(indata, dtype=np.float64).ravel())
            except Exception:
                pass

        try:
            self._stream = _sd.InputStream(
                samplerate=self.sample_rate,
                blocksize=frames_per_block,
                channels=1,
                dtype="float32",
                callback=callback,
                device=self.device,
            )
            self._stream.start()
            self.available = True
            self.error = None
        except Exception as exc:  # noqa: BLE001 - no microphone / device in use
            self.available = False
            self.error = str(exc)
            self._stream = None
            return

        try:
            while not self._stop_event.wait(0.1):
                pass
        finally:
            try:
                if self._stream is not None:
                    self._stream.stop()
                    self._stream.close()
            except Exception:
                pass
            self._stream = None
            self.available = False

    # ------------------------------------------------------------------ #
    # Helpers for synthetic tests
    # ------------------------------------------------------------------ #
    @staticmethod
    def synth_clap(samples: int = 320, amplitude: float = 0.9,
                   burst: int = 16, decay: float = 0.7, seed: int = 1234) -> "np.ndarray":
        """Generate a synthetic sharp broadband transient (clap-like)."""
        rng = np.random.default_rng(seed)
        out = rng.normal(0.0, amplitude, samples)
        env = np.zeros(samples, dtype=np.float64)
        for i in range(min(burst, samples)):
            env[i] = decay ** i
        out = out * env
        return out + rng.normal(0.0, 0.002, samples)

    @staticmethod
    def synth_silence(samples: int = 320, amplitude: float = 0.002, seed: int = 99) -> "np.ndarray":
        """Generate a low-level ambient noise block."""
        rng = np.random.default_rng(seed)
        return rng.normal(0.0, amplitude, samples)

    @staticmethod
    def synth_voice(samples: int = 320, f0: float = 180.0, amplitude: float = 0.25,
                    seed: int = 7, sample_rate: int = DEFAULT_SAMPLE_RATE) -> "np.ndarray":
        """Generate a voiced-speech-like block (low-frequency, sustained)."""
        rng = np.random.default_rng(seed)
        t = np.arange(samples) / float(sample_rate)
        sig = np.sin(2 * np.pi * f0 * t) + 0.3 * np.sin(2 * np.pi * 2 * f0 * t)
        return amplitude * sig + rng.normal(0.0, 0.002, samples)


__all__ = ["ClapDetector"]
