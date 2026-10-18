import React from 'react'
import { motion } from 'framer-motion'

export default function DynamicIsland({ state, connected }: any) {
  const mode = state?.mode || 'STANDBY'
  const volume = state?.volume?.value ?? 0
  const brightness = state?.brightness?.value ?? 0
  const autoLock = state?.auto_lock_remaining ?? 0
  const isControl = mode === 'CONTROL'
  return (
    <motion.div
      layout
      className="fixed top-4 left-1/2 -translate-x-1/2 z-50"
    >
      <motion.div
        layoutId="island"
        className={`flex items-center gap-4 px-6 py-3 rounded-full border border-white/10 shadow-2xl backdrop-blur-2xl ${isControl ? 'bg-black/80' : 'bg-black/70'}`}
        style={{ minWidth: 180 }}
      >
        <div className={`w-2.5 h-2.5 rounded-full ${connected ? 'bg-emerald-400 animate-pulse' : 'bg-red-500'}`} />
        {isControl ? (
          <div className="flex items-center gap-4">
            <div className="flex flex-col">
              <span className="text-white/70 text-xs">Volume</span>
              <span className="text-white font-semibold">{volume}%</span>
            </div>
            <div className="flex flex-col">
              <span className="text-white/70 text-xs">Brightness</span>
              <span className="text-white font-semibold">{brightness}%</span>
            </div>
            <div className="w-16 h-1 bg-white/20 rounded-full overflow-hidden">
              <div className="h-full bg-emerald-400" style={{ width: `${Math.max(0, Math.min(1, autoLock / 5)) * 100}%` }} />
            </div>
          </div>
        ) : (
          <span className="text-white/80 text-sm">{mode}</span>
        )}
      </motion.div>
    </motion.div>
  )
}
