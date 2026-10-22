import React, { useEffect, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { playClapSleep, playClapWake, playLock, playPresence, playUnlock } from '../utils/soundFx'

const SAVED_TOAST_MS = 2600
const PRESENCE_MS = 950
const CLAP_WAVE_MS = 1500

export default function DynamicIsland({ state, connected, t, lang, onToggleLang, handHoverId, send }: any) {
  const mode = state?.mode || 'STANDBY'
  const volume = state?.volume?.value ?? 0
  const brightness = state?.brightness?.value ?? 0
  const autoLock = state?.auto_lock_remaining ?? 0
  const isControl = mode === 'CONTROL'
  const hands = state?.hands?.length || 0

  // v2.0: master tracking state (double clap / Alt+C / tray).
  const visionEnabled = state?.vision_enabled !== false
  const clapEvent = state?.clap_event || null
  // v2.0: UI sound FX mute state (persisted in config/settings.json).
  const soundFxEnabled = state?.settings?.sound_fx_enabled !== false

  // "GESTURE BOUND" confirmation. The Shutter Studio panel unmounts as soon as
  // the capture succeeds, so this toast lives here (always mounted) to survive
  // that unmount.
  const shutterStatus: string = state?.shutter?.status || ''
  const [toastVisible, setToastVisible] = useState(false)

  useEffect(() => {
    if (!shutterStatus) {
      setToastVisible(false)
      return
    }
    setToastVisible(true)
    const timer = setTimeout(() => setToastVisible(false), SAVED_TOAST_MS)
    return () => clearTimeout(timer)
  }, [shutterStatus])

  const toastText = shutterStatus === 'SAVED!' ? t.shutter.saved : shutterStatus

  // ------------------------------------------------------------------ //
  // Hand presence: rising edge when the first hand enters the frame.
  // ------------------------------------------------------------------ //
  const prevHandsRef = useRef(0)
  const [presenceKey, setPresenceKey] = useState(0)
  const [presenceVisible, setPresenceVisible] = useState(false)

  useEffect(() => {
    const was = prevHandsRef.current
    prevHandsRef.current = hands
    if (was === 0 && hands >= 1) {
      setPresenceKey((k) => k + 1)
      setPresenceVisible(true)
      playPresence()
      const timer = setTimeout(() => setPresenceVisible(false), PRESENCE_MS)
      return () => clearTimeout(timer)
    }
  }, [hands])

  // ------------------------------------------------------------------ //
  // Double-clap wake / sleep wave.
  // The backend re-sends the same `clap_event` object every frame, so the
  // effect MUST depend on the primitive id - otherwise it would re-run on
  // every frame and the auto-hide timer would be cancelled immediately.
  // ------------------------------------------------------------------ //
  const clapId = clapEvent?.id ?? 0
  const prevClapIdRef = useRef(0)
  const [clapWave, setClapWave] = useState<{ type: 'wake' | 'sleep'; key: number } | null>(null)

  useEffect(() => {
    if (!clapId || clapId === prevClapIdRef.current) return
    prevClapIdRef.current = clapId
    const type: 'wake' | 'sleep' = clapEvent?.type === 'sleep' ? 'sleep' : 'wake'
    setClapWave({ type, key: clapId })
    if (type === 'wake') playClapWake()
    else playClapSleep()
    const timer = setTimeout(() => setClapWave(null), CLAP_WAVE_MS)
    return () => clearTimeout(timer)
  }, [clapId])

  // ------------------------------------------------------------------ //
  // Control-mode lock / unlock ticks.
  // ------------------------------------------------------------------ //
  const locked = state?.volume?.locked !== false
  const prevLockedRef = useRef(locked)
  useEffect(() => {
    if (prevLockedRef.current === locked) return
    prevLockedRef.current = locked
    if (locked) playLock()
    else playUnlock()
  }, [locked])

  const badgeText = !visionEnabled
    ? t.status.sleeping
    : mode === 'CONTROL'
      ? t.status.control
      : mode === 'DOCK'
        ? t.status.dock
        : mode === 'SHUTTER'
          ? t.status.shutter
          : mode === 'SHUTDOWN_COUNTDOWN'
            ? t.status.shutdown
            : mode === 'WINDOW'
              ? t.window.title
              : mode === 'CLIPBOARD'
                ? t.clipboard.title
                : mode === 'CALIBRATION'
                  ? t.calibration.title
                  : mode === 'VOICE'
                    ? t.voice.title
                    : mode === 'DEBUG'
                      ? t.debug.title
                      : t.status.standby

  return (
    <div className="pointer-events-none fixed inset-x-0 top-0 z-50 flex flex-col items-center">
      <div className="relative mt-2 flex items-center justify-center">
        {/* --- Hand-entry ripple (0 -> 1 hands) ------------------------- */}
        <AnimatePresence>
          {presenceVisible && (
            <motion.div
              key={presenceKey}
              className="pointer-events-none absolute left-1/2 top-1/2 z-0 h-32 w-32 -translate-x-1/2 -translate-y-1/2 rounded-full"
              initial={{ scale: 0.3, opacity: 0.9 }}
              animate={{ scale: 2.6, opacity: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.9, ease: 'easeOut' }}
              style={{
                background:
                  'radial-gradient(circle, rgba(34,211,238,0.55) 0%, rgba(16,185,129,0.26) 45%, rgba(0,0,0,0) 70%)',
              }}
            />
          )}
        </AnimatePresence>

        {/* --- Double-clap wake / sleep wave ---------------------------- */}
        <AnimatePresence>
          {clapWave && (
            <motion.div
              key={clapWave.key}
              className={`pointer-events-none absolute left-1/2 top-1/2 z-0 h-28 w-[520px] -translate-x-1/2 -translate-y-1/2 rounded-full ${
                clapWave.type === 'wake' ? 'border-cyan-300/70' : 'border-indigo-300/60'
              }`}
              initial={{ scale: 0.25, opacity: 0.85 }}
              animate={{ scale: 1.6, opacity: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 1.4, ease: 'easeOut' }}
              style={{
                background:
                  clapWave.type === 'wake'
                    ? 'radial-gradient(ellipse, rgba(34,211,238,0.32) 0%, rgba(34,211,238,0) 65%)'
                    : 'radial-gradient(ellipse, rgba(129,140,248,0.28) 0%, rgba(129,140,248,0) 65%)',
              }}
            />
          )}
        </AnimatePresence>

        {/* visionOS obsidian island */}
        <motion.div
          layout
          animate={{ scale: presenceVisible ? [1, 1.055, 1] : 1 }}
          transition={{ duration: 0.55, ease: 'easeOut' }}
          className={`glass-island relative z-10 flex items-center gap-2 rounded-full px-4 py-2 ${
            visionEnabled ? '' : 'opacity-70'
          }`}
        >
          <span
            className={`h-2.5 w-2.5 rounded-full ${
              !visionEnabled
                ? 'bg-indigo-300'
                : connected
                  ? 'bg-emerald-400 animate-pulse'
                  : 'bg-red-500'
            }`}
          />
          <span className="text-[11px] font-medium tracking-widest text-white/70">
            {!visionEnabled ? t.status.sleeping : connected ? t.status.connected : t.status.offline}
          </span>

          {/* Sleeping moon / zzz indicator while the tracker is asleep */}
          {!visionEnabled && (
            <span className="flex items-center gap-1 text-[11px] font-semibold text-indigo-200">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M20 14.5A8.5 8.5 0 1 1 9.5 4a6.8 6.8 0 0 0 10.5 10.5Z"
                  fill="currentColor"
                  opacity="0.9"
                />
              </svg>
              zzz
            </span>
          )}

          <span className="text-[11px] text-cyan-300/90">
            {hands > 0 ? `${hands} ${hands > 1 ? t.status.hands : t.status.hand}` : t.status.noHand}
          </span>
          <span className="text-[11px] font-semibold text-white/90">{badgeText}</span>

          {/* Help / Tutorial */}
          <button
            data-interactive="true"
            data-id="tutorial-help"
            data-hand-hover={handHoverId === 'tutorial-help'}
            onClick={() => send && send({ action: 'start_tutorial' })}
            title="?"
            className="pointer-events-auto rounded-full h-6 w-6 flex items-center justify-center text-[11px] font-bold bg-white/10 text-white/70 hover:text-white hover:bg-white/20"
          >
            ?
          </button>

          {/* Calibrate */}
          <button
            data-interactive="true"
            data-id="calibrate-quick"
            data-hand-hover={handHoverId === 'calibrate-quick'}
            onClick={() => send && send({ action: 'start_calibration' })}
            title="Calibrate"
            className="pointer-events-auto rounded-full p-1 text-white/70 hover:text-white"
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><circle cx="12" cy="12" r="3" /><path d="M12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4" /></svg>
          </button>

          {/* ---------------- Settings toggles ---------------- */}
          {/* UI sound FX mute (persisted as sound_fx_enabled) */}
          <button
            data-interactive="true"
            data-id="sound-toggle"
            data-hand-hover={handHoverId === 'sound-toggle'}
            onClick={() => send && send({ action: 'set_sound_fx', enabled: !soundFxEnabled })}
            title={`${t.settings.sound_fx_enabled}: ${soundFxEnabled ? t.settings.soundOn : t.settings.soundOff}`}
            className="pointer-events-auto rounded-full p-1 text-white/70 transition hover:text-white"
          >
            {soundFxEnabled ? (
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M11 5 6 9H3v6h3l5 4V5Z"
                  fill="currentColor"
                  opacity="0.9"
                />
                <path
                  d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                />
              </svg>
            ) : (
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M11 5 6 9H3v6h3l5 4V5Z" fill="currentColor" opacity="0.55" />
                <path
                  d="m16 9 5 6m0-6-5 6"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                />
              </svg>
            )}
          </button>

          {/* Master tracking toggle (same as a double clap / Alt+C) */}
          <button
            data-interactive="true"
            data-id="tracking-toggle"
            data-hand-hover={handHoverId === 'tracking-toggle'}
            onClick={() => send && send({ action: 'toggle_vision' })}
            title={t.settings.toggle}
            className="pointer-events-auto rounded-full p-1 text-white/70 transition hover:text-white"
          >
            {visionEnabled ? (
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <circle cx="12" cy="12" r="4" fill="currentColor" opacity="0.9" />
                <path
                  d="M12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6l1.4 1.4m10 10 1.4 1.4m0-12.8-1.4 1.4m-10 10L5.6 18.4"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                />
              </svg>
            ) : (
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M20 14.5A8.5 8.5 0 1 1 9.5 4a6.8 6.8 0 0 0 10.5 10.5Z"
                  fill="currentColor"
                  opacity="0.9"
                />
              </svg>
            )}
          </button>

          {/* Language switcher pill */}
          <button
            data-interactive="true"
            data-id="lang-toggle"
            data-hand-hover={handHoverId === 'lang-toggle'}
            onClick={onToggleLang}
            title={t.language.switch}
            className="lang-pill pointer-events-auto ml-1 px-2.5 py-0.5 text-[11px] font-semibold text-white"
          >
            {lang === 'en' ? 'فا' : 'EN'}
          </button>
        </motion.div>
      </div>

      {/* Control Mode neon equalizer HUD */}
      {isControl && visionEnabled && (
        <motion.div
          layoutId="control-hud"
          initial={{ opacity: 0, y: -12 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-panel mt-3 w-[420px] rounded-3xl p-4"
        >
          <div className="flex items-center gap-4">
            <div className="flex-1">
              <div className="mb-1 flex justify-between text-[11px] text-white/70">
                <span>{t.control.volume}</span>
                <span className="num-fa">{volume}%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-white/10">
                <motion.div
                  className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-emerald-400"
                  animate={{ width: `${volume}%` }}
                  transition={{ type: 'spring', stiffness: 200, damping: 30 }}
                />
              </div>
            </div>
            <div className="flex-1">
              <div className="mb-1 flex justify-between text-[11px] text-white/70">
                <span>{t.control.brightness}</span>
                <span className="num-fa">{brightness}%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-white/10">
                <motion.div
                  className="h-full rounded-full bg-gradient-to-r from-amber-300 to-orange-400"
                  animate={{ width: `${brightness}%` }}
                  transition={{ type: 'spring', stiffness: 200, damping: 30 }}
                />
              </div>
            </div>
          </div>
          <div className="mt-3 h-1 overflow-hidden rounded-full bg-white/10">
            <div
              className="h-full rounded-full bg-emerald-400"
              style={{ width: `${Math.max(0, Math.min(1, autoLock / 5)) * 100}%` }}
            />
          </div>
        </motion.div>
      )}

      {/* Transient gesture-bound confirmation (survives Shutter Studio unmount) */}
      <AnimatePresence>
        {shutterStatus && toastVisible && (
          <motion.div
            key="shutter-toast"
            dir={t.dir}
            initial={{ opacity: 0, y: -10, scale: 0.94 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.96 }}
            transition={{ type: 'spring', stiffness: 320, damping: 26 }}
            className="glass-chip pointer-events-none fixed left-1/2 top-[78px] z-[60] -translate-x-1/2 flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-semibold text-emerald-200 shadow-[0_0_30px_rgba(52,211,153,0.45)]"
          >
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-300" />
            {toastText}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Presence confirmation chip (hand entered the frame) */}
      <AnimatePresence>
        {presenceVisible && (
          <motion.div
            key={`presence-chip-${presenceKey}`}
            initial={{ opacity: 0, y: -8, scale: 0.92 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.96 }}
            transition={{ type: 'spring', stiffness: 340, damping: 24 }}
            className="glass-chip pointer-events-none fixed left-1/2 top-[78px] z-[60] -translate-x-1/2 flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-semibold text-cyan-100 shadow-[0_0_30px_rgba(34,211,238,0.45)]"
          >
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-300" />
            {t.status.presence}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
