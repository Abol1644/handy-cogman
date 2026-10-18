import React from 'react'

export default function ShutdownModal({ state, send, handHoverId }: any) {
  const remaining = state?.shutdown?.remaining ?? 0
  const dryRun = state?.shutdown?.dry_run
  const pct = Math.max(0, Math.min(1, remaining / 5))
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md">
      <div className="w-[420px] rounded-3xl bg-zinc-900/90 border border-white/10 shadow-2xl p-8 flex flex-col items-center gap-4">
        <div className="text-white text-2xl font-semibold">Shutting Down</div>
        {dryRun && <div className="text-amber-400 text-sm">[DRY-RUN]</div>}
        <svg width="160" height="160" viewBox="0 0 160 160">
          <circle cx="80" cy="80" r="70" stroke="rgba(255,255,255,0.15)" strokeWidth="8" fill="none" />
          <circle
            cx="80" cy="80" r="70"
            stroke="#ef4444"
            strokeWidth="8"
            fill="none"
            strokeDasharray={2 * Math.PI * 70}
            strokeDashoffset={(1 - pct) * 2 * Math.PI * 70}
            strokeLinecap="round"
            transform="rotate(-90 80 80)"
          />
          <text x="80" y="86" textAnchor="middle" fill="white" fontSize="28" fontWeight="bold">
            {remaining.toFixed(1)}
          </text>
        </svg>
        <button
          data-interactive="true"
          data-id="shutdown-cancel"
          data-hand-hover={handHoverId === 'shutdown-cancel'}
          className="px-6 py-3 rounded-xl bg-white/15 text-white hover:bg-white/25 data-[hand-hover=true]:ring-4 data-[hand-hover=true]:ring-cyan-300/70"
          onClick={() => send({ action: 'cancel_shutdown' })}
        >
          Cancel (ESC / Tap)
        </button>
      </div>
    </div>
  )
}
