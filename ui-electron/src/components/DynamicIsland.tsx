import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'

const SAVED_TOAST_MS = 2600

export default function DynamicIsland({ state, connected, t, lang, onToggleLang, handHoverId }: any) {
  const mode = state?.mode || 'STANDBY'
  const volume = state?.volume?.value ?? 0
  const brightness = state?.brightness?.value ?? 0
  const autoLock = state?.auto_lock_remaining ?? 0
  const isControl = mode === 'CONTROL'
  const hands = state?.hands?.length || 0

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

  const badgeText =
    mode === 'CONTROL' ? t.status.control
    : mode === 'DOCK' ? t.status.dock
    : mode === 'SHUTTER' ? t.status.shutter
    : mode === 'SHUTDOWN_COUNTDOWN' ? t.status.shutdown
    : t.status.standby

  return (
    <div className="pointer-events-none fixed inset-x-0 top-0 z-50 flex flex-col items-center">
      {/* Crisp status capsule at the very top edge */}
      <motion.div
        layout
        className="glass-panel mt-2 flex items-center gap-3 rounded-full px-5 py-2"
      >
        <span className={`h-2.5 w-2.5 rounded-full ${connected ? 'bg-emerald-400 animate-pulse' : 'bg-red-500'}`} />
        <span className="text-[11px] font-medium tracking-widest text-white/70">
          {connected ? t.status.connected : t.status.offline}
        </span>
        <span className="text-[11px] text-cyan-300/90">
          {hands > 0 ? `${hands} ${hands > 1 ? t.status.hands : t.status.hand}` : t.status.noHand}
        </span>
        <span className="text-[11px] font-semibold text-white/90">{badgeText}</span>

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

      {/* Control Mode neon equalizer HUD */}
      {isControl && (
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
      {shutterStatus && toastVisible && (
        <motion.div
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
    </div>
  )
}
