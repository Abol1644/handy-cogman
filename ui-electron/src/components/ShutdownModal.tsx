import React from 'react'

export default function ShutdownModal({ state, send, handHoverId, t }: any) {
  const remaining = state?.shutdown?.remaining ?? 0
  const dryRun = state?.shutdown?.dry_run
  const pct = Math.max(0, Math.min(1, remaining / 5))
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div
        dir={t.dir}
        data-interactive="true"
        data-id="shutdown-panel"
        className="glass-modal w-[420px] rounded-3xl p-8 flex flex-col items-center gap-4"
      >
        <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-3xl opacity-[0.14]" />
        <div className="relative z-10 text-white text-2xl font-semibold">{t.shutdown.title}</div>
        {dryRun && <div className="relative z-10 text-amber-400 text-sm">{t.shutdown.dryRun}</div>}
        <svg className="relative z-10" width="160" height="160" viewBox="0 0 160 160">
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
          <text x="80" y="86" textAnchor="middle" fill="white" fontSize="28" fontWeight="bold" className="num-fa">
            {remaining.toFixed(1)}
          </text>
        </svg>
        <button
          data-interactive="true"
          data-id="shutdown-cancel"
          data-hand-hover={handHoverId === 'shutdown-cancel'}
          className="glass-card pointer-events-auto relative z-10 px-6 py-3 rounded-xl text-white"
          onClick={() => send({ action: 'cancel_shutdown' })}
        >
          {t.shutdown.cancel}
        </button>
      </div>
    </div>
  )
}
