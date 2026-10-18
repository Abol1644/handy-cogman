import React, { useEffect, useState } from 'react'
import DynamicIsland from './components/DynamicIsland'
import AppDock from './components/AppDock'
import VirtualCursor from './components/VirtualCursor'
import ShutterStudio from './components/ShutterStudio'
import ShutdownModal from './components/ShutdownModal'

const WS_URL = 'ws://127.0.0.1:8765'

export default function App() {
  const [state, setState] = useState<any>(null)
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    let ws: WebSocket | null = null
    let reconnectTimer: any
    const connect = () => {
      ws = new WebSocket(WS_URL)
      ;(window as any).__ws = ws
      ws.onopen = () => setConnected(true)
      ws.onclose = () => { setConnected(false); reconnectTimer = setTimeout(connect, 1000) }
      ws.onmessage = (ev: MessageEvent) => {
        try { setState(JSON.parse(ev.data)) } catch {}
      }
    }
    connect()
    return () => { if (ws) ws.close(); clearTimeout(reconnectTimer) }
  }, [])

  const send = (cmd: any) => {
    const s = (window as any).__ws as WebSocket | null
    if (s && s.readyState === WebSocket.OPEN) s.send(JSON.stringify(cmd))
  }

  const mode = state?.mode || 'STANDBY'
  const cursor = state?.cursor || { active: false, x: 0.5, y: 0.5, clicking: false, hovered_slot: null }
  const hands = state?.hands || []

  useEffect(() => {
    const interactive = Boolean(cursor.active || mode === 'DOCK' || mode === 'SHUTTER')
    ;(window as any).electronAPI?.setIgnoreMouseEvents(!interactive, { forward: true })
  }, [cursor.active, mode])

  return (
    <div className="w-screen h-screen bg-transparent">
      <VirtualCursor cursor={cursor} />
      <DynamicIsland state={state} connected={connected} />
      {mode === 'DOCK' && <AppDock state={state} send={send} />}
      {mode === 'SHUTTER' && <ShutterStudio state={state} hands={hands} send={send} />}
      {mode === 'SHUTDOWN_COUNTDOWN' && <ShutdownModal state={state} send={send} />}
    </div>
  )
}
