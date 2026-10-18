import React from 'react'
import { motion, AnimatePresence } from 'framer-motion'

export default function VirtualCursor({ cursor, dwell, rippleKey }: any) {
  if (!cursor?.active) return null
  const x = (cursor.x || 0.5) * window.innerWidth
  const y = (cursor.y || 0.5) * window.innerHeight
  const r = 26
  const circumference = 2 * Math.PI * r
  return (
    <>
      <motion.div
        className="fixed z-[100] pointer-events-none"
        animate={{ x: x - 18, y: y - 18 }}
        transition={{ type: 'spring', stiffness: 500, damping: 32 }}
      >
        <div className="w-9 h-9 rounded-full border-2 border-cyan-300 shadow-[0_0_24px_rgba(34,211,238,0.85)]" />
      </motion.div>
      <motion.div
        className="fixed z-[100] pointer-events-none"
        animate={{ x: x - 3, y: y - 3 }}
        transition={{ type: 'spring', stiffness: 700, damping: 35 }}
      >
        <div className="w-1.5 h-1.5 rounded-full bg-white" />
      </motion.div>
      {dwell > 0 && (
        <svg className="fixed z-[100] pointer-events-none" style={{ left: x - 30, top: y - 30 }} width="60" height="60">
          <circle cx="30" cy="30" r={r} stroke="rgba(255,255,255,0.15)" strokeWidth="3" fill="none" />
          <circle
            cx="30" cy="30" r={r}
            stroke="#22d3ee"
            strokeWidth="3"
            fill="none"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={circumference * (1 - dwell)}
            transform="rotate(-90 30 30)"
          />
        </svg>
      )}
      <AnimatePresence>
        <motion.div
          key={rippleKey}
          className="fixed z-[100] pointer-events-none rounded-full border-2 border-cyan-400"
          style={{ left: x - 12, top: y - 12 }}
          initial={{ width: 24, height: 24, opacity: 0.9 }}
          animate={{ width: 110, height: 110, opacity: 0, left: x - 55, top: y - 55 }}
          transition={{ duration: 0.55 }}
        />
      </AnimatePresence>
    </>
  )
}
