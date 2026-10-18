import React from 'react'
import { motion } from 'framer-motion'

const icons = ['✈', '✦', '+', '+', '+', '⚙']

export default function AppDock({ state, send }: any) {
  const slots = state?.dock_slots || []
  const hovered = state?.cursor?.hovered_slot

  const handleClick = async (i: number) => {
    if (i === 5) {
      send({ action: 'start_shutter' })
      return
    }
    if (i === -1) {
      send({ action: 'set_mode', mode: 'STANDBY' })
      return
    }
    const slot = slots[i]
    if (i >= 2 && i <= 4 && (!slot || !slot.path)) {
      const res = await (window as any).electronAPI?.pickApp()
      if (res?.path) {
        send({ action: 'assign_slot', index: i, path: res.path })
      }
      return
    }
    send({ action: 'trigger_slot', index: i })
  }

  return (
    <div className="fixed top-24 left-1/2 -translate-x-1/2 flex flex-col items-center gap-4 z-40">
      <div className="flex gap-3">
        {Array.from({ length: 6 }).map((_, i) => {
          const slot = slots[i] || {}
          const label = slot.name || (i === 0 ? 'Telegram' : i === 1 ? 'Gemini' : i === 5 ? 'Settings' : 'Add')
          const isHovered = hovered === i
          return (
            <motion.button
              key={i}
              whileHover={{ scale: 1.12 }}
              className={`w-16 h-16 rounded-[22px] flex items-center justify-center text-xl font-bold border border-white/40 shadow-[0_12px_32px_rgba(0,0,0,0.35)] backdrop-blur-xl ${isHovered ? 'bg-white/95 ring-4 ring-cyan-300/60' : 'bg-white/85'}`}
              onClick={() => handleClick(i)}
            >
              {slot.iconDataUrl ? <img src={slot.iconDataUrl} alt={label} className="w-8 h-8" /> : (icons[i] || '+')}
            </motion.button>
          )
        })}
      </div>
      <motion.button
        whileHover={{ scale: 1.1 }}
        className="w-14 h-14 rounded-full bg-white/80 backdrop-blur-xl border border-white/40 shadow-lg flex items-center justify-center text-2xl"
        onClick={() => send({ action: 'set_mode', mode: 'STANDBY' })}
      >
        ×
      </motion.button>
    </div>
  )
}
