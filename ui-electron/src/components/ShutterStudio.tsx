import React, { useEffect, useRef } from 'react'

export default function ShutterStudio({ state, hands, send }: any) {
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
      ctx.strokeStyle = '#22d3ee'
      ctx.lineWidth = 2
      const connections = [
        [0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],
        [9,13],[13,14],[14,15],[15,16],[13,17],[17,18],[18,19],[19,20],[0,17],
      ]
      for (const [a,b] of connections) {
        if (pts[a] && pts[b]) {
          ctx.beginPath()
          ctx.moveTo(pts[a].x, pts[a].y)
          ctx.lineTo(pts[b].x, pts[b].y)
          ctx.stroke()
        }
      }
      for (const pt of pts) {
        ctx.beginPath()
        ctx.arc(pt.x, pt.y, 3, 0, Math.PI * 2)
        ctx.fillStyle = '#a7f3d0'
        ctx.fill()
      }
    }
  }, [hands])

  const slots = ['toggle_app_menu', 'toggle_control_mode', 'system_shutdown', 'system_lock', 'toggle_mute']

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="w-[720px] h-[480px] rounded-3xl bg-zinc-900/80 border border-white/10 shadow-2xl p-6 flex gap-6">
        <canvas ref={canvasRef} className="w-1/2 h-full rounded-2xl bg-black/40" />
        <div className="w-1/2 flex flex-col gap-3">
          <h2 className="text-white text-xl font-semibold">Shutter Studio</h2>
          <p className="text-white/60 text-sm">Hold pose for 3s to bind.</p>
          {slots.map((s) => (
            <button
              key={s}
              className="px-4 py-2 rounded-xl bg-white/10 text-white hover:bg-white/20 text-left"
              onClick={() => send({ action: 'start_shutter', slot_name: s })}
            >
              {s}
            </button>
          ))}
          <button
            className="mt-auto px-4 py-2 rounded-xl bg-red-500/30 text-white"
            onClick={() => send({ action: 'cancel_shutter' })}
          >
            Cancel
          </button>
          {state?.shutter?.status && <div className="text-emerald-400 text-sm">{state.shutter.status}</div>}
        </div>
      </div>
    </div>
  )
}
