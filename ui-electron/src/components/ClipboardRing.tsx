import React, { useEffect, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import { playDrop, playGrab, playHover } from '../utils/soundFx'

/**
 * Air Clipboard ring (v2.0).
 *
 * A glassmorphic arc / carousel of the last 10 clipboard items. Pinching a
 * card copies it to the clipboard, pastes it into the foreground window and
 * closes the ring.
 */
const RING_SIZE = 10

export default function ClipboardRing({ state, send, handHoverId, t, cursor }: any) {
  const items: any[] = (state?.clipboard?.items || []).slice(0, RING_SIZE)
  const holding = !!state?.clipboard?.holding
  const [active, setActive] = useState(0)
  const swipeRef = useRef<number | null>(null)

  // Horizontal hand swipe rotates the active ring item.
  useEffect(() => {
    const px = cursor?.x
    if (typeof px !== 'number') return
    if (swipeRef.current === null) {
      swipeRef.current = px
      return
    }
    const delta = px - swipeRef.current
    if (Math.abs(delta) > 0.12) {
      setActive((prev) => {
        const next = (prev + (delta > 0 ? 1 : -1) + items.length) % Math.max(1, items.length)
        playHover()
        return next
      })
      swipeRef.current = px
    }
  }, [cursor?.x, items.length])

  const paste = (id: string) => {
    playDrop()
    send({ action: 'clipboard_paste_item', id })
  }

  const grab = () => {
    playGrab()
    send({ action: 'clipboard_grab' })
  }

  const drop = () => {
    playDrop()
    send({ action: 'clipboard_drop' })
  }

  return (
    <div className="pointer-events-none fixed inset-x-0 top-[162px] z-50 flex justify-center">
      <div dir={t.dir} className="pointer-events-auto">
        <div className="glass-modal relative rounded-[26px] px-5 pb-4 pt-3">
          <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-[26px] opacity-[0.12]" />
          <div className="relative z-10">
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <h2 className="text-sm font-semibold text-white">{t.clipboard.ring}</h2>
                {holding && (
                  <span className="rounded-full bg-amber-400/20 px-2 py-px text-[10px] font-bold text-amber-200">
                    {t.clipboard.holding}
                  </span>
                )}
              </div>
              <div className="flex gap-1.5">
                <button
                  data-interactive="true"
                  data-id="clipboard-grab"
                  data-hand-hover={handHoverId === 'clipboard-grab'}
                  onMouseEnter={playHover}
                  onClick={grab}
                  className="glass-card rounded-xl px-3 py-1 text-[11px] text-white/80"
                >
                  {t.clipboard.grab}
                </button>
                <button
                  data-interactive="true"
                  data-id="clipboard-drop"
                  data-hand-hover={handHoverId === 'clipboard-drop'}
                  onMouseEnter={playHover}
                  onClick={drop}
                  className="glass-card rounded-xl px-3 py-1 text-[11px] text-white/80"
                >
                  {t.clipboard.drop}
                </button>
                <button
                  data-interactive="true"
                  data-id="clipboard-clear"
                  data-hand-hover={handHoverId === 'clipboard-clear'}
                  onMouseEnter={playHover}
                  onClick={() => send({ action: 'clipboard_clear' })}
                  className="glass-card rounded-xl px-3 py-1 text-[11px] text-red-200/80"
                >
                  {t.clipboard.clear}
                </button>
              </div>
            </div>

            {items.length === 0 ? (
              <div className="rounded-xl border border-dashed border-white/15 px-4 py-5 text-center text-xs text-white/40">
                {t.clipboard.empty}
              </div>
            ) : (
              <div className="flex items-end gap-2">
                {items.map((item, index) => {
                  const isActive = index === active
                  const hovered = handHoverId === `clipboard-item-${index}`
                  // Arc: the further from the centre, the lower + smaller.
                  const offset = index - active
                  const lift = Math.max(0, 16 - Math.abs(offset) * 4)
                  return (
                    <motion.button
                      key={item.id}
                      data-interactive="true"
                      data-id={`clipboard-item-${index}`}
                      data-hand-hover={hovered}
                      onMouseEnter={() => setActive(index)}
                      onClick={() => paste(item.id)}
                      animate={{ y: -lift, scale: isActive ? 1.06 : 0.94 }}
                      transition={{ type: 'spring', stiffness: 320, damping: 26 }}
                      className={`glass-card flex h-[92px] w-[104px] flex-col justify-between rounded-2xl px-2.5 py-2 text-left ${
                        isActive ? 'border-cyan-300/70' : ''
                      } ${hovered ? 'ring-2 ring-cyan-300/50' : ''}`}
                    >
                      <span className="line-clamp-3 text-[11px] leading-snug text-white/85">
                        {item.preview || item.text}
                      </span>
                      <span className="num-fa text-[9px] text-white/35">
                        {new Date((item.timestamp || 0) * 1000).toLocaleTimeString()}
                      </span>
                    </motion.button>
                  )
                })}
              </div>
            )}

            <div className="mt-2 text-[10px] text-white/35">{t.clipboard.subtitle}</div>
          </div>
        </div>
      </div>
    </div>
  )
}
