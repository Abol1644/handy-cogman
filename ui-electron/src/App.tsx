import React, { useEffect, useRef, useState } from 'react'
import DynamicIsland from './components/DynamicIsland'
import AppDock from './components/AppDock'
import VirtualCursor from './components/VirtualCursor'
import ShutterStudio from './components/ShutterStudio'
import ShutdownModal from './components/ShutdownModal'

const WS_URL = 'ws://127.0.0.1:8765'
const DWELL_MS = 1000

class ErrorBoundary extends React.Component<{ children: React.ReactNode }, { hasError: boolean }> {
  constructor(props: any) {
    super(props)
    this.state = { hasError: false }
  }
  static getDerivedStateFromError() {
    return { hasError: true }
  }
  componentDidCatch(err: any) {
    // Keep the overlay alive even if a child component throws.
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

  const wsRef = useRef<WebSocket | null>(null)
  const hoverRef = useRef<string | null>(null)
  const dwellStartRef = useRef<number>(0)
  const clickedRef = useRef(false)

  useEffect(() => {
    let ws: WebSocket | null = null
    let timer: any
    const connect = () => {
      ws = new WebSocket(WS_URL)
      wsRef.current = ws
      ws.onopen = () => setConnected(true)
      ws.onclose = () => { setConnected(false); timer = setTimeout(connect, 1000) }
      ws.onmessage = (ev: MessageEvent) => {
        try { setState(JSON.parse(ev.data)) } catch {}
      }
    }
    connect()
    return () => { if (ws) ws.close(); clearTimeout(timer) }
  }, [])

  const send = (cmd: any) => {
    const s = wsRef.current
    if (s && s.readyState === WebSocket.OPEN) s.send(JSON.stringify(cmd))
  }

  useEffect(() => {
    const api = (window as any).electronAPI
    if (api?.onCommand) {
      api.onCommand((cmd: any) => send(cmd))
    }
  }, [])

  const cursor = state?.cursor || { active: false, x: 0.5, y: 0.5, clicking: false }
  const mode = state?.mode || 'STANDBY'
  const hands = state?.hands || []

  const fireClick = (el: HTMLElement | null) => {
    if (!el) return
    el.click()
    setRippleKey((k) => k + 1)
  }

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
      const target = (document.elementFromPoint(px, py) as HTMLElement | null)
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
        const p = Math.min(1, (performance.now() - dwellStartRef.current) / DWELL_MS)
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
  }, [cursor.active, cursor.x, cursor.y])

  // Pinch / index-tap click edge from backend
  useEffect(() => {
    if (!cursor.clicking) return
    const px = Math.max(0, Math.min(window.innerWidth - 1, cursor.x * window.innerWidth))
    const py = Math.max(0, Math.min(window.innerHeight - 1, cursor.y * window.innerHeight))
    const target = (document.elementFromPoint(px, py) as HTMLElement | null)
    const el = target?.closest('[data-interactive="true"]') as HTMLElement | null
    fireClick(el)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cursor.clicking])

  useEffect(() => {
    const interactive = Boolean(cursor.active || mode === 'DOCK' || mode === 'SHUTTER')
    ;(window as any).electronAPI?.setIgnoreMouseEvents(!interactive, { forward: true })
  }, [cursor.active, mode])

  return (
    <ErrorBoundary>
      <div className="app-root">
        <VirtualCursor cursor={cursor} dwell={dwell} rippleKey={rippleKey} />
        <DynamicIsland state={state} connected={connected} />
        {mode === 'DOCK' && (
          <AppDock state={state} send={send} handHoverId={handHoverId} />
        )}
        {mode === 'SHUTTER' && (
          <ShutterStudio state={state} hands={hands} send={send} handHoverId={handHoverId} />
        )}
        {mode === 'SHUTDOWN_COUNTDOWN' && (
          <ShutdownModal state={state} send={send} handHoverId={handHoverId} />
        )}
      </div>
    </ErrorBoundary>
  )
}
