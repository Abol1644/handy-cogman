import React, { useCallback, useEffect, useRef, useState } from 'react'
import DynamicIsland from './components/DynamicIsland'
import AppDock from './components/AppDock'
import VirtualCursor from './components/VirtualCursor'
import ShutterStudio from './components/ShutterStudio'
import ShutdownModal from './components/ShutdownModal'
import WindowSwitcher from './components/WindowSwitcher'
import ClipboardRing from './components/ClipboardRing'
import CalibrationWizard from './components/CalibrationWizard'
import DebugDashboard from './components/DebugDashboard'
import VoicePill from './components/VoicePill'
import TutorialOverlay from './components/TutorialOverlay'
import { Lang, getDict, detectInitialLang } from './i18n'
import { playClick, resumeAudio, setSoundFxEnabled } from './utils/soundFx'

const WS_URL = 'ws://127.0.0.1:8765'
const DWELL_MS = 1000
const ACTION_LOCK_MS = 700

class ErrorBoundary extends React.Component<{ children: React.ReactNode }, { hasError: boolean }> {
  constructor(props: any) {
    super(props)
    this.state = { hasError: false }
  }
  static getDerivedStateFromError() {
    return { hasError: true }
  }
  componentDidCatch(err: any) {
    console.error('Overlay error:', err)
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="pointer-events-none fixed inset-x-0 top-2 flex justify-center">
          <div className="rounded-full border border-red-500/30 bg-black/80 px-4 py-1 text-[11px] text-red-300">
            UI recovered
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

export default function App() {
  const [state, setState] = useState<any>(null)
  const [connected, setConnected] = useState(false)
  const [handHoverId, setHandHoverId] = useState<string | null>(null)
  const [dwell, setDwell] = useState(0)
  const [rippleKey, setRippleKey] = useState(0)
  const [lang, setLang] = useState<Lang>(detectInitialLang())

  const wsRef = useRef<WebSocket | null>(null)
  const hoverRef = useRef<string | null>(null)
  const dwellStartRef = useRef<number>(0)
  const clickedRef = useRef(false)
  const actionLockRef = useRef<number>(0)

  const t = getDict(lang)

  // Derived from the backend snapshot; declared early so effects can depend on them.
  const cursor = state?.cursor || { active: false, x: 0.5, y: 0.5, clicking: false }
  const mode = state?.mode || 'STANDBY'
  const hands = state?.hands || []

  useEffect(() => {
    let ws: WebSocket | null = null
    let timer: any
    const connect = () => {
      try {
        ws = new WebSocket(WS_URL)
      } catch (e) {
        timer = setTimeout(connect, 1000)
        return
      }
      wsRef.current = ws
      ws.onopen = () => setConnected(true)
      ws.onclose = () => {
        setConnected(false)
        timer = setTimeout(connect, 1000)
      }
      ws.onerror = () => {
        try { ws?.close() } catch (e) {}
      }
      ws.onmessage = (ev: MessageEvent) => {
        try { setState(JSON.parse(ev.data)) } catch {}
      }
    }
    connect()
    return () => {
      if (ws) ws.close()
      clearTimeout(timer)
    }
  }, [])

  const send = useCallback((cmd: any) => {
    const s = wsRef.current
    if (s && s.readyState === WebSocket.OPEN) {
      try { s.send(JSON.stringify(cmd)) } catch (e) {}
    }
  }, [])

  // Tray / global-shortcut commands coming from the Electron main process.
  useEffect(() => {
    const api = (window as any).electronAPI
    if (api?.onCommand) {
      api.onCommand((cmd: any) => {
        if (cmd?.action === 'toggle_control') {
          send({ action: 'toggle_control' })
        } else {
          send(cmd)
        }
      })
    }
  }, [send])

  // In-window keyboard shortcuts (m / v / s / c / ESC). Global shortcuts
  // (Alt+M/V/S/C) cover the case where the overlay does not hold keyboard
  // focus.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // Never hijack typing inside the Action Studio form fields.
      const target = e.target as HTMLElement | null
      if (target) {
        const tag = (target.tagName || '').toUpperCase()
        if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable) {
          return
        }
      }
      // Tutorial lockdown: only ESC (handled below) may act while onboarding.
      if (mode === 'TUTORIAL' && e.key !== 'Escape') {
        return
      }
      const k = (e.key || '').toLowerCase()
      if (k === 'm') { send({ action: 'set_mode', mode: 'DOCK' }); e.preventDefault() }
      else if (k === 'v') { send({ action: 'toggle_control' }); e.preventDefault() }
      else if (k === 's') { send({ action: 'start_shutter' }); e.preventDefault() }
      else if (k === 'c') { send({ action: 'toggle_vision' }); e.preventDefault() }
      else if (k === 'w') { send({ action: 'toggle_window_mode' }); e.preventDefault() }
      else if (k === 'b') { send({ action: 'toggle_air_clipboard' }); e.preventDefault() }
      else if (k === 'k') { send({ action: 'start_calibration' }); e.preventDefault() }
      else if (k === 'd') { send({ action: 'toggle_debug' }); e.preventDefault() }
      else if (k === 't') { send({ action: 'start_tutorial' }); e.preventDefault() }
      else if (e.key === 'Escape') {
        // ESC is contextual: it must never quit the app, only cancel the
        // top-most overlay surface (shutdown countdown first - safety critical).
        if (mode === 'SHUTDOWN_COUNTDOWN') { send({ action: 'cancel_shutdown' }); e.preventDefault() }
        else if (mode === 'TUTORIAL') { send({ action: 'cancel_tutorial' }); e.preventDefault() }
        else if (mode === 'CALIBRATION') { send({ action: 'cancel_calibration' }); e.preventDefault() }
        else if (mode === 'WINDOW') { send({ action: 'set_mode', mode: 'STANDBY' }); e.preventDefault() }
        else if (mode === 'CLIPBOARD') { send({ action: 'set_mode', mode: 'STANDBY' }); e.preventDefault() }
        else if (mode === 'SHUTTER') { send({ action: 'cancel_shutter' }); e.preventDefault() }
        else if (mode === 'DOCK') { send({ action: 'set_mode', mode: 'STANDBY' }); e.preventDefault() }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [send, mode])

  // Language: server value wins, persisted in localStorage + config/settings.json
  useEffect(() => {
    const serverLang = state?.settings?.language
    if (serverLang === 'fa' || serverLang === 'en') {
      setLang(serverLang)
      try { localStorage.setItem('ga-lang', serverLang) } catch (e) {}
    }
  }, [state?.settings?.language])

  // v2.0: UI sound FX mute state (persisted by the backend in settings.json)
  useEffect(() => {
    const enabled = state?.settings?.sound_fx_enabled
    if (typeof enabled === 'boolean') setSoundFxEnabled(enabled)
  }, [state?.settings?.sound_fx_enabled])

  // Web Audio needs a user gesture before it can start: unlock it on the
  // first interaction of any kind.
  useEffect(() => {
    const unlock = () => resumeAudio()
    window.addEventListener('pointerdown', unlock, { once: true })
    window.addEventListener('keydown', unlock, { once: true })
    return () => {
      window.removeEventListener('pointerdown', unlock)
      window.removeEventListener('keydown', unlock)
    }
  }, [])

  useEffect(() => {
    const el = document.documentElement
    const body = document.body
    el.lang = lang
    el.dir = lang === 'fa' ? 'rtl' : 'ltr'
    el.classList.toggle('font-fa', lang === 'fa')
    el.classList.toggle('font-en', lang === 'en')
    body.classList.toggle('font-fa', lang === 'fa')
    body.classList.toggle('font-en', lang === 'en')
  }, [lang])

  const toggleLang = useCallback(() => {
    const next: Lang = lang === 'en' ? 'fa' : 'en'
    setLang(next)
    try { localStorage.setItem('ga-lang', next) } catch (e) {}
    send({ action: 'set_language', lang: next })
  }, [lang, send])

  const fireClick = useCallback((el: HTMLElement | null) => {
    if (!el) return
    actionLockRef.current = performance.now() + ACTION_LOCK_MS
    playClick()
    try { el.click() } catch (e) {}
    setRippleKey((k) => k + 1)
  }, [])

  // Dwell-to-click + DOM hit testing
  useEffect(() => {
    const iv = setInterval(() => {
      if (!cursor.active) {
        setHandHoverId(null)
        setDwell(0)
        hoverRef.current = null
        clickedRef.current = false
        return
      }
      const px = Math.max(0, Math.min(window.innerWidth - 1, cursor.x * window.innerWidth))
      const py = Math.max(0, Math.min(window.innerHeight - 1, cursor.y * window.innerHeight))
      const target = document.elementFromPoint(px, py) as HTMLElement | null
      const el = target?.closest('[data-interactive="true"]') as HTMLElement | null
      const id = el?.getAttribute('data-id') || null
      if (id !== hoverRef.current) {
        hoverRef.current = id
        dwellStartRef.current = performance.now()
        clickedRef.current = false
        setDwell(0)
      }
      setHandHoverId(id)
      if (el) {
        const now = performance.now()
        if (now < actionLockRef.current) {
          setDwell(0)
          return
        }
        // Do not let the dwell assist fight the pinch-to-click gesture.
        if ((cursor.pinch_progress || 0) > 0.45) {
          setDwell(0)
          return
        }
        const p = Math.min(1, (now - dwellStartRef.current) / DWELL_MS)
        setDwell(p)
        if (p >= 1 && !clickedRef.current) {
          clickedRef.current = true
          fireClick(el)
        }
      } else {
        setDwell(0)
      }
    }, 40)
    return () => clearInterval(iv)
  }, [cursor.active, cursor.x, cursor.y, cursor.pinch_progress, fireClick])

  // Pinch / index-tap click edge from backend
  useEffect(() => {
    if (!cursor.clicking) return
    const px = Math.max(0, Math.min(window.innerWidth - 1, cursor.x * window.innerWidth))
    const py = Math.max(0, Math.min(window.innerHeight - 1, cursor.y * window.innerHeight))
    const target = document.elementFromPoint(px, py) as HTMLElement | null
    const el = target?.closest('[data-interactive="true"]') as HTMLElement | null
    fireClick(el)
  }, [cursor.clicking, fireClick])

  // Mouse capture policy: the overlay is click-through ONLY while idle
  // (STANDBY) and no hand cursor is present. Every panel/modal mode - most
  // importantly SHUTDOWN_COUNTDOWN - must capture the mouse so its Cancel
  // button stays physically clickable. CONTROL mode is only a HUD pill, so the
  // desktop must remain clickable while it is active.
  const PANEL_MODES = ['DOCK', 'SHUTTER', 'SHUTDOWN_COUNTDOWN', 'WINDOW', 'CLIPBOARD', 'CALIBRATION', 'TUTORIAL']
  useEffect(() => {
    const interactive = Boolean(cursor.active || PANEL_MODES.includes(mode))
    ;(window as any).electronAPI?.setIgnoreMouseEvents(!interactive, { forward: true })
  }, [cursor.active, mode])

  return (
    <ErrorBoundary>
      <div className="app-root">
        <VirtualCursor cursor={cursor} dwell={dwell} rippleKey={rippleKey} />
        <DynamicIsland state={state} connected={connected} t={t} lang={lang} onToggleLang={toggleLang} handHoverId={handHoverId} send={send} />
        {mode === 'DOCK' && (
          <AppDock state={state} send={send} handHoverId={handHoverId} t={t} />
        )}
        {mode === 'SHUTTER' && (
          <ShutterStudio state={state} hands={hands} send={send} handHoverId={handHoverId} t={t} lang={lang} onToggleLang={toggleLang} />
        )}
        {mode === 'SHUTDOWN_COUNTDOWN' && (
          <ShutdownModal state={state} send={send} handHoverId={handHoverId} t={t} />
        )}
        {mode === 'WINDOW' && (
          <WindowSwitcher state={state} send={send} handHoverId={handHoverId} t={t} cursor={cursor} />
        )}
        {mode === 'CLIPBOARD' && (
          <ClipboardRing state={state} send={send} handHoverId={handHoverId} t={t} cursor={cursor} />
        )}
        {mode === 'CALIBRATION' && (
          <CalibrationWizard state={state} send={send} handHoverId={handHoverId} t={t} />
        )}
        {state?.debug?.active === true && (
          <DebugDashboard state={state} send={send} handHoverId={handHoverId} t={t} />
        )}
        {state?.voice?.ptt_active === true && (
          <VoicePill state={state} send={send} handHoverId={handHoverId} t={t} />
        )}
        {mode === 'TUTORIAL' && (
          <TutorialOverlay state={state} send={send} handHoverId={handHoverId} t={t} cursor={cursor} />
        )}
      </div>
    </ErrorBoundary>
  )
}
