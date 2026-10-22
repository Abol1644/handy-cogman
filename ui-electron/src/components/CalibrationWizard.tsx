import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import CameraPreview from './CameraPreview'
import { playCalibrateStep } from '../utils/soundFx'

const STEP_KEYS = ['step1', 'step2', 'step3', 'step4'] as const

export default function CalibrationWizard({ state, send, handHoverId, t }: any) {
  const calib = state?.calibration || {}
  const step = calib.step || 0
  const total = calib.total_steps || 4
  const profile = calib.profile || {}
  const [lastPlayed, setLastPlayed] = useState(0)

  useEffect(() => {
    if (step > 0 && step !== lastPlayed) {
      setLastPlayed(step)
      playCalibrateStep()
    }
    if (step === 0) setLastPlayed(0)
  }, [step, lastPlayed])

  const advance = () => send({ action: 'calibration_advance' })
  const cancel = () => send({ action: 'cancel_calibration' })
  const progress = step > 0 ? step / total : 0
  const circumference = 2 * Math.PI * 42
  const cameraFrame = state?.camera_frame || null
  const hands = state?.hands || []

  const metrics = [
    { label: t.calibration.palmSize, value: profile.palm_size_baseline?.toFixed?.(3) ?? '-' },
    { label: t.calibration.brightness, value: Math.round(profile.ambient_brightness_mean ?? 0) },
    { label: t.calibration.touchRatio, value: profile.pinch_touch_ratio?.toFixed?.(2) ?? '-' },
    { label: t.calibration.releaseRatio, value: profile.pinch_release_ratio?.toFixed?.(2) ?? '-' },
    { label: t.calibration.reach, value: `${profile.active_margin_x ?? '-'} / ${profile.active_margin_y ?? '-'}` },
  ]

  return (
    <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center">
      <motion.div
        dir={t.dir}
        initial={{ opacity: 0, y: -16, scale: 0.96 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ type: 'spring', stiffness: 300, damping: 26 }}
        className="glass-modal pointer-events-auto w-[640px] rounded-3xl p-6"
        style={{
          background: 'linear-gradient(160deg, rgba(22,25,36,0.88) 0%, rgba(12,14,22,0.92) 100%)',
          boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.22), 0 20px 50px rgba(0,0,0,0.55)',
          border: '1px solid rgba(255,255,255,0.14)',
        }}
      >
        <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-3xl opacity-[0.12]" />
        <div className="relative z-10">
          {/* Header */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="h-8 w-8 rounded-full bg-gradient-to-br from-cyan-400 to-emerald-400 flex items-center justify-center text-white text-sm">◉</div>
              <div>
                <h2 className="text-base font-semibold text-white">{t.calibration.title}</h2>
                <p className="text-[11px] text-white/45">{t.calibration.subtitle}</p>
              </div>
            </div>
            <button data-interactive="true" data-id="calibration-close" data-hand-hover={handHoverId === 'calibration-close'} onClick={cancel} className="h-7 w-7 rounded-full bg-white/10 flex items-center justify-center text-white/60 hover:text-white text-sm">×</button>
          </div>

          {/* Live camera preview - prominent */}
          <div className="mt-4">
            <CameraPreview
              camera_frame={cameraFrame}
              hands={hands}
              calibrationStep={step}
              activeMarginX={profile.active_margin_x}
              activeMarginY={profile.active_margin_y}
              t={t}
            />
          </div>

          <div className="mt-4 flex items-center gap-5">
            {/* Progress ring */}
            <div className="relative h-[72px] w-[72px] shrink-0">
              <svg width="72" height="72" className="-rotate-90">
                <circle cx="36" cy="36" r="28" stroke="rgba(255,255,255,0.12)" strokeWidth="5" fill="none" />
                <motion.circle cx="36" cy="36" r="28" stroke="url(#calibGrad2)" strokeWidth="5" fill="none" strokeLinecap="round" strokeDasharray={2 * Math.PI * 28} animate={{ strokeDashoffset: 2 * Math.PI * 28 * (1 - progress) }} transition={{ type: 'spring', stiffness: 160, damping: 24 }} />
                <defs><linearGradient id="calibGrad2" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stopColor="#22d3ee" /><stop offset="100%" stopColor="#34d399" /></linearGradient></defs>
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <span className="num-fa text-lg font-bold text-white">{step || total}</span>
                <span className="text-[8px] uppercase tracking-widest text-white/40">{t.calibration.of} {total}</span>
              </div>
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-cyan-200">{step > 0 ? t.calibration[STEP_KEYS[Math.min(step, 4) - 1]] : t.calibration.title}</p>
              <p className="text-[11px] text-white/40 mt-1">{step === 3 ? (t.calibration.reachHint || 'Dashed box = screen reach area') : ''}</p>
            </div>
          </div>

          <div className="mt-3 grid grid-cols-5 gap-1.5">
            {metrics.map((m) => (
              <div key={m.label} className="glass-card rounded-xl px-2 py-2 text-center">
                <div className="num-fa text-[12px] font-semibold text-cyan-200">{m.value}</div>
                <div className="mt-0.5 truncate text-[8px] text-white/40">{m.label}</div>
              </div>
            ))}
          </div>

          <div className="mt-4 flex gap-2">
            <button data-interactive="true" data-id="calibration-advance" data-hand-hover={handHoverId === 'calibration-advance'} onClick={advance} className="rounded-full bg-cyan-400 px-5 py-2 text-xs font-semibold text-black hover:bg-cyan-300"> {step >= total ? t.calibration.finish : t.calibration.next} </button>
            <button data-interactive="true" data-id="calibration-cancel" data-hand-hover={handHoverId === 'calibration-cancel'} onClick={cancel} className="rounded-full border border-white/15 px-4 py-2 text-xs text-white/60"> {t.calibration.cancel} </button>
          </div>
        </div>
      </motion.div>
    </div>
  )
}
