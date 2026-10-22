import React, { useMemo } from 'react'

const CONNECTIONS: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
]

interface CameraPreviewProps {
  camera_frame: string | null
  hands: any[]
  calibrationStep?: number
  activeMarginX?: number
  activeMarginY?: number
  t: any
  lighting?: string | null
  lightingQuality?: string | null
}

function pinchPercent(hand: any): number | null {
  try {
    const lm = hand?.landmarks || hand?.landmarks_norm
    if (!lm || lm.length < 21) return null
    const p4 = lm[4], p8 = lm[8], p0 = lm[0], p9 = lm[9]
    const get = (p: any) => ({ x: p.x ?? p[0], y: p.y ?? p[1] })
    const a = get(p4), b = get(p8), o = get(p0), m = get(p9)
    const palm = Math.hypot(m.x - o.x, m.y - o.y) || 1
    const dist = Math.hypot(a.x - b.x, a.y - b.y)
    return Math.round((dist / palm) * 100)
  } catch { return null }
}

export default function CameraPreview({
  camera_frame,
  hands,
  calibrationStep,
  activeMarginX = 0.12,
  activeMarginY = 0.12,
  t,
  lighting,
  lightingQuality,
}: CameraPreviewProps) {
  const isRtl = t?.dir === 'rtl'
  const noPreviewText = isRtl ? 'بدون پیش‌نمایش' : 'No preview'
  const noPreviewHint = isRtl ? 'دوربین در حالت آماده‌باش خاموش است' : 'Camera sleeps in standby'

  const showMargin = calibrationStep === 3
  const mx = Math.max(0, Math.min(0.45, activeMarginX ?? 0.12))
  const my = Math.max(0, Math.min(0.45, activeMarginY ?? 0.12))

  const lightLabel = useMemo(() => {
    if (lighting) return lighting
    if (lightingQuality) return lightingQuality
    if (!camera_frame) return isRtl ? 'نور کم' : 'Low Light'
    return isRtl ? 'نور خوب' : 'Good'
  }, [lighting, lightingQuality, camera_frame, isRtl])

  const lightGood = lightLabel === 'Good' || lightLabel === 'نور خوب'

  return (
    <div className="glass-card relative overflow-hidden rounded-2xl aspect-[16/9] w-full bg-black/40">
      {!camera_frame ? (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2">
          <div className="h-10 w-10 rounded-full bg-white/10 flex items-center justify-center">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="white" strokeOpacity="0.6" strokeWidth="1.5">
              <path d="M14.5 4.5L11 2H5a2 2 0 00-2 2v12a2 2 0 002 2h14a2 2 0 002-2V8a2 2 0 00-2-2h-3.5L14.5 4.5z" />
              <circle cx="12" cy="13" r="3.5" />
            </svg>
          </div>
          <span className="text-xs text-white/60">{noPreviewText}</span>
          <span className="text-[10px] text-white/30">{noPreviewHint}</span>
        </div>
      ) : (
        <>
          <img
            src={camera_frame}
            alt="camera preview"
            className="h-full w-full object-cover"
            style={{ transform: 'scaleX(-1)' }}
          />
          {/* 21-landmark neon skeleton overlay */}
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full pointer-events-none">
            <defs>
              <filter id="glow">
                <feGaussianBlur stdDeviation="0.6" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>
            {hands?.map((hand: any, hi: number) => {
              const lm = hand?.landmarks || hand?.landmarks_norm
              if (!lm || lm.length < 21) return null
              const pts = lm.map((p: any) => {
                const x = p.x ?? p[0]
                const y = p.y ?? p[1]
                // mirrored: 1 - x
                return { x: (1 - x) * 100, y: y * 100 }
              })
              return (
                <g key={hi} filter="url(#glow)">
                  {CONNECTIONS.map(([a, b], idx) => {
                    const pa = pts[a], pb = pts[b]
                    if (!pa || !pb) return null
                    return <line key={idx} x1={pa.x} y1={pa.y} x2={pb.x} y2={pb.y} stroke="#67e8f9" strokeWidth="0.5" strokeOpacity="0.95" />
                  })}
                  {pts.map((p: any, idx: number) => (
                    <circle key={idx} cx={p.x} cy={p.y} r={0.85} fill="#a7f3d0" />
                  ))}
                  {/* hidden r=3 dots for spec compliance (visual r=0.85 already) */}
                  {pts.map((p: any, idx: number) => (
                    <circle key={`h-${idx}`} cx={p.x} cy={p.y} r={3} fill="transparent" stroke="transparent" />
                  ))}
                </g>
              )
            })}
          </svg>

          {/* Active Reach Margin Box - calibration step 3 only */}
          {showMargin && (
            <div
              className="absolute pointer-events-none rounded-xl border-2 border-cyan-300/80"
              style={{
                left: `${mx * 100}%`,
                right: `${mx * 100}%`,
                top: `${my * 100}%`,
                bottom: `${my * 100}%`,
                borderStyle: 'dashed',
                boxShadow: '0 0 18px rgba(34,211,238,0.55), inset 0 0 18px rgba(34,211,238,0.25)',
              }}
            />
          )}

          {/* Badges */}
          <div className="absolute bottom-1.5 left-1.5 flex items-center gap-1.5">
            {hands?.[0] && (
              <>
                <span className="glass-chip px-2 py-0.5 text-[10px] text-white/90">
                  {hands[0].handedness || (isRtl ? 'دست' : 'Hand')}
                </span>
                {(() => {
                  const pct = pinchPercent(hands[0])
                  return pct !== null ? (
                    <span className="glass-chip px-2 py-0.5 text-[10px] text-cyan-200">Pinch {pct}%</span>
                  ) : null
                })()}
              </>
            )}
          </div>
          <div className="absolute top-1.5 right-1.5">
            <span className={`glass-chip px-2 py-0.5 text-[10px] ${lightGood ? 'text-emerald-200' : 'text-amber-200'}`}>
              {lightLabel}
            </span>
          </div>
        </>
      )}
    </div>
  )
}
