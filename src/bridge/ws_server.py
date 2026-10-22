"""Async WebSocket bridge between Python vision/backend and Electron UI."""
from __future__ import annotations

import asyncio
import json
import threading
from typing import Any, Callable, Dict, List, Optional, Set

import websockets


class BridgeServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.host = host
        self.port = port
        self.state: Dict[str, Any] = {}
        self.clients: Set[Any] = set()
        self.command_handler: Optional[Callable[[Dict[str, Any]], None]] = None
        self._commands: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._server = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="BridgeServer")
        self._thread.start()

    def _run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._shutdown_event = None

        async def runner():
            self._shutdown_event = asyncio.Event()
            async with websockets.serve(self._handler, self.host, self.port) as server:
                self._server = server
                await self._shutdown_event.wait()

        try:
            self._loop.run_until_complete(runner())
        except OSError as exc:
            print(f"[bridge] Could not bind ws://{self.host}:{self.port} ({exc}). "
                  f"Another instance may be running.")
        finally:
            try:
                if self._server is not None:
                    self._server.close()
            except Exception:
                pass
            try:
                self._loop.close()
            except Exception:
                pass
            self._loop = None

    async def _handler(self, websocket) -> None:
        self.clients.add(websocket)
        try:
            if self.state:
                try:
                    await websocket.send(json.dumps(self.state))
                except Exception:
                    pass
            async for raw in websocket:
                # Every message is handled in isolation: a single malformed or
                # failing command must NEVER tear down the listener loop.
                try:
                    cmd = json.loads(raw)
                    if not isinstance(cmd, dict):
                        continue
                    with self._lock:
                        self._commands.append(cmd)
                    if self.command_handler is not None:
                        try:
                            self.command_handler(cmd)
                        except Exception:
                            pass
                except Exception:
                    continue
        except Exception:
            pass
        finally:
            self.clients.discard(websocket)

    def update_state(self, state: Dict[str, Any]) -> None:
        self.state = state
        if self._loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._broadcast(state), self._loop)
        except RuntimeError:
            pass

    async def _broadcast(self, state: Dict[str, Any]) -> None:
        payload = json.dumps(state)
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    @property
    def has_clients(self) -> bool:
        return bool(self.clients)

    def drain_commands(self) -> List[Dict[str, Any]]:
        with self._lock:
            cmds = list(self._commands)
            self._commands.clear()
        return cmds

    def stop(self) -> None:
        self._stop_event.set()
        if self._loop is not None and getattr(self, "_shutdown_event", None) is not None:
            try:
                self._loop.call_soon_threadsafe(self._shutdown_event.set)
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
