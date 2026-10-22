import React, { useMemo, useState } from 'react'
import { motion } from 'framer-motion'
import { playHover, playWindowSnap } from '../utils/soundFx'

/**
 * Spatial Window Manager switcher (v2.0).
 *
 * Renders every open top-level window as a floating frosted-glass card.
 * The virtual (pinch-midpoint) cursor can hover + pinch a card to focus that
 * window and leave WINDOW mode.
 */
export default function WindowSwitcher({ state, send, handHoverId, t, cursor }: any) {
  const windows: any[] = state?.window?.windows || []
  const activeTitle = state?.window?.active_title || ''
  const [selected, setSelected] = useState<number | null>(null)

  const cards = useMemo(() => windows.slice(0, 12), [windows])

  /** Focus a window by its Win32 handle and exit WINDOW mode. */
  const focus_window = (hwnd: number) => {
    playWindowSnap()
    send({ action: 'window_action', op: 'focus', hwnd })
  }

  const snap = (op: string) => {
    playWindowSnap()
    send({ action: 'window_action', op })
  }

  // The virtual cursor hovers a card -> highlight it.
  const hoveredCard = (index: number) => {
    if (handHoverId === `window-card-${index}`) {
      setSelected(index)
      return true
    }
    return false
  }

  return (
    <div className="pointer-events-none fixed inset-0 z-50 flex items-start justify-center pt-[210px]">
      <div dir={t.dir} className="pointer-events-auto w-[860px]">
        <div className="glass-modal rounded-[28px] p-5">
          <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-[28px] opacity-[0.12]" />
          <div className="relative z-10">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h2 className="text-base font-semibold text-white">{t.window.title}</h2>
                <p className="text-[11px] text-white/45">{t.window.subtitle}</p>
              </div>
              <div className="flex gap-1.5">
                {(['snap_left', 'snap_right', 'maximize', 'minimize'] as const).map((op) => (
                  <button
                    key={op}
                    data-interactive="true"
                    data-id={`window-${op}`}
                    data-hand-hover={handHoverId === `window-${op}`}
                    onMouseEnter={playHover}
                    onClick={() => snap(op)}
                    className="glass-card rounded-xl px-3 py-1.5 text-[11px] text-white/80"
                  >
                    {op === 'snap_left'
                      ? t.window.snapLeft
                      : op === 'snap_right'
                        ? t.window.snapRight
                        : op === 'maximize'
                          ? t.window.maximize
                          : t.window.minimize}
                  </button>
                ))}
              </div>
            </div>

            {cards.length === 0 ? (
              <div className="rounded-xl border border-dashed border-white/15 px-4 py-6 text-center text-xs text-white/40">
                {t.window.empty}
              </div>
            ) : (
              <div className="grid grid-cols-3 gap-2.5">
                {cards.map((win, index) => {
                  const hovered = hoveredCard(index)
                  const isActive = win.title === activeTitle
                  return (
                    <motion.button
                      key={win.hwnd}
                      data-interactive="true"
                      data-id={`window-card-${index}`}
                      data-hand-hover={hovered}
                      onMouseEnter={playHover}
                      onClick={() => focus_window(win.hwnd)}
                      whileHover={{ y: -3 }}
                      className={`glass-card relative rounded-2xl px-3.5 py-3 text-left ${
                        isActive ? 'border-cyan-300/70' : ''
                      } ${hovered ? 'ring-2 ring-cyan-300/50' : ''}`}
                    >
                      <div className="flex items-start gap-2">
                        <span className="mt-0.5 h-7 w-7 shrink-0 rounded-lg bg-gradient-to-br from-cyan-400/60 to-emerald-400/40" />
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-[13px] font-medium text-white/90">
                            {win.title}
                          </div>
                          <div className="mt-0.5 text-[10px] text-white/40">
                            {win.minimized ? t.window.minimize : `${win.rect[2]}×${win.rect[3]}`}
                          </div>
                        </div>
                      </div>
                      {isActive && (
                        <span className="absolute right-2 top-2 rounded-full bg-cyan-400/20 px-1.5 py-px text-[9px] font-bold tracking-wider text-cyan-200">
                          {t.window.active}
                        </span>
                      )}
                    </motion.button>
                  )
                })}
              </div>
            )}

            <div className="mt-3 text-[10px] text-white/35">
              {cursor?.active
                ? `${t.window.focus}: pinch a card · ${t.window.switcher}`
                : t.window.subtitle}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
