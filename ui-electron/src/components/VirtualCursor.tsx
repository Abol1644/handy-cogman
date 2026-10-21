import React from 'react'
import { motion, AnimatePresence } from 'framer-motion'

export default function VirtualCursor({ cursor, dwell, rippleKey }: any) {
  if (!cursor?.active) return null
  const x = (cursor.x || 0.5) * window.innerWidth
  const y = (cursor.y || 0.5) * window.innerHeight
  const pinch = Math.max(0, Math.min(1, cursor.pinch_progress || 0))
  // The ring shrinks as the thumb + index come together (pinch progress).
  const r = 26 - 12 * pinch
  const circumference = 2 * Math.PI * 26
  return (
    <>
      {/* Glow halo */}
      <motion.div
        className="fixed z-[100] pointer-events-none"
        animate={{ x: x - 26, y: y - 26 }}
        transition={{ type: 'spring', stiffness: 500, damping: 32 }}
      >
        <div
          className="w-[52px] h-[52px] rounded-full border-2 border-cyan-300/70"
          style={{
            boxShadow: '0 0 30px rgba(34,211,238,0.75)',
            transform: `scale(${1 - pinch * 0.45})`,
            transition: 'transform 0.08s linear',
          }}
        />
      </motion.div>

      {/* Precision dot */}
      <motion.div
        className="fixed z-[100] pointer-events-none"
        animate={{ x: x - 3, y: y - 3 }}
        transition={{ type: 'spring', stiffness: 700, damping: 35 }}
      >
        <div className="w-1.5 h-1.5 rounded-full bg-white" />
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
