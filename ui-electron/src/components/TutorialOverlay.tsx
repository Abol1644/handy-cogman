import React, { useEffect, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import CameraPreview from './CameraPreview'
import { playClick, playHover } from '../utils/soundFx'

interface Props {
  state: any
  send: (cmd: any) => void
  handHoverId: string | null
  t: any
  cursor?: any
}

const CHEATS = [
  { keys: 'Double-Clap', descEn: 'Wake / Sleep', descFa: 'بیدار / خواب' },
  { keys: 'Alt+M', descEn: 'App Dock', descFa: 'منوی برنامه‌ها' },
  { keys: 'Alt+K', descEn: 'Calibration', descFa: 'کالیبراسیون' },
  { keys: 'Alt+S', descEn: 'Action Studio', descFa: 'استودیوی اکشن' },
  { keys: 'Alt+W', descEn: 'Window Manager', descFa: 'مدیریت پنجره' },
  { keys: 'Alt+B', descEn: 'Air Clipboard', descFa: 'کلیپ‌بورد هوایی' },
  { keys: 'Alt+Space', descEn: 'Voice Command', descFa: 'فرمان صوتی' },
]

export default function TutorialOverlay({ state, send, handHoverId, t, cursor }: Props) {
  const [step, setStep] = useState(1)
  const [completed, setCompleted] = useState<number[]>([])
  const steadyRef = useRef<number>(0)
  const prevVolumeRef = useRef<number | null>(null)
  const isRtl = t.dir === 'rtl'

  const hands = state?.hands || []
  const cameraFrame = state?.camera_frame || null
  const volume = state?.volume?.value ?? 0
  const brightness = state?.brightness?.value ?? 0
  const tutorialKeys = t.tutorial || {}

  const markDone = (s: number) => {
    if (!completed.includes(s)) {
      setCompleted((c) => [...c, s])
      // chime via hover sound
      playHover()
    }
  }

  // Step 1: hand steady in safe zone 1.2s
  useEffect(() => {
    if (step !== 1) return
    if (hands.length === 0) { steadyRef.current = 0; return }
    const hand = hands[0]
    const lm = hand.landmarks || hand.landmarks_norm
    if (!lm || lm.length < 1) return
    const cx = lm[9]?.x ?? lm[0]?.x ?? 0.5
    const cy = lm[9]?.y ?? lm[0]?.y ?? 0.5
    // safe zone: center 0.25-0.75 both axes
    const inZone = cx > 0.25 && cx < 0.75 && cy > 0.2 && cy < 0.8
    if (inZone) {
      if (steadyRef.current === 0) steadyRef.current = Date.now()
      if (Date.now() - steadyRef.current > 1200) markDone(1)
    } else {
      steadyRef.current = 0
    }
  }, [hands, step])

  // Step 3: volume/brightness slide detection
  useEffect(() => {
    if (step !== 3) { prevVolumeRef.current = null; return }
    if (prevVolumeRef.current === null) { prevVolumeRef.current = volume; return }
    if (Math.abs(volume - (prevVolumeRef.current ?? 0)) > 10) markDone(3)
    if (Math.abs(brightness - (prevVolumeRef.current ?? 0)) > 10) markDone(3)
  }, [volume, brightness, step])

  // Step 2: pinch click handled via button click (cursor.clicking rising edge triggers fireClick)

  const canAdvance = completed.includes(step)

  const nextStep = () => {
    if (step < 5) {
      const ns = step + 1
      setStep(ns)
      steadyRef.current = 0
    }
  }

  const skip = () => {
    send({ action: 'cancel_tutorial' })
  }

  const finish = () => {
    send({ action: 'complete_tutorial' })
  }

  const stepTitle = [
    tutorialKeys.step1Title || (isRtl ? 'دوربین و ردیابی دست' : 'Meet Your Camera'),
    tutorialKeys.step2Title || (isRtl ? 'نشانگر و کلیک' : 'Pinch Cursor & Click'),
    tutorialKeys.step3Title || (isRtl ? 'کنترل صدا و نور' : 'Volume & Brightness'),
    tutorialKeys.step4Title || (isRtl ? 'کلیپ‌بورد و پنجره' : 'Clipboard & Windows'),
    tutorialKeys.step5Title || (isRtl ? 'میانبرها' : 'Shortcuts Cheat-Sheet'),
  ][step - 1]

  const stepDesc = [
    tutorialKeys.step1Desc || (isRtl ? 'دست خود را در مرکز تصویر نگه دارید تا شناسایی شود.' : 'Hold one hand comfortably in the center of the preview.'),
    tutorialKeys.step2Desc || (isRtl ? 'نشانگر بین شست و اشاره قرار دارد — آنها را به هم بچسبانید تا کلیک کنید.' : 'Cursor sits between thumb and index — touch them to click.'),
    tutorialKeys.step3Desc || (isRtl ? 'با دست راست صدا و با دست چپ نور را با نیشگون و حرکت تنظیم کنید.' : 'Pinch and slide: Right hand = Volume, Left hand = Brightness.'),
    tutorialKeys.step4Desc || (isRtl ? 'مشت = برداشتن، کف دست = رها کردن؛ مچ را تکان دهید تا پنجره بچسبد.' : 'Fist to Grab, open palm to Drop; flick wrist to snap windows.'),
    tutorialKeys.step5Desc || (isRtl ? 'همه میانبرهای اصلی را مرور کنید.' : 'Review all master shortcuts.'),
  ][step - 1]

  const calibrationProfile = state?.calibration?.profile || {}

  return (
    <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center p-4">
      <motion.div
        dir={t.dir}
        initial={{ opacity: 0, y: -16, scale: 0.96 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ type: 'spring', stiffness: 300, damping: 26 }}
        className="glass-modal pointer-events-auto w-[720px] max-h-[86vh] overflow-auto rounded-3xl p-6"
        style={{
          background: 'linear-gradient(160deg, rgba(22,25,36,0.88) 0%, rgba(12,14,22,0.92) 100%)',
          boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.22), 0 20px 50px rgba(0,0,0,0.55)',
          border: '1px solid rgba(255,255,255,0.14)',
        }}
      >
        <div className="glass-noise pointer-events-none absolute inset-0 rounded-3xl opacity-[0.12]" />
        <div className="relative z-10">
          {/* Header */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="h-8 w-8 rounded-full bg-gradient-to-br from-cyan-400 to-emerald-400 flex items-center justify-center text-sm">?</div>
              <div>
                <h2 className="text-base font-semibold text-white">{tutorialKeys.title || (isRtl ? 'راهنمای تعاملی' : 'Interactive Tutorial')}</h2>
                <p className="text-[11px] text-white/45">{tutorialKeys.subtitle || (isRtl ? 'یادگیری با انجام — ۵ مرحله' : 'Learn by doing — 5 hands-on steps')}</p>
              </div>
            </div>
            <button
              data-interactive="true"
              data-id="tutorial-close"
              data-hand-hover={handHoverId === 'tutorial-close'}
              onClick={skip}
              className="h-7 w-7 rounded-full bg-white/10 flex items-center justify-center text-white/70 hover:text-white text-sm"
            >
              ×
            </button>
          </div>

          {/* Step dots */}
          <div className="mt-4 flex items-center gap-2">
            {[1, 2, 3, 4, 5].map((n) => (
              <div
                key={n}
                className={`h-2 flex-1 rounded-full transition-colors ${n === step ? 'bg-cyan-400' : completed.includes(n) ? 'bg-emerald-400' : 'bg-white/15'}`}
              />
            ))}
            <span className="ml-2 text-[11px] text-white/40">{step} / 5</span>
          </div>

          {/* Camera preview */}
          <div className="mt-4">
            <CameraPreview
              camera_frame={cameraFrame}
              hands={hands}
              calibrationStep={state?.calibration?.step}
              activeMarginX={calibrationProfile.active_margin_x}
              activeMarginY={calibrationProfile.active_margin_y}
              t={t}
            />
          </div>

          {/* Step content */}
          <div className="mt-4">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              {stepTitle}
              {canAdvance && <span className="h-5 w-5 rounded-full bg-emerald-400 flex items-center justify-center text-[11px] text-black">✓</span>}
            </h3>
            <p className="mt-1 text-xs leading-relaxed text-white/60">{stepDesc}</p>

            {/* Step-specific interactive elements */}
            {step === 2 && (
              <button
                data-interactive="true"
                data-id="tutorial-target"
                data-hand-hover={handHoverId === 'tutorial-target'}
                onClick={() => markDone(2)}
                className="mt-3 w-full rounded-2xl bg-gradient-to-br from-cyan-400/20 to-emerald-400/20 border border-cyan-300/30 py-6 text-center text-cyan-200 font-semibold hover:from-cyan-400/30 hover:to-emerald-400/30 transition"
              >
                {isRtl ? 'اینجا را کلیک کنید (نیشگون)' : 'Pinch-click this target'}
              </button>
            )}

            {step === 3 && (
              <div className="mt-3 flex gap-3">
                <div className="flex-1">
                  <div className="text-[11px] text-white/50">{isRtl ? 'صدا' : 'Volume'}</div>
                  <div className="mt-1 h-2 rounded-full bg-white/10 overflow-hidden">
                    <div className="h-full bg-gradient-to-r from-cyan-400 to-emerald-400 rounded-full transition-all" style={{ width: `${volume}%` }} />
                  </div>
                  <div className="text-[10px] text-white/40 mt-1">{volume}%</div>
                </div>
                <div className="flex-1">
                  <div className="text-[11px] text-white/50">{isRtl ? 'نور' : 'Brightness'}</div>
                  <div className="mt-1 h-2 rounded-full bg-white/10 overflow-hidden">
                    <div className="h-full bg-gradient-to-r from-amber-300 to-orange-400 rounded-full transition-all" style={{ width: `${brightness}%` }} />
                  </div>
                  <div className="text-[10px] text-white/40 mt-1">{brightness}%</div>
                </div>
              </div>
            )}

            {step === 4 && (
              <div className="mt-3 grid grid-cols-2 gap-2">
                <button
                  data-interactive="true"
                  data-id="tutorial-grab"
                  data-hand-hover={handHoverId === 'tutorial-grab'}
                  onClick={() => markDone(4)}
                  className="rounded-xl bg-white/10 border border-white/15 py-3 text-xs text-white/80 hover:bg-white/15"
                >
                  {isRtl ? 'مشت (گرفتن) را امتحان کنید' : 'Try Fist (Grab)'}
                </button>
                <button
                  data-interactive="true"
                  data-id="tutorial-flick"
                  data-hand-hover={handHoverId === 'tutorial-flick'}
                  onClick={() => markDone(4)}
                  className="rounded-xl bg-white/10 border border-white/15 py-3 text-xs text-white/80 hover:bg-white/15"
                >
                  {isRtl ? 'تکان مچ (پنجره)' : 'Flick wrist (Window)'}
                </button>
              </div>
            )}

            {step === 5 && (
              <div className="mt-3 grid grid-cols-2 gap-2">
                {CHEATS.map((c) => (
                  <div key={c.keys} className="glass-card rounded-xl px-3 py-2 flex items-center justify-between">
                    <span className="text-[11px] font-mono text-cyan-200">{c.keys}</span>
                    <span className="text-[11px] text-white/60">{isRtl ? c.descFa : c.descEn}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Footer actions */}
          <div className="mt-6 flex items-center justify-between">
            <button
              data-interactive="true"
              data-id="tutorial-skip"
              data-hand-hover={handHoverId === 'tutorial-skip'}
              onClick={skip}
              className="rounded-full px-4 py-1.5 text-xs text-white/50 hover:text-white"
            >
              {tutorialKeys.skip || (isRtl ? 'رد کردن' : 'Skip Tutorial')}
            </button>
            <div className="flex gap-2">
              {step > 1 && (
                <button
                  data-interactive="true"
                  data-id="tutorial-prev"
                  onClick={() => setStep((s) => Math.max(1, s - 1))}
                  className="rounded-full border border-white/15 px-4 py-1.5 text-xs text-white/70"
                >
                  {isRtl ? 'قبلی' : 'Back'}
                </button>
              )}
              {step < 5 ? (
                <button
                  data-interactive="true"
                  data-id="tutorial-next"
                  data-hand-hover={handHoverId === 'tutorial-next'}
                  onClick={nextStep}
                  disabled={!canAdvance}
                  className={`rounded-full px-5 py-1.5 text-xs font-semibold transition ${canAdvance ? 'bg-cyan-400 text-black hover:bg-cyan-300' : 'bg-white/10 text-white/30'}`}
                >
                  {isRtl ? 'بعدی' : 'Next'}
                </button>
              ) : (
                <button
                  data-interactive="true"
                  data-id="tutorial-finish"
                  data-hand-hover={handHoverId === 'tutorial-finish'}
                  onClick={finish}
                  className="rounded-full bg-emerald-400 px-5 py-1.5 text-xs font-semibold text-black hover:bg-emerald-300"
                >
                  {tutorialKeys.finish || (isRtl ? 'پایان و شروع' : 'Finish & Start Using')}
                </button>
              )}
            </div>
          </div>

          {/* Cursor hint */}
          {cursor?.active && <div className="mt-2 text-[10px] text-center text-cyan-300/50">{isRtl ? 'نشانگر را روی دکمه‌ها ببرید' : 'Move cursor over buttons to interact'}</div>}
        </div>
      </motion.div>
    </div>
  )
}
