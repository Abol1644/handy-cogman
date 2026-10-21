import React from 'react'
import { motion } from 'framer-motion'

export default function DynamicIsland({ state, connected, t, lang, onToggleLang, handHoverId }: any) {
  const mode = state?.mode || 'STANDBY'
  const volume = state?.volume?.value ?? 0
  const brightness = state?.brightness?.value ?? 0
  const autoLock = state?.auto_lock_remaining ?? 0
  const isControl = mode === 'CONTROL'
  const hands = state?.hands?.length || 0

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
        className="mt-2 flex items-center gap-3 rounded-full border border-white/10 bg-black/80 px-5 py-2 shadow-2xl backdrop-blur-2xl"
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
          className="mt-3 w-[420px] rounded-3xl border border-white/10 bg-black/70 p-4 shadow-2xl backdrop-blur-2xl"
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
    </div>
  )
}
