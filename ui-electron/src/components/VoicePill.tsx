import React, { useEffect, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import { playVoiceEnd, playVoiceStart } from '../utils/soundFx'

/**
 * Push-to-Talk Voice Pill (v2.0).
 *
 * A glowing waveform equalizer that expands out of the Dynamic Island while
 * the mic is live, plus a text box so voice intents can be typed/tested
 * without a microphone or an STT API key.
 */
const BARS = 22

export default function VoicePill({ state, send, handHoverId, t }: any) {
  const voice = state?.voice || {}
  const active = !!voice.ptt_active
  const transcript = voice.last_transcript || ''
  const intent = voice.last_intent
  const [text, setText] = useState('')
  const [phase, setPhase] = useState(0)
  const wasActive = useRef(false)

  // Play the start/end cues when the PTT state flips.
  useEffect(() => {
    if (active && !wasActive.current) playVoiceStart()
    if (!active && wasActive.current) playVoiceEnd()
    wasActive.current = active
  }, [active])

  // Animated waveform phase.
  useEffect(() => {
    if (!active) return
    const iv = window.setInterval(() => setPhase((p) => (p + 1) % 1000), 55)
    return () => window.clearInterval(iv)
  }, [active])

  const submit = () => {
    const value = text.trim()
    if (!value) return
    send({ action: 'voice_text', text: value })
    setText('')
  }

  return (
    <motion.div
      dir={t.dir}
      initial={{ opacity: 0, y: -12, scale: 0.94 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: 'spring', stiffness: 300, damping: 24 }}
      className="pointer-events-auto fixed left-1/2 top-[76px] z-[65] -translate-x-1/2"
    >
      <div className="glass-modal rounded-[22px] px-4 py-3">
        <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-[22px] opacity-[0.12]" />
        <div className="relative z-10 flex items-center gap-3">
          {/* Waveform equalizer */}
          <div className="flex h-9 items-center gap-[3px]">
            {Array.from({ length: BARS }).map((_, i) => {
              const amp = active
                ? 0.25 + 0.75 * Math.abs(Math.sin((i / BARS) * Math.PI * 3 + phase / 60))
                : 0.12
              return (
                <span
                  key={i}
                  className="w-[3px] rounded-full bg-gradient-to-t from-cyan-400 to-emerald-300 transition-[height] duration-75"
                  style={{ height: `${Math.round(amp * 34)}px` }}
                />
              )
            })}
          </div>

          <div className="min-w-[220px]">
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-widest text-cyan-200">
                {t.voice.title}
              </span>
              <span
                className={`h-1.5 w-1.5 rounded-full ${active ? 'animate-pulse bg-rose-400' : 'bg-white/25'}`}
              />
              <span className="text-[10px] text-white/50">
                {active ? t.voice.listening : t.voice.idle}
              </span>
            </div>
            <div className="mt-0.5 truncate text-[11px] text-white/70">
              {transcript ? (
                <>
                  <span className="text-white/40">{t.voice.transcript}: </span>
                  {transcript}
                </>
              ) : (
                <span className="text-white/35">{active ? t.voice.hold : t.voice.release}</span>
              )}
            </div>
            {intent && (
              <div className="mt-0.5 text-[10px] text-emerald-300/80">
                {intent.intent}
                {intent.value !== null && intent.value !== undefined ? ` = ${intent.value}` : ''}
              </div>
            )}
          </div>

          {/* Typed command channel (works without a mic / STT key) */}
          <input
            data-interactive="true"
            data-id="voice-input"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') submit()
              e.stopPropagation()
            }}
            placeholder={t.voice.placeholder}
            className="w-[230px] rounded-lg border border-white/15 bg-black/35 px-2.5 py-1.5 text-[11px] text-white/90 outline-none placeholder:text-white/30 focus:border-cyan-300/60"
          />
          <button
            data-interactive="true"
            data-id="voice-send"
            data-hand-hover={handHoverId === 'voice-send'}
            onClick={submit}
            className="rounded-lg bg-cyan-400/20 px-3 py-1.5 text-[11px] font-semibold text-cyan-100"
          >
            {t.voice.send}
          </button>
          <button
            data-interactive="true"
            data-id="voice-toggle"
            data-hand-hover={handHoverId === 'voice-toggle'}
            onClick={() => send({ action: 'toggle_voice' })}
            className="rounded-lg border border-white/15 px-2.5 py-1.5 text-[11px] text-white/70"
          >
            {active ? t.voice.release : t.voice.listening}
          </button>
        </div>
      </div>
    </motion.div>
  )
}
