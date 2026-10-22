import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { playCalibrateStep } from '../utils/soundFx'

/**
 * 30-second calibration wizard (v2.0).
 *
 * Four fast guided steps; the backend measures the live samples and stores
 * the result in `config/calibration.json`.
 */
const STEP_KEYS = ['step1', 'step2', 'step3', 'step4'] as const

export default function CalibrationWizard({ state, send, handHoverId, t }: any) {
  const calib = state?.calibration || {}
  const step = calib.step || 0
  const total = calib.total_steps || 4
  const profile = calib.profile || {}
  const [lastPlayed, setLastPlayed] = useState(0)

  // A short confirmation tone when a step completes.
  useEffect(() => {
    if (step > 0 && step !== lastPlayed) {
      setLastPlayed(step)
      playCalibrateStep()
    }
    if (step === 0) setLastPlayed(0)
  }, [step, lastPlayed])

  const advance = () => {
    send({ action: 'calibration_advance' })
  }

  const cancel = () => {
    send({ action: 'cancel_calibration' })
  }

  const progress = step > 0 ? step / total : 0
  const circumference = 2 * Math.PI * 42

  const metrics = [
    { label: t.calibration.palmSize, value: profile.palm_size_baseline?.toFixed?.(3) ?? '-' },
    { label: t.calibration.brightness, value: Math.round(profile.ambient_brightness_mean ?? 0) },
    { label: t.calibration.touchRatio, value: profile.pinch_touch_ratio?.toFixed?.(2) ?? '-' },
    { label: t.calibration.releaseRatio, value: profile.pinch_release_ratio?.toFixed?.(2) ?? '-' },
    { label: t.calibration.reach, value: `${profile.active_margin_x ?? '-'} / ${profile.active_margin_y ?? '-'}` },
  ]

  return (
    <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center">
      <div dir={t.dir} className="glass-modal pointer-events-auto w-[560px] rounded-[28px] p-6">
        <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-[28px] opacity-[0.14]" />
        <div className="relative z-10">
          <div className="flex items-center gap-5">
            {/* Progress ring */}
            <div className="relative h-[104px] w-[104px] shrink-0">
              <svg width="104" height="104" className="-rotate-90">
                <circle cx="52" cy="52" r="42" stroke="rgba(255,255,255,0.12)" strokeWidth="7" fill="none" />
                <motion.circle
                  cx="52"
                  cy="52"
                  r="42"
                  stroke="url(#calibGrad)"
                  strokeWidth="7"
                  fill="none"
                  strokeLinecap="round"
                  strokeDasharray={circumference}
                  animate={{ strokeDashoffset: circumference * (1 - progress) }}
                  transition={{ type: 'spring', stiffness: 160, damping: 24 }}
                />
                <defs>
                  <linearGradient id="calibGrad" x1="0" y1="0" x2="1" y2="1">
                    <stop offset="0%" stopColor="#22d3ee" />
                    <stop offset="100%" stopColor="#34d399" />
                  </linearGradient>
                </defs>
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <span className="num-fa text-2xl font-bold text-white">{step || total}</span>
                <span className="text-[9px] uppercase tracking-widest text-white/40">
                  {t.calibration.of} {total}
                </span>
              </div>
            </div>

            <div className="min-w-0 flex-1">
              <h2 className="text-base font-semibold text-white">{t.calibration.title}</h2>
              <p className="mt-0.5 text-[11px] text-white/45">{t.calibration.subtitle}</p>
              <p className="mt-2 text-sm font-medium text-cyan-200">
                {step > 0 ? t.calibration[STEP_KEYS[Math.min(step, 4) - 1]] : t.calibration.title}
              </p>
            </div>
          </div>

          {/* Live measured metrics */}
          <div className="mt-4 grid grid-cols-5 gap-1.5">
            {metrics.map((m) => (
              <div key={m.label} className="glass-card rounded-xl px-2 py-2 text-center">
                <div className="num-fa text-[13px] font-semibold text-cyan-200">{m.value}</div>
                <div className="mt-0.5 truncate text-[9px] text-white/40">{m.label}</div>
              </div>
            ))}
          </div>

          <div className="mt-4 flex gap-2">
            <button
              data-interactive="true"
              data-id="calibration-advance"
              data-hand-hover={handHoverId === 'calibration-advance'}
              onClick={advance}
              className="rounded-xl bg-cyan-400/20 px-5 py-2 text-xs font-semibold text-cyan-100"
            >
              {step >= total ? t.calibration.finish : t.calibration.next}
            </button>
            <button
              data-interactive="true"
              data-id="calibration-cancel"
              data-hand-hover={handHoverId === 'calibration-cancel'}
              onClick={cancel}
              className="rounded-xl px-4 py-2 text-xs text-white/60"
            >
              {t.calibration.cancel}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
