/**
 * Procedural UI sound engine - zero dependencies, pure Web Audio API.
 *
 * Every sound is synthesised on the fly (no audio assets), which keeps the
 * overlay tiny and lets us shape the envelopes precisely:
 *
 *   playHover()      ultra-subtle glass tick (1800 Hz, 18 ms)
 *   playClick()      crisp visionOS-style resonant pop (600 -> 1200 Hz, 45 ms)
 *   playLock()       descending two-tone harmonic chord
 *   playUnlock()     ascending two-tone harmonic chord
 *   playClapWake()   warm futuristic shimmer (double-clap wake)
 *   playClapSleep()  warm descending shimmer (double-clap sleep)
 *   playPresence()   soft presence tone (a hand entered the frame)
 *
 * The engine is muted globally with `setSoundFxEnabled(false)`; the choice is
 * persisted by the backend in `config/settings.json` (`sound_fx_enabled`).
 */

export type SoundFxName =
  | 'hover'
  | 'click'
  | 'lock'
  | 'unlock'
  | 'clapWake'
  | 'clapSleep'
  | 'presence'
  | 'grab'
  | 'drop'
  | 'windowSnap'
  | 'calibrateStep'
  | 'voiceStart'
  | 'voiceEnd'

let ctx: AudioContext | null = null
let master: GainNode | null = null
let enabled = true

/** Enable / mute the whole sound engine. */
export function setSoundFxEnabled(value: boolean): void {
  enabled = !!value
}

/** Current mute state. */
export function isSoundFxEnabled(): boolean {
  return enabled
}

/**
 * Create (or resume) the shared AudioContext.
 * Browsers start a context in "suspended" state until a user gesture
 * happens, so call `resumeAudio()` from a pointer/key handler.
 */
export function audioContext(): AudioContext | null {
  if (typeof window === 'undefined') return null
  const Ctor: typeof AudioContext | undefined =
    window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!Ctor) return null
  if (!ctx) {
    try {
      ctx = new Ctor()
    } catch {
      return null
    }
    master = ctx.createGain()
    master.gain.value = 0.85
    master.connect(ctx.destination)
  }
  if (ctx.state === 'suspended') {
    try {
      void ctx.resume()
    } catch {
      /* ignore - the next gesture will resume it */
    }
  }
  return ctx
}

/** Resume a suspended context (call from a user gesture handler). */
export function resumeAudio(): void {
  const ac = audioContext()
  if (ac && ac.state === 'suspended') {
    try {
      void ac.resume()
    } catch {
      /* ignore */
    }
  }
}

interface ToneOptions {
  freq: number
  /** Optional pitch envelope end frequency. */
  freqEnd?: number
  type?: OscillatorType
  /** Duration in seconds. */
  dur: number
  /** Peak gain (0..1). */
  gain?: number
  /** Delay relative to "now", in seconds. */
  delay?: number
  /** Attack time in seconds. */
  attack?: number
  filter?: { type: BiquadFilterType; freq: number; q?: number }
}

/** Schedule a single shaped oscillator voice. */
function tone(opts: ToneOptions): void {
  if (!enabled) return
  const ac = audioContext()
  if (!ac || !master) return

  const start = ac.currentTime + (opts.delay || 0)
  const dur = Math.max(0.01, opts.dur)
  const peak = Math.max(0.0002, opts.gain ?? 0.05)
  const attack = Math.max(0.001, opts.attack ?? 0.004)

  const osc = ac.createOscillator()
  const gain = ac.createGain()

  osc.type = opts.type || 'sine'
  osc.frequency.setValueAtTime(Math.max(1, opts.freq), start)
  if (opts.freqEnd !== undefined) {
    osc.frequency.exponentialRampToValueAtTime(Math.max(1, opts.freqEnd), start + dur)
  }

  gain.gain.setValueAtTime(0.0001, start)
  gain.gain.exponentialRampToValueAtTime(peak, start + attack)
  gain.gain.exponentialRampToValueAtTime(0.0001, start + dur)

  let tail: AudioNode = osc
  if (opts.filter) {
    const filter = ac.createBiquadFilter()
    filter.type = opts.filter.type
    filter.frequency.value = opts.filter.freq
    if (opts.filter.q !== undefined) filter.Q.value = opts.filter.q
    tail.connect(filter)
    tail = filter
  }
  tail.connect(gain)
  gain.connect(master)

  osc.start(start)
  osc.stop(start + dur + 0.03)
}

/** Schedule a short filtered noise burst (the "air" of a clap / a snap). */
function noiseBurst(dur: number, gain: number, freq: number, delay = 0): void {
  if (!enabled) return
  const ac = audioContext()
  if (!ac || !master) return

  const start = ac.currentTime + delay
  const frames = Math.max(1, Math.floor(ac.sampleRate * dur))
  const buffer = ac.createBuffer(1, frames, ac.sampleRate)
  const data = buffer.getChannelData(0)
  for (let i = 0; i < frames; i += 1) {
    const decay = Math.pow(1 - i / frames, 2.4)
    data[i] = (Math.random() * 2 - 1) * decay
  }
  const src = ac.createBufferSource()
  src.buffer = buffer

  const filter = ac.createBiquadFilter()
  filter.type = 'bandpass'
  filter.frequency.value = freq
  filter.Q.value = 0.9

  const g = ac.createGain()
  g.gain.setValueAtTime(Math.max(0.0002, gain), start)
  g.gain.exponentialRampToValueAtTime(0.0001, start + dur)

  src.connect(filter)
  filter.connect(g)
  g.connect(master)
  src.start(start)
  src.stop(start + dur + 0.02)
}

/** Ultra-subtle, soft high-tech glass tick. */
export function playHover(): void {
  tone({ freq: 1800, type: 'triangle', dur: 0.018, gain: 0.016, attack: 0.002 })
  tone({ freq: 2700, type: 'sine', dur: 0.014, gain: 0.008, attack: 0.002, delay: 0.002 })
}

/** Crisp visionOS-style resonant pop. */
export function playClick(): void {
  tone({ freq: 600, freqEnd: 1200, type: 'sine', dur: 0.045, gain: 0.075, attack: 0.002 })
  tone({ freq: 2400, type: 'triangle', dur: 0.016, gain: 0.022, attack: 0.001 })
  noiseBurst(0.014, 0.018, 3200)
}

/** Descending two-tone harmonic chord (tracking locked / disabled). */
export function playLock(): void {
  tone({ freq: 880, type: 'sine', dur: 0.085, gain: 0.05 })
  tone({ freq: 587.33, type: 'sine', dur: 0.16, gain: 0.045, delay: 0.06 })
  tone({ freq: 293.66, type: 'triangle', dur: 0.2, gain: 0.016, delay: 0.06 })
}

/** Ascending two-tone harmonic chord (tracking unlocked / enabled). */
export function playUnlock(): void {
  tone({ freq: 587.33, type: 'sine', dur: 0.085, gain: 0.05 })
  tone({ freq: 880, type: 'sine', dur: 0.17, gain: 0.048, delay: 0.06 })
  tone({ freq: 1174.66, type: 'triangle', dur: 0.13, gain: 0.014, delay: 0.06 })
}

/** Warm futuristic shimmer - the tracker woke up. */
export function playClapWake(): void {
  tone({ freq: 523.25, type: 'sine', dur: 0.42, gain: 0.045, attack: 0.03 })
  tone({ freq: 659.25, type: 'sine', dur: 0.46, gain: 0.036, delay: 0.055, attack: 0.04 })
  tone({ freq: 987.77, type: 'sine', dur: 0.5, gain: 0.026, delay: 0.11, attack: 0.05 })
  noiseBurst(0.22, 0.012, 5200, 0.02)
}

/** Warm descending shimmer - the tracker went to sleep. */
export function playClapSleep(): void {
  tone({ freq: 987.77, type: 'sine', dur: 0.3, gain: 0.034, attack: 0.02 })
  tone({ freq: 659.25, type: 'sine', dur: 0.36, gain: 0.03, delay: 0.07, attack: 0.03 })
  tone({ freq: 392, type: 'sine', dur: 0.52, gain: 0.024, delay: 0.14, attack: 0.05 })
  noiseBurst(0.26, 0.009, 2200, 0.03)
}

/** Soft presence tone - a hand just entered the camera frame. */
export function playPresence(): void {
  tone({ freq: 440, type: 'sine', dur: 0.13, gain: 0.03, attack: 0.012 })
  tone({ freq: 880, type: 'sine', dur: 0.09, gain: 0.012, delay: 0.02, attack: 0.01 })
}

/** Air Clipboard grab - a magnetically "sucking" the text off the screen. */
export function playGrab(): void {
  tone({ freq: 320, freqEnd: 880, type: 'triangle', dur: 0.11, gain: 0.05, attack: 0.004 })
  tone({ freq: 1760, type: 'sine', dur: 0.05, gain: 0.02, delay: 0.09 })
  noiseBurst(0.05, 0.014, 2600, 0.0)
}

/** Air Clipboard drop - the text is released back into the window. */
export function playDrop(): void {
  tone({ freq: 880, freqEnd: 320, type: 'triangle', dur: 0.13, gain: 0.05, attack: 0.004 })
  tone({ freq: 1320, type: 'sine', dur: 0.06, gain: 0.016, delay: 0.005 })
  noiseBurst(0.06, 0.012, 1800, 0.01)
}

/** Spatial window snap - a crisp metallic "clack" with a glassy tail. */
export function playWindowSnap(): void {
  tone({ freq: 1400, freqEnd: 700, type: 'square', dur: 0.05, gain: 0.028 })
  tone({ freq: 2200, type: 'sine', dur: 0.07, gain: 0.018, delay: 0.03 })
  noiseBurst(0.045, 0.022, 4200)
}

/** Calibration wizard - a friendly ascending tick per completed step. */
export function playCalibrateStep(): void {
  tone({ freq: 660, type: 'sine', dur: 0.08, gain: 0.038 })
  tone({ freq: 990, type: 'sine', dur: 0.11, gain: 0.03, delay: 0.075 })
  tone({ freq: 1320, type: 'sine', dur: 0.09, gain: 0.016, delay: 0.15 })
}

/** Push-to-talk engaged - the mic opens with a soft inhale. */
export function playVoiceStart(): void {
  tone({ freq: 330, freqEnd: 660, type: 'sine', dur: 0.16, gain: 0.04, attack: 0.02 })
  noiseBurst(0.14, 0.008, 1600, 0.02)
}

/** Push-to-talk released - a gentle descending "sent" chime. */
export function playVoiceEnd(): void {
  tone({ freq: 660, freqEnd: 330, type: 'sine', dur: 0.18, gain: 0.035, attack: 0.01 })
  tone({ freq: 1320, type: 'sine', dur: 0.08, gain: 0.014, delay: 0.01 })
}

/** Play a sound by name (handy for event-driven call sites). */
export function playSound(name: SoundFxName): void {
  switch (name) {
    case 'hover':
      playHover()
      break
    case 'click':
      playClick()
      break
    case 'lock':
      playLock()
      break
    case 'unlock':
      playUnlock()
      break
    case 'clapWake':
      playClapWake()
      break
    case 'clapSleep':
      playClapSleep()
      break
    case 'presence':
      playPresence()
      break
    case 'grab':
      playGrab()
      break
    case 'drop':
      playDrop()
      break
    case 'windowSnap':
      playWindowSnap()
      break
    case 'calibrateStep':
      playCalibrateStep()
      break
    case 'voiceStart':
      playVoiceStart()
      break
    case 'voiceEnd':
      playVoiceEnd()
      break
    default:
      break
  }
}
