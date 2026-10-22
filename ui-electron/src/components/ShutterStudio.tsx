import React, { useEffect, useMemo, useRef, useState } from 'react'
import { playClick, playHover } from '../utils/soundFx'

/** Action types a user can create in the Action Studio. */
const ACTION_TYPES = ['hotkey', 'powershell', 'url', 'webhook', 'macro', 'python_plugin'] as const
type ActionType = (typeof ACTION_TYPES)[number]

interface MacroStep {
  /** Stable identity so React does not reuse the wrong DOM node. */
  key: string
  type: string
  target: string
  delay_ms: number
}

const STEP_TYPES = ['hotkey', 'powershell', 'url', 'webhook', 'system'] as const

let stepSeq = 0
const newStep = (): MacroStep => ({
  key: `step-${Date.now().toString(36)}-${(stepSeq += 1)}`,
  type: 'hotkey',
  target: '',
  delay_ms: 0,
})

function typeLabel(t: any, type: string): string {
  const map = t?.actionTypes || {}
  return map[type] || type
}

export default function ShutterStudio({ state, hands, send, handHoverId, t, lang, onToggleLang }: any) {
  const canvasRef = useRef<HTMLCanvasElement>(null)

  // ------------------------------------------------------------------ //
  // Hand skeleton preview
  // ------------------------------------------------------------------ //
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
  const bindings = (state?.shutter?.bindings || {}) as Record<string, boolean>
  const actions: any[] = state?.actions || []

  // ------------------------------------------------------------------ //
  // Builder state
  // ------------------------------------------------------------------ //
  const [showBuilder, setShowBuilder] = useState(false)
  const [draftName, setDraftName] = useState('')
  const [draftType, setDraftType] = useState<ActionType>('hotkey')
  const [draftTarget, setDraftTarget] = useState('')
  const [draftWebhookUrl, setDraftWebhookUrl] = useState('')
  const [draftWebhookMethod, setDraftWebhookMethod] = useState('POST')
  const [draftSteps, setDraftSteps] = useState<MacroStep[]>([newStep()])
  const [busyId, setBusyId] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const noticeTimer = useRef<number | null>(null)

  // v2.0: the backend echoes the result of the last action (create / test /
  // delete / reload) in `state.action_result`.
  const actionResult = state?.action_result || null
  const actionResultId = actionResult?.id ?? 0
  const prevResultId = useRef(0)
  useEffect(() => {
    if (!actionResultId || actionResultId === prevResultId.current) return
    prevResultId.current = actionResultId
    if (actionResult?.ok) {
      setNotice(actionResult?.detail ? String(actionResult.detail) : 'OK')
    } else {
      setNotice(actionResult?.error ? String(actionResult.error) : 'ERROR')
    }
    setBusyId(null)
    if (noticeTimer.current) window.clearTimeout(noticeTimer.current)
    noticeTimer.current = window.setTimeout(() => setNotice(null), 2400)
  }, [actionResultId, actionResult])

  // Always clear the pending timers when the panel unmounts.
  useEffect(() => {
    return () => {
      if (noticeTimer.current) window.clearTimeout(noticeTimer.current)
    }
  }, [])

  const builtinLabels = useMemo(() => (t?.shutter?.actions || {}) as Record<string, string>, [t])

  const labelFor = (action: any): string => {
    if (action?.builtin && builtinLabels[action.id]) return builtinLabels[action.id]
    return action?.name || action?.id || ''
  }

  const resetBuilder = () => {
    setDraftName('')
    setDraftType('hotkey')
    setDraftTarget('')
    setDraftWebhookUrl('')
    setDraftWebhookMethod('POST')
    setDraftSteps([newStep()])
  }

  const createAction = () => {
    const name = draftName.trim() || draftTarget.trim() || 'Action'
    const spec: any = { name, type: draftType }
    if (draftType === 'webhook') {
      spec.target = draftWebhookUrl.trim()
      spec.params = { url: draftWebhookUrl.trim(), method: draftWebhookMethod }
    } else {
      spec.target = draftTarget.trim()
    }
    if (draftType === 'macro') {
      spec.steps = draftSteps
        .filter((s) => (s.target || '').trim().length > 0)
        .map((s) => ({ type: s.type, target: s.target.trim(), delay_ms: Number(s.delay_ms) || 0 }))
    }
    send({ action: 'create_action', action_spec: spec })
    playClick()
    resetBuilder()
    setShowBuilder(false)
  }

  const runTest = (id: string) => {
    setBusyId(id)
    send({ action: 'test_action', id })
    playClick()
  }

  const removeAction = (id: string) => {
    send({ action: 'delete_action', id })
    playClick()
  }

  const reloadPlugins = () => {
    send({ action: 'reload_plugins' })
    playClick()
  }

  const targetPlaceholder = (): string => {
    switch (draftType) {
      case 'hotkey':
        return 'ctrl+shift+esc'
      case 'powershell':
        return 'Get-Date  ·  C:\\tools\\thing.ps1'
      case 'url':
        return 'https://…  ·  spotify:'
      case 'webhook':
        return 'https://example.com/hook'
      case 'python_plugin':
        return 'my_plugin.py'
      default:
        return t.studio.targetPlaceholder
    }
  }

  const targetLabel = (): string => {
    if (draftType === 'webhook') return t.studio.webhookUrl
    if (draftType === 'python_plugin') return t.studio.pluginFile
    return t.studio.target
  }

  const inputClass =
    'w-full rounded-lg border border-white/15 bg-black/35 px-3 py-1.5 text-xs text-white/90 outline-none placeholder:text-white/30 focus:border-cyan-300/60'

  return (
    <div className="pointer-events-none fixed inset-0 z-50 flex items-start justify-center pt-[168px]">
      <div dir={t.dir} className="glass-modal pointer-events-auto w-[880px] rounded-[28px] p-6">
        {/* frosted grain */}
        <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-[28px] opacity-[0.14]" />
        <div className="relative z-10">
          {/* ---------------------------------------------------------- */}
          {/* Header                                                     */}
          {/* ---------------------------------------------------------- */}
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-lg font-semibold tracking-wide text-white">{t.studio.title}</h2>
              <p className="text-[11px] text-white/45">{t.studio.subtitle}</p>
            </div>
            <div className="flex items-center gap-2">
              <button
                data-interactive="true"
                data-id="shutter-reload"
                data-hand-hover={handHoverId === 'shutter-reload'}
                onClick={reloadPlugins}
                onMouseEnter={playHover}
                className="glass-card rounded-xl px-3 py-1.5 text-[11px] text-white/75"
              >
                {t.studio.reload}
              </button>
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
            {/* ------------------------------------------------------ */}
            {/* Left: hand preview                                     */}
            {/* ------------------------------------------------------ */}
            <div className="w-[320px] shrink-0">
              <div className="glass-card relative h-[264px] overflow-hidden rounded-2xl">
                <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-2xl opacity-[0.12]" />
                <canvas ref={canvasRef} className="relative z-10 h-full w-full" />
                {active && (
                  <div className="absolute inset-0 z-20 flex items-center justify-center">
                    <div className="num-fa text-5xl font-bold text-cyan-300">{countdown.toFixed(1)}s</div>
                  </div>
                )}
              </div>
              {status && (
                <div className="mt-3 text-sm font-semibold text-emerald-400">
                  {status === 'SAVED!' ? t.shutter.saved : status}
                </div>
              )}
              {notice && <div className="mt-2 text-xs font-semibold text-cyan-200">{notice}</div>}
            </div>

            {/* ------------------------------------------------------ */}
            {/* Right: action catalogue + builder                      */}
            {/* ------------------------------------------------------ */}
            <div className="flex w-1/2 flex-col gap-2">
              <button
                data-interactive="true"
                data-id="shutter-new-action"
                data-hand-hover={handHoverId === 'shutter-new-action'}
                onClick={() => {
                  setShowBuilder((v) => !v)
                  resetBuilder()
                  playClick()
                }}
                onMouseEnter={playHover}
                className="rounded-xl border border-cyan-300/40 bg-cyan-400/10 px-4 py-2 text-left text-sm font-semibold text-cyan-100"
              >
                {t.studio.newAction}
              </button>

              {/* ---------------- Builder ---------------- */}
              {showBuilder && (
                <div className="glass-card flex flex-col gap-2 rounded-2xl p-3">
                  <div className="flex flex-col gap-1">
                    <span className="text-[10px] uppercase tracking-widest text-white/40">
                      {t.studio.name}
                    </span>
                    <input
                      data-interactive="true"
                      data-id="shutter-builder-name"
                      value={draftName}
                      onChange={(e) => setDraftName(e.target.value)}
                      placeholder={t.studio.namePlaceholder}
                      className={inputClass}
                    />
                  </div>

                  <div className="flex gap-2">
                    <div className="flex flex-1 flex-col gap-1">
                      <span className="text-[10px] uppercase tracking-widest text-white/40">
                        {t.studio.type}
                      </span>
                      <select
                        data-interactive="true"
                        data-id="shutter-builder-type"
                        value={draftType}
                        onChange={(e) => setDraftType(e.target.value as ActionType)}
                        className={inputClass}
                      >
                        {ACTION_TYPES.map((ty) => (
                          <option key={ty} value={ty} className="bg-black/80">
                            {typeLabel(t, ty)}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="flex flex-1 flex-col gap-1">
                      <span className="text-[10px] uppercase tracking-widest text-white/40">
                        {targetLabel()}
                      </span>
                      <input
                        data-interactive="true"
                        data-id="shutter-builder-target"
                        value={draftType === 'webhook' ? draftWebhookUrl : draftTarget}
                        onChange={(e) =>
                          draftType === 'webhook'
                            ? setDraftWebhookUrl(e.target.value)
                            : setDraftTarget(e.target.value)
                        }
                        placeholder={targetPlaceholder()}
                        className={inputClass}
                      />
                    </div>
                  </div>

                  {draftType === 'webhook' && (
                    <div className="flex gap-2">
                      <div className="flex flex-col gap-1">
                        <span className="text-[10px] uppercase tracking-widest text-white/40">
                          {t.studio.webhookMethod}
                        </span>
                        <select
                          data-interactive="true"
                          data-id="shutter-builder-method"
                          value={draftWebhookMethod}
                          onChange={(e) => setDraftWebhookMethod(e.target.value)}
                          className={inputClass}
                        >
                          {['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map((m) => (
                            <option key={m} value={m} className="bg-black/80">
                              {m}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  )}

                  {draftType === 'macro' && (
                    <div className="flex flex-col gap-1">
                      <span className="text-[10px] uppercase tracking-widest text-white/40">
                        {t.studio.steps}
                      </span>
                      {draftSteps.map((step, index) => (
                        <div key={step.key} className="flex items-center gap-1">
                          <select
                            data-interactive="true"
                            data-id={`shutter-step-type-${index}`}
                            value={step.type}
                            onChange={(e) => {
                              const next = [...draftSteps]
                              next[index] = { ...step, type: e.target.value }
                              setDraftSteps(next)
                            }}
                            className={`${inputClass} w-28`}
                          >
                            {STEP_TYPES.map((s) => (
                              <option key={s} value={s} className="bg-black/80">
                                {typeLabel(t, s)}
                              </option>
                            ))}
                          </select>
                          <input
                            data-interactive="true"
                            data-id={`shutter-step-target-${index}`}
                            value={step.target}
                            onChange={(e) => {
                              const next = [...draftSteps]
                              next[index] = { ...step, target: e.target.value }
                              setDraftSteps(next)
                            }}
                            placeholder={t.studio.stepTarget}
                            className={inputClass}
                          />
                          <input
                            data-interactive="true"
                            data-id={`shutter-step-delay-${index}`}
                            type="number"
                            value={step.delay_ms}
                            onChange={(e) => {
                              const next = [...draftSteps]
                              next[index] = { ...step, delay_ms: Number(e.target.value) || 0 }
                              setDraftSteps(next)
                            }}
                            title={t.studio.stepDelay}
                            className={`${inputClass} w-20`}
                          />
                          <button
                            data-interactive="true"
                            data-id={`shutter-step-remove-${index}`}
                            onClick={() => setDraftSteps(draftSteps.filter((s) => s.key !== step.key))}
                            className="rounded-lg px-2 py-1 text-xs text-red-200/70 hover:text-red-100"
                          >
                            ✕
                          </button>
                        </div>
                      ))}
                      <button
                        data-interactive="true"
                        data-id="shutter-step-add"
                        onClick={() => setDraftSteps([...draftSteps, newStep()])}
                        className="self-start rounded-lg border border-white/15 px-2 py-1 text-[11px] text-white/70"
                      >
                        {t.studio.addStep}
                      </button>
                    </div>
                  )}

                  <div className="mt-1 flex gap-2">
                    <button
                      data-interactive="true"
                      data-id="shutter-builder-create"
                      data-hand-hover={handHoverId === 'shutter-builder-create'}
                      onClick={createAction}
                      className="rounded-xl bg-cyan-400/20 px-4 py-1.5 text-xs font-semibold text-cyan-100"
                    >
                      {t.studio.create}
                    </button>
                    <button
                      data-interactive="true"
                      data-id="shutter-builder-cancel"
                      onClick={() => {
                        setShowBuilder(false)
                        resetBuilder()
                      }}
                      className="rounded-xl px-4 py-1.5 text-xs text-white/60"
                    >
                      {t.studio.cancel}
                    </button>
                  </div>
                </div>
              )}

              {/* ---------------- Action list ---------------- */}
              <div className="flex max-h-[286px] flex-col gap-1.5 overflow-y-auto pr-1">
                {actions.length === 0 && (
                  <div className="rounded-xl border border-dashed border-white/15 px-4 py-3 text-xs text-white/40">
                    {t.studio.empty}
                  </div>
                )}
                {actions.map((action) => {
                  const id = action.id
                  const isSel = selected === id
                  const isBound = !!bindings[id]
                  const deletable = !action.builtin && action.source !== 'plugin'
                  const sourceLabel =
                    action.source === 'builtin'
                      ? t.studio.builtin
                      : action.source === 'plugin'
                        ? t.studio.plugin
                        : t.studio.custom
                  return (
                    <div
                      key={id}
                      className={`glass-card flex items-center gap-2 rounded-xl px-3 py-2 ${
                        isSel ? 'border-cyan-300/80' : ''
                      }`}
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="truncate text-[13px] text-white/90">{labelFor(action)}</span>
                          {isBound && (
                            <span className="rounded-full bg-emerald-400/20 px-1.5 py-px text-[9px] font-bold tracking-wider text-emerald-300">
                              {t.studio.bound}
                            </span>
                          )}
                        </div>
                        <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-white/40">
                          <span className="rounded bg-white/10 px-1.5 py-px">{typeLabel(t, action.type)}</span>
                          <span>{sourceLabel}</span>
                          {action.target && <span className="truncate">· {action.target}</span>}
                        </div>
                      </div>

                      <button
                        data-interactive="true"
                        data-id={`shutter-bind-${id}`}
                        data-hand-hover={handHoverId === `shutter-bind-${id}`}
                        onClick={() => send({ action: 'start_shutter', slot: id })}
                        onMouseEnter={playHover}
                        title={t.studio.bind}
                        className="rounded-lg border border-cyan-300/30 px-2 py-1 text-[10px] font-semibold text-cyan-200"
                      >
                        {t.studio.bind}
                      </button>
                      <button
                        data-interactive="true"
                        data-id={`shutter-test-${id}`}
                        data-hand-hover={handHoverId === `shutter-test-${id}`}
                        onClick={() => runTest(id)}
                        onMouseEnter={playHover}
                        title={t.studio.test}
                        className="rounded-lg border border-white/15 px-2 py-1 text-[10px] text-white/70"
                      >
                        {busyId === id ? t.studio.testing : t.studio.test}
                      </button>
                      {deletable && (
                        <button
                          data-interactive="true"
                          data-id={`shutter-delete-${id}`}
                          data-hand-hover={handHoverId === `shutter-delete-${id}`}
                          onClick={() => removeAction(id)}
                          onMouseEnter={playHover}
                          title={t.studio.delete}
                          className="rounded-lg border border-red-400/20 px-2 py-1 text-[10px] text-red-200/80"
                        >
                          {t.studio.delete}
                        </button>
                      )}
                    </div>
                  )
                })}
              </div>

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
        </div>
      </div>
    </div>
  )
}
