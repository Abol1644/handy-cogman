import React from 'react'
import { motion, AnimatePresence } from 'framer-motion'

export default function VirtualCursor({ cursor, dwell, rippleKey }: any) {
  if (!cursor?.active) return null
  const x = (cursor.x || 0.5) * window.innerWidth
  const y = (cursor.y || 0.5) * window.innerHeight
  const pinch = Math.max(0, Math.min(1, cursor.pinch_progress || 0))
  // Dual-ring spatial reticle: outer ring contracts as pinch 0->1, turns cyan/emerald
  const outerR = 28 - 10 * pinch
  const outerColor = pinch > 0.7 ? 'rgba(16,185,129,0.9)' : 'rgba(34,211,238,0.75)'
  const circumference = 2 * Math.PI * 26
  return (
    <>
      {/* Outer contracting ring */}
      <motion.div
        className="fixed z-[100] pointer-events-none flex items-center justify-center"
        animate={{ x: x - 28, y: y - 28 }}
        transition={{ type: 'spring', stiffness: 500, damping: 32 }}
      >
        <div
          className="rounded-full border-2"
          style={{
            width: `${outerR * 2}px`,
            height: `${outerR * 2}px`,
            borderColor: outerColor,
            boxShadow: `0 0 28px ${outerColor}`,
            transition: 'width 0.08s linear, height 0.08s linear, border-color 0.15s ease',
          }}
        />
      </motion.div>
      {/* Inner precision dot */}
      <motion.div
        className="fixed z-[100] pointer-events-none"
        animate={{ x: x - 3, y: y - 3 }}
        transition={{ type: 'spring', stiffness: 700, damping: 35 }}
      >
        <div className="w-1.5 h-1.5 rounded-full bg-white shadow-[0_0_6px_rgba(255,255,255,0.9)]" />
      </motion.div>

      {/* Pinch progress ring: fills as thumb + index close together */}
      <svg className="fixed z-[100] pointer-events-none" style={{ left: x - 30, top: y - 30 }} width="60" height="60">
        <circle cx="30" cy="30" r="26" stroke="rgba(255,255,255,0.14)" strokeWidth="2.5" fill="none" />
        <circle
          cx="30" cy="30" r="26"
          stroke="#a78bfa"
          strokeWidth="2.5"
          fill="none"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - pinch)}
          transform="rotate(-90 30 30)"
        />
      </svg>

      {/* Dwell progress ring */}
      {dwell > 0 && (
        <svg className="fixed z-[100] pointer-events-none" style={{ left: x - 30, top: y - 30 }} width="60" height="60">
          <circle cx="30" cy="30" r="20" stroke="rgba(255,255,255,0.12)" strokeWidth="3" fill="none" />
          <circle
            cx="30" cy="30" r="20"
            stroke="#22d3ee"
            strokeWidth="3"
            fill="none"
            strokeLinecap="round"
            strokeDasharray={2 * Math.PI * 20}
            strokeDashoffset={2 * Math.PI * 20 * (1 - dwell)}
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
