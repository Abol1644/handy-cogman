import React, { useEffect, useRef } from 'react'

const SLOTS = [
  'toggle_app_menu',
  'toggle_control_mode',
  'system_shutdown',
  'system_lock',
  'toggle_mute',
]

export default function ShutterStudio({ state, hands, send, handHoverId, t, lang, onToggleLang }: any) {
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    canvas.width = canvas.clientWidth
    canvas.height = canvas.clientHeight
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    const hand = hands?.[0]
    if (hand?.landmarks) {
      const pts = hand.landmarks.map((l: any) => ({ x: l.x * canvas.width, y: l.y * canvas.height }))
      ctx.shadowColor = '#22d3ee'
      ctx.shadowBlur = 12
      ctx.strokeStyle = '#67e8f9'
      ctx.lineWidth = 2.5
      const connections = [
        [0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8],
        [5, 9], [9, 10], [10, 11], [11, 12], [9, 13], [13, 14], [14, 15],
        [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17],
      ]
      for (const [a, b] of connections) {
        if (pts[a] && pts[b]) {
          ctx.beginPath()
          ctx.moveTo(pts[a].x, pts[a].y)
          ctx.lineTo(pts[b].x, pts[b].y)
          ctx.stroke()
        }
      }
      ctx.shadowBlur = 16
      for (const pt of pts) {
        ctx.beginPath()
        ctx.arc(pt.x, pt.y, 4, 0, Math.PI * 2)
        ctx.fillStyle = '#a7f3d0'
        ctx.fill()
      }
      ctx.shadowBlur = 0
    }
  }, [hands])

  const countdown = state?.shutter?.countdown || 0
  const active = state?.shutter?.active
  const selected = state?.shutter?.selected_slot
  const status = state?.shutter?.status

  return (
    <div className="pointer-events-none fixed inset-0 z-50 flex items-start justify-center pt-[300px]">
      <div
        dir={t.dir}
        data-interactive="true"
        data-id="shutter-panel"
        className="glass-modal pointer-events-auto w-[760px] rounded-[28px] p-6"
      >
        {/* frosted grain */}
        <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-[28px] opacity-[0.14]" />
        <div className="relative z-10">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold tracking-wide text-white">{t.shutter.title}</h2>
          <div className="flex items-center gap-3">
            <span className="text-xs text-white/50">{t.shutter.subtitle}</span>
            <button
              data-interactive="true"
              data-id="shutter-lang"
              data-hand-hover={handHoverId === 'shutter-lang'}
              onClick={onToggleLang}
              title={t.language.switch}
              className="lang-pill px-3 py-1 text-xs font-semibold text-white"
            >
              {lang === 'en' ? 'فا' : 'EN'}
            </button>
          </div>
        </div>
        <div className="flex gap-6">
          <div className="glass-card relative h-[300px] w-1/2 overflow-hidden rounded-2xl">
            <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-2xl opacity-[0.12]" />
            <canvas ref={canvasRef} className="relative z-10 h-full w-full" />
            {active && (
              <div className="absolute inset-0 z-20 flex items-center justify-center">
                <div className="num-fa text-5xl font-bold text-cyan-300">{countdown.toFixed(1)}s</div>
              </div>
            )}
          </div>
          <div className="flex w-1/2 flex-col gap-2">
            {SLOTS.map((s) => {
              const id = `shutter-${s}`
              const hovered = handHoverId === id
              const isSel = selected === s
              const label = (t.shutter.actions as any)[s] || s
              return (
                <button
                  key={s}
                  data-interactive="true"
                  data-id={id}
                  data-hand-hover={hovered}
                  onClick={() => send({ action: 'start_shutter', slot: s })}
                  className={`glass-card pointer-events-auto rounded-xl px-4 py-2 text-left text-sm ${
                    isSel ? 'border-cyan-300/80 text-cyan-100' : 'text-white/85'
                  }`}
                >
                  {label}
                </button>
              )
            })}
            <button
              data-interactive="true"
              data-id="shutter-cancel"
              data-hand-hover={handHoverId === 'shutter-cancel'}
              onClick={() => send({ action: 'cancel_shutter' })}
              className="glass-card pointer-events-auto mt-auto rounded-xl px-4 py-2 text-sm text-red-100"
            >
              {t.shutter.cancel}
            </button>
          </div>
        </div>
        {status && (
          <div className="mt-3 text-sm font-semibold text-emerald-400">
            {status === 'SAVED!' ? t.shutter.saved : status}
          </div>
        )}
        </div>
      </div>
    </div>
  )
}
