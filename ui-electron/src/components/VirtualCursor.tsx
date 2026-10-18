import React from 'react'
import { motion } from 'framer-motion'

export default function VirtualCursor({ cursor }: any) {
  if (!cursor?.active) return null
  const x = (cursor.x || 0.5) * window.innerWidth
  const y = (cursor.y || 0.5) * window.innerHeight
  return (
    <>
      <motion.div
        className="fixed z-[100] pointer-events-none"
        animate={{ x: x - 18, y: y - 18 }}
        transition={{ type: 'spring', stiffness: 400, damping: 30 }}
      >
        <div className="w-9 h-9 rounded-full border-2 border-cyan-300 shadow-[0_0_20px_rgba(34,211,238,0.8)]" />
      </motion.div>
      <motion.div
        className="fixed z-[100] pointer-events-none"
        animate={{ x: x - 3, y: y - 3 }}
        transition={{ type: 'spring', stiffness: 600, damping: 35 }}
      >
        <div className="w-1.5 h-1.5 rounded-full bg-white" />
      </motion.div>
      {cursor.clicking && (
        <motion.div
          className="fixed z-[100] pointer-events-none rounded-full border-2 border-cyan-400"
          initial={{ x: x - 10, y: y - 10, width: 20, height: 20, opacity: 1 }}
          animate={{ width: 80, height: 80, x: x - 40, y: y - 40, opacity: 0 }}
          transition={{ duration: 0.5 }}
        />
      )}
    </>
  )
}
