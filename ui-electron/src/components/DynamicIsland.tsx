import React from 'react'
import { motion } from 'framer-motion'

export default function DynamicIsland({ state, connected }: any) {
  const mode = state?.mode || 'STANDBY'
  const volume = state?.volume?.value ?? 0
  const brightness = state?.brightness?.value ?? 0
  const autoLock = state?.auto_lock_remaining ?? 0
  const isControl = mode === 'CONTROL'
  const hands = state?.hands?.length || 0

  return (
    <div className="pointer-events-none fixed inset-x-0 top-0 z-50 flex flex-col items-center">
      {/* Crisp status capsule at the very top edge */}
      <motion.div
        layout
        className="mt-2 flex items-center gap-3 rounded-full border border-white/10 bg-black/80 px-5 py-2 shadow-2xl backdrop-blur-2xl"
      >
        <span className={`h-2.5 w-2.5 rounded-full ${connected ? 'bg-emerald-400 animate-pulse' : 'bg-red-500'}`} />
        <span className="text-[11px] font-medium tracking-widest text-white/70">
          {connected ? 'GESTURE ASSISTANT' : 'OFFLINE'}
        </span>
        <span className="text-[11px] text-cyan-300/90">{hands > 0 ? `${hands} hand` : 'no hand'}</span>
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
                <span>Volume · Right Hand</span>
                <span>{volume}%</span>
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
                <span>Brightness · Left Hand</span>
                <span>{brightness}%</span>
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
