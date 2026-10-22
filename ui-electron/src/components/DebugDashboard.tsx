import React, { useEffect, useState } from 'react'

/**
 * Live Debug Dashboard (v2.0).
 *
 * A floating, draggable developer telemetry HUD fed straight from the
 * WebSocket state snapshot.
 */
export default function DebugDashboard({ state, send, handHoverId, t }: any) {
  const tele = state?.telemetry || state?.debug?.telemetry || {}
  const hands: any[] = tele.hands || []
  const pinch = tele.pinch || {}
  const gesture = tele.gesture || {}
  const audio = tele.audio || {}
  const calib = tele.calibration || {}
  const [pos, setPos] = useState({ x: 24, y: 120 })
  const [dragging, setDragging] = useState(false)

  useEffect(() => {
    if (!dragging) return
    const onMove = (e: MouseEvent) => {
      setPos((p) => ({
        x: Math.max(0, Math.min(window.innerWidth - 340, e.clientX - 160)),
        y: Math.max(0, Math.min(window.innerHeight - 320, e.clientY - 20)),
      }))
    }
    const onUp = () => setDragging(false)
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    return () => {
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
    }
  }, [dragging])

  const touch = Number(pinch.touch_threshold ?? 0.28)
  const release = Number(pinch.release_threshold ?? 0.4)
  const pinch_ratio = Number(pinch.raw ?? 0)
  const barPct = Math.max(0, Math.min(1, pinch_ratio / 1.2)) * 100
  const touchPct = Math.max(0, Math.min(1, touch / 1.2)) * 100
  const releasePct = Math.max(0, Math.min(1, release / 1.2)) * 100

  const Row = ({ label, value, mono = true }: any) => (
    <div className="flex items-center justify-between gap-2 text-[10px]">
      <span className="text-white/45">{label}</span>
      <span className={mono ? 'num-fa text-white/85' : 'text-white/85'}>{value}</span>
    </div>
  )

  return (
    <div
      className="pointer-events-auto fixed z-[70] w-[320px]"
      style={{ left: pos.x, top: pos.y }}
    >
      <div className="glass-modal rounded-2xl p-3">
        <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-2xl opacity-[0.1]" />
        <div className="relative z-10">
          <div
            data-interactive="true"
            data-id="debug-drag"
            onMouseDown={() => setDragging(true)}
            className="mb-2 flex cursor-grab items-center justify-between"
          >
            <span className="text-[11px] font-bold uppercase tracking-widest text-cyan-200">
              {t.debug.title}
            </span>
            <button
              data-interactive="true"
              data-id="debug-close"
              data-hand-hover={handHoverId === 'debug-close'}
              onClick={() => send({ action: 'toggle_debug' })}
              className="rounded-md px-1.5 text-[10px] text-white/50 hover:text-white"
            >
              ✕
            </button>
          </div>

          {/* Performance */}
          <div className="glass-card rounded-xl p-2">
            <div className="mb-1 text-[9px] uppercase tracking-widest text-white/35">PERF</div>
            <Row label={t.debug.fps} value={`${tele.fps ?? 0} fps`} />
            <Row label={t.debug.latency} value={`${tele.inference_ms ?? 0} ms`} />
            <Row label={t.debug.tickRate} value={`${tele.tick_rate ?? 0} Hz`} />
          </div>

          {/* Landmark telemetry */}
          <div className="glass-card mt-1.5 rounded-xl p-2">
            <div className="mb-1 text-[9px] uppercase tracking-widest text-white/35">
              {t.debug.landmarks} ({hands.length})
            </div>
            {hands.length === 0 && (
              <div className="text-[10px] text-white/35">{t.status.noHand}</div>
            )}
            {hands.map((h: any, i: number) => (
              <div key={i} className="mb-1.5 border-b border-white/5 pb-1.5 last:border-0">
                <Row label={t.debug.handedness} value={h.handedness || '-'} mono={false} />
                <Row label={t.debug.palmSize} value={(h.palm_size ?? 0).toFixed(4)} />
                <Row label="landmarks" value={h.landmark_count ?? 0} />
                <Row
                  label={t.debug.fingerStates}
                  value={(h.finger_states || []).map((f: boolean) => (f ? '1' : '0')).join('')}
                />
              </div>
            ))}

            {/* Pinch visualizer with threshold lines */}
            <div className="mt-1">
              <Row label={t.debug.pinchRatio} value={`${pinch_ratio.toFixed(3)}`} />
              <div className="relative mt-1 h-2.5 w-full overflow-hidden rounded-full bg-white/10">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-emerald-400"
                  style={{ width: `${barPct}%` }}
                />
                <div className="absolute inset-y-0 w-px bg-amber-300/90" style={{ left: `${touchPct}%` }} />
                <div className="absolute inset-y-0 w-px bg-rose-300/80" style={{ left: `${releasePct}%` }} />
              </div>
              <div className="mt-0.5 flex justify-between text-[8px] text-white/30">
                <span>0</span>
                <span>touch {touch.toFixed(2)}</span>
                <span>rel {release.toFixed(2)}</span>
                <span>1.2</span>
              </div>
            </div>

            <Row label={t.debug.gesture} value={gesture.matched || '-'} mono={false} />
            <Row label={t.debug.score} value={Number(gesture.score ?? 0).toFixed(3)} />
          </div>

          {/* Audio telemetry */}
          <div className="glass-card mt-1.5 rounded-xl p-2">
            <div className="mb-1 text-[9px] uppercase tracking-widest text-white/35">
              {t.debug.audio}
            </div>
            <Row label={t.debug.noiseFloor} value={Number(audio.noise_floor ?? 0).toFixed(5)} />
            <Row label={t.debug.peakRms} value={Number(audio.peak_rms ?? 0).toFixed(5)} />
            <Row label={t.debug.clapState} value={audio.clap_state || 'idle'} mono={false} />
            <Row label={t.calibration.palmSize} value={Number(calib.palm_size_baseline ?? 0).toFixed(3)} />
          </div>
        </div>
      </div>
    </div>
  )
}
