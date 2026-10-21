import React, { useCallback, useEffect, useRef, useState } from 'react'
import DynamicIsland from './components/DynamicIsland'
import AppDock from './components/AppDock'
import VirtualCursor from './components/VirtualCursor'
import ShutterStudio from './components/ShutterStudio'
import ShutdownModal from './components/ShutdownModal'
import { Lang, getDict, detectInitialLang } from './i18n'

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

  // In-window keyboard shortcuts (m / v / s). Global shortcuts (Alt+M/V/S)
  // cover the case where the overlay does not hold keyboard focus.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const k = (e.key || '').toLowerCase()
      if (k === 'm') { send({ action: 'set_mode', mode: 'DOCK' }); e.preventDefault() }
      else if (k === 'v') { send({ action: 'toggle_control' }); e.preventDefault() }
      else if (k === 's') { send({ action: 'start_shutter' }); e.preventDefault() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [send])

  // Language: server value wins, persisted in localStorage + config/settings.json
  useEffect(() => {
    const serverLang = state?.settings?.language
    if (serverLang === 'fa' || serverLang === 'en') {
      setLang(serverLang)
      try { localStorage.setItem('ga-lang', serverLang) } catch (e) {}
    }
  }, [state?.settings?.language])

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

  const cursor = state?.cursor || { active: false, x: 0.5, y: 0.5, clicking: false }
  const mode = state?.mode || 'STANDBY'
  const hands = state?.hands || []

  const fireClick = useCallback((el: HTMLElement | null) => {
    if (!el) return
    actionLockRef.current = performance.now() + ACTION_LOCK_MS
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

  useEffect(() => {
    const interactive = Boolean(cursor.active || mode === 'DOCK' || mode === 'SHUTTER')
    ;(window as any).electronAPI?.setIgnoreMouseEvents(!interactive, { forward: true })
  }, [cursor.active, mode])

  return (
    <ErrorBoundary>
      <div className="app-root">
        <VirtualCursor cursor={cursor} dwell={dwell} rippleKey={rippleKey} />
        <DynamicIsland state={state} connected={connected} t={t} lang={lang} onToggleLang={toggleLang} handHoverId={handHoverId} />
        {mode === 'DOCK' && (
          <AppDock state={state} send={send} handHoverId={handHoverId} t={t} />
        )}
        {mode === 'SHUTTER' && (
          <ShutterStudio state={state} hands={hands} send={send} handHoverId={handHoverId} t={t} lang={lang} onToggleLang={toggleLang} />
        )}
        {mode === 'SHUTDOWN_COUNTDOWN' && (
          <ShutdownModal state={state} send={send} handHoverId={handHoverId} t={t} />
        )}
      </div>
    </ErrorBoundary>
  )
}
