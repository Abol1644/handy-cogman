"""Action & Plugin Engine (v2.0).

The engine replaces the fixed Shutter action list with a dynamic catalogue.
Every entry in the catalogue is an *action* that can be bound to a recorded
hand gesture through the Shutter Studio.

Supported action types
----------------------
``builtin``
    The legacy system actions (``toggle_app_menu``, ``toggle_control_mode``,
    ``system_shutdown``, ``system_lock``, ``toggle_mute``). They are routed
    back into the backend through the ``builtin_handler`` callback.
``hotkey``
    Sends a key chord (``"ctrl+shift+esc"``, ``"win+d"``, ``"alt+tab"``)
    through the Windows ``SendInput`` API.
``powershell``
    Runs a PowerShell command or ``.ps1`` script in a detached, non-blocking
    process.
``url``
    Opens an ``http(s)://`` link or a custom protocol URI (``spotify:``,
    ``tg://``).
``webhook``
    Fires an async HTTP ``GET``/``POST`` with custom headers and a JSON body.
``macro``
    An ordered sequence of steps with a configurable ``delay_ms`` between
    them (open a URL, wait, press a hotkey, set the volume, ...).
``python_plugin``
    Imports a ``.py`` file from ``plugins/`` and calls its ``run(context)``
    function.

Persistence & discovery
-----------------------
* User-created actions live in ``config/custom_actions.json``.
* Drop-in plugins are auto-discovered from ``plugins/*.json`` and
  ``plugins/*.py`` (see ``plugins/README.md``).
"""
from __future__ import annotations

import ctypes
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
from typing import Any, Callable, Dict, List, Optional, Sequence

ACTION_TYPES = (
    "builtin",
    "hotkey",
    "powershell",
    "url",
    "webhook",
    "macro",
    "python_plugin",
)

#: The legacy, always-available system actions.
BUILTIN_ACTIONS: Dict[str, Dict[str, str]] = {
    "toggle_app_menu": {"name": "Open / Close App Dock", "icon": "grid"},
    "toggle_control_mode": {"name": "Toggle Vol/Bright Control", "icon": "sliders"},
    "system_shutdown": {"name": "Safe Shutdown", "icon": "power"},
    "system_lock": {"name": "Lock Workstation", "icon": "lock"},
    "toggle_mute": {"name": "Toggle Mute", "icon": "volume"},
}

#: URL schemes the engine is allowed to open. Anything else is rejected so a
#: malicious plugin cannot launch ``file:`` or ``javascript:`` payloads.
ALLOWED_URL_SCHEMES = {
    "http", "https", "mailto", "tel", "spotify", "tg", "whatsapp", "steam",
    "discord", "slack", "vscode", "vscode-insiders", "notion", "obsidian",
    "zoomus", "msteams", "skype", "spotify", "snip", "search-ms",
}

#: Extra system targets that a macro step may drive.
SYSTEM_TARGETS = {
    "set_volume", "set_brightness", "set_mute", "toggle_mute",
    "toggle_control_mode", "toggle_app_menu", "system_lock",
}

#: Built-ins that must never be fired by a "test run" click - they would
#: really shut down / lock the workstation.
DANGEROUS_BUILTINS = {"system_shutdown", "system_lock"}

_WEBHOOK_TIMEOUT = 10.0


# ---------------------------------------------------------------------- #
# Windows keyboard input
# ---------------------------------------------------------------------- #
_ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_EXTENDEDKEY = 0x0001


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", _ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_ulong),
        ("wParamL", ctypes.c_ushort),
        ("wParamH", ctypes.c_ushort),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]


_VK_MAP: Dict[str, int] = {
    "ctrl": 0x11, "control": 0x11, "lctrl": 0x11, "leftctrl": 0x11,
    "rctrl": 0xA2, "rightctrl": 0xA2,
    "alt": 0x12, "lalt": 0xA4, "leftalt": 0xA4, "ralt": 0xA5, "rightalt": 0xA5,
    "altgr": 0xA5,
    "shift": 0x10, "lshift": 0xA0, "rshift": 0xA1,
    "win": 0x5B, "meta": 0x5B, "super": 0x5B, "lwin": 0x5B, "leftwin": 0x5B,
    "rwin": 0x5C, "rightwin": 0x5C,
    "esc": 0x1B, "escape": 0x1B,
    "enter": 0x0D, "return": 0x0D,
    "space": 0x20, "spacebar": 0x20,
    "tab": 0x09,
    "backspace": 0x08, "bksp": 0x08,
    "delete": 0x2E, "del": 0x2E,
    "insert": 0x2D, "ins": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21, "pgup": 0x21,
    "pagedown": 0x22, "pgdn": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "printscreen": 0x2C, "print": 0x2C,
    "capslock": 0x14, "numlock": 0x90, "scrolllock": 0x91,
    "comma": 0xBC, "period": 0xBE, "slash": 0xBF,
    "semicolon": 0xBA, "quote": 0xDE, "bracketleft": 0xDB,
    "bracketright": 0xDD, "backslash": 0xDC, "minus": 0xBD, "equal": 0xBB,
    "backtick": 0xC0, "grave": 0xC0,
    "playpause": 0xB3, "play_pause": 0xB3,
    "nexttrack": 0xB0, "next": 0xB0,
    "prevtrack": 0xB1, "prev": 0xB1,
    "mute": 0xAD, "volup": 0xAF, "volumeup": 0xAF,
    "voldown": 0xAE, "volumedown": 0xAE,
}

# Keys that must be flagged as "extended" for correct Windows behaviour.
_EXTENDED_VKS = {
    0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,
    0x2D, 0x2E, 0x2C, 0x5B, 0x5C, 0x90, 0xA2, 0xA5, 0x6F,
}


def _key_to_vk(name: str) -> Optional[int]:
    """Translate a key name (``"esc"``, ``"a"``, ``"5"``) to a virtual key."""
    if not name:
        return None
    key = str(name).strip().lower()
    if key in _VK_MAP:
        return _VK_MAP[key]
    if len(key) == 1:
        ch = key
        if "a" <= ch <= "z":
            return ord(ch.upper())
        if "0" <= ch <= "9":
            return ord(ch)
        specials = {
            ",": 0xBC, ".": 0xBE, "/": 0xBF, ";": 0xBA, "'": 0xDE,
            "[": 0xDB, "]": 0xDD, "\\": 0xDC, "-": 0xBD, "=": 0xBB,
            "`": 0xC0,
        }
        if ch in specials:
            return specials[ch]
    match = re.fullmatch(r"f(\d{1,2})", key)
    if match:
        n = int(match.group(1))
        if 1 <= n <= 24:
            return 0x6F + n
    return None


def parse_hotkey(chord: str) -> List[int]:
    """Parse ``"ctrl+shift+esc"`` into an ordered list of virtual keys."""
    parts = [p for p in str(chord or "").replace(" ", "").split("+") if p]
    vks: List[int] = []
    for part in parts:
        vk = _key_to_vk(part)
        if vk is None:
            raise ValueError(f"unknown key name: {part!r}")
        vks.append(vk)
    return vks


def send_hotkey(chord: str) -> bool:
    """Send a key chord to the foreground window. Never raises."""
    if sys.platform != "win32":
        return False
    try:
        vks = parse_hotkey(chord)
    except ValueError:
        return False
    if not vks:
        return False
    try:
        user32 = ctypes.windll.user32
        for vk in vks:
            _send_vk(user32, vk, up=False)
        for vk in reversed(vks):
            _send_vk(user32, vk, up=True)
        return True
    except Exception:  # noqa: BLE001 - never break the caller
        return False


def _send_vk(user32, vk: int, up: bool) -> None:
    """Send a single virtual key press/release via ``SendInput``."""
    flags = _KEYEVENTF_KEYUP if up else 0
    if vk in _EXTENDED_VKS:
        flags |= _KEYEVENTF_EXTENDEDKEY
    inp = _INPUT()
    inp.type = _INPUT_KEYBOARD
    inp.union.ki.wVk = vk
    inp.union.ki.wScan = 0
    inp.union.ki.dwFlags = flags
    inp.union.ki.time = 0
    inp.union.ki.dwExtraInfo = 0
    sent = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
    if not sent:
        # Fall back to the legacy API for unusual window states.
        user32.keybd_event(vk, 0, flags, 0)


# ---------------------------------------------------------------------- #
# Action Engine
# ---------------------------------------------------------------------- #
class ActionEngine:
    """Dynamic action catalogue + executor with plugin discovery."""

    def __init__(
        self,
        config_dir: Optional[str] = None,
        plugins_dir: Optional[str] = None,
        dry_run: bool = False,
        builtin_handler: Optional[Callable[[str], Any]] = None,
        system_handler: Optional[Callable[[str, Any], Any]] = None,
    ) -> None:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.config_dir = os.path.abspath(config_dir or os.path.join(root, "config"))
        self.plugins_dir = os.path.abspath(plugins_dir or os.path.join(root, "plugins"))
        self.custom_actions_path = os.path.join(self.config_dir, "custom_actions.json")
        self.dry_run = bool(dry_run)
        self.builtin_handler = builtin_handler
        self.system_handler = system_handler

        self.actions: Dict[str, Dict[str, Any]] = {}
        self.errors: List[str] = []
        # Bumped on every catalogue mutation so the backend can cache the
        # serialised action list instead of rebuilding it every frame.
        self.version = 0
        self.load()

    # ------------------------------------------------------------------ #
    # Catalogue management
    # ------------------------------------------------------------------ #
    def load(self) -> None:
        """(Re)build the catalogue from built-ins + user actions + plugins."""
        self.errors = []
        self.actions = {}
        self.version += 1

        for aid, meta in BUILTIN_ACTIONS.items():
            self.actions[aid] = {
                "id": aid,
                "name": meta.get("name", aid),
                "type": "builtin",
                "target": aid,
                "params": {},
                "steps": [],
                "source": "builtin",
                "enabled": True,
                "builtin": True,
            }

        self._load_user_actions()
        self._load_plugin_json()
        self._load_plugin_python()

    def _load_user_actions(self) -> None:
        path = self.custom_actions_path
        if not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:  # noqa: BLE001
            self.errors.append(f"custom_actions.json: {exc}")
            return
        items: List[Dict[str, Any]] = []
        if isinstance(data, list):
            items = [x for x in data if isinstance(x, dict)]
        elif isinstance(data, dict):
            raw = data.get("actions", data)
            if isinstance(raw, list):
                items = [x for x in raw if isinstance(x, dict)]
            elif isinstance(raw, dict):
                for key, val in raw.items():
                    if isinstance(val, dict):
                        merged = dict(val)
                        merged.setdefault("id", key)
                        items.append(merged)
        for spec in items:
            try:
                action = self._normalize(spec, source="user")
            except Exception as exc:  # noqa: BLE001
                self.errors.append(f"custom action: {exc}")
                continue
            if action:
                self.actions[action["id"]] = action

    def _load_plugin_json(self) -> None:
        if not os.path.isdir(self.plugins_dir):
            return
        for fname in sorted(os.listdir(self.plugins_dir)):
            if not fname.lower().endswith(".json"):
                continue
            path = os.path.join(self.plugins_dir, fname)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as exc:  # noqa: BLE001
                self.errors.append(f"plugin {fname}: {exc}")
                continue
            specs: List[Dict[str, Any]] = []
            if isinstance(data, list):
                specs = [x for x in data if isinstance(x, dict)]
            elif isinstance(data, dict):
                if isinstance(data.get("actions"), list):
                    specs = [x for x in data["actions"] if isinstance(x, dict)]
                else:
                    specs = [data]
            for spec in specs:
                try:
                    action = self._normalize(spec, source="plugin", plugin_file=fname)
                except Exception as exc:  # noqa: BLE001
                    self.errors.append(f"plugin {fname}: {exc}")
                    continue
                if action:
                    self.actions[action["id"]] = action

    def _load_plugin_python(self) -> None:
        if not os.path.isdir(self.plugins_dir):
            return
        for fname in sorted(os.listdir(self.plugins_dir)):
            if not fname.lower().endswith(".py"):
                continue
            if fname.startswith("_"):
                continue
            stem = os.path.splitext(fname)[0]
            action_id = f"plugin_{stem}"
            self.actions[action_id] = {
                "id": action_id,
                "name": stem.replace("_", " ").title(),
                "type": "python_plugin",
                "target": fname,
                "params": {},
                "steps": [],
                "source": "plugin",
                "enabled": True,
                "builtin": False,
            }

    def _normalize(self, spec: Dict[str, Any], source: str,
                   plugin_file: Optional[str] = None) -> Optional[Dict[str, Any]]:
        atype = str(spec.get("type") or "builtin").strip().lower()
        if atype not in ACTION_TYPES:
            raise ValueError(f"unknown action type: {atype}")
        aid = str(spec.get("id") or "").strip()
        if not aid:
            if source == "plugin" and plugin_file:
                # Documented convention: plugin_<file stem>.
                aid = f"plugin_{os.path.splitext(plugin_file)[0]}"
            else:
                aid = f"action_{uuid.uuid4().hex[:8]}"
        if source == "user" and not aid.startswith(("action_", "custom_")):
            aid = f"custom_{aid}"
        name = str(spec.get("name") or aid)
        action: Dict[str, Any] = {
            "id": aid,
            "name": name,
            "type": atype,
            "target": str(spec.get("target") or ""),
            "params": spec.get("params") if isinstance(spec.get("params"), dict) else {},
            "steps": spec.get("steps") if isinstance(spec.get("steps"), list) else [],
            "source": source,
            "enabled": bool(spec.get("enabled", True)),
            "builtin": False,
        }
        if plugin_file:
            action["plugin_file"] = plugin_file
        return action

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def list_actions(self, include_disabled: bool = False) -> List[Dict[str, Any]]:
        """Return the catalogue (built-ins first) for the UI.

        Disabled actions are hidden by default - a disabled action would
        otherwise show up in the Action Studio, could be bound to a gesture
        and then fail at execution time.
        """
        out: List[Dict[str, Any]] = []
        for action in self.actions.values():
            if not include_disabled and not action.get("enabled", True):
                continue
            out.append(dict(action))
        out.sort(key=lambda a: (0 if a.get("builtin") else 1, a.get("name", "").lower()))
        return out

    def get(self, action_id: str) -> Optional[Dict[str, Any]]:
        return self.actions.get(str(action_id))

    def has(self, action_id: str) -> bool:
        return str(action_id) in self.actions

    def create_action(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        """Create (and persist) a user action. Returns the stored action."""
        if not isinstance(spec, dict):
            raise ValueError("action spec must be an object")
        payload = dict(spec)
        payload.setdefault("id", f"custom_{uuid.uuid4().hex[:8]}")
        action = self._normalize(payload, source="user")
        if action is None:
            raise ValueError("invalid action")
        self.actions[action["id"]] = action
        self.version += 1
        self.save_user_actions()
        return action

    def update_action(self, action_id: str, spec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        current = self.actions.get(str(action_id))
        if current is None or current.get("builtin"):
            return None
        merged = dict(current)
        merged.update(spec or {})
        merged["id"] = str(action_id)
        action = self._normalize(merged, source="user")
        if action is None:
            return None
        self.actions[action["id"]] = action
        self.version += 1
        self.save_user_actions()
        return action

    def delete_action(self, action_id: str) -> bool:
        """Delete a user action. Built-ins and plugin actions are protected."""
        aid = str(action_id)
        action = self.actions.get(aid)
        if action is None or action.get("builtin") or action.get("source") == "plugin":
            return False
        del self.actions[aid]
        self.version += 1
        self.save_user_actions()
        return True

    def save_user_actions(self) -> None:
        """Persist the user-created actions to ``config/custom_actions.json``."""
        payload = {"actions": []}
        for action in self.actions.values():
            if action.get("source") != "user":
                continue
            payload["actions"].append({
                "id": action["id"],
                "name": action["name"],
                "type": action["type"],
                "target": action["target"],
                "params": action.get("params", {}),
                "steps": action.get("steps", []),
                "enabled": action.get("enabled", True),
            })
        try:
            os.makedirs(self.config_dir, exist_ok=True)
            with open(self.custom_actions_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
        except Exception as exc:  # noqa: BLE001
            self.errors.append(f"save custom_actions.json: {exc}")

    def reload_plugins(self) -> Dict[str, Any]:
        """Re-scan ``plugins/`` and ``config/custom_actions.json``."""
        before = set(self.actions.keys())
        self.load()
        after = set(self.actions.keys())
        return {
            "ok": True,
            "total": len(self.actions),
            "added": sorted(after - before),
            "removed": sorted(before - after),
            "errors": list(self.errors),
        }

    # ------------------------------------------------------------------ #
    # Execution
    # ------------------------------------------------------------------ #
    def execute(self, action_id: str, context: Optional[Dict[str, Any]] = None,
                dry_run: Optional[bool] = None, test_mode: bool = False) -> Dict[str, Any]:
        """Execute an action by id. Never raises - errors are returned.

        ``dry_run`` turns every execution into a no-op plan. It defaults to
        the engine-wide ``dry_run`` flag (used by ``--check``).
        ``test_mode`` executes the action for real but refuses to fire the
        dangerous built-ins (shutdown / lock).
        """
        if dry_run is None:
            dry_run = self.dry_run
        action = self.actions.get(str(action_id))
        if action is None:
            return {"ok": False, "action": str(action_id), "error": "unknown action"}
        if not action.get("enabled", True):
            return {"ok": False, "action": action["id"], "error": "action disabled"}
        try:
            return self._execute(action, context or {}, dry_run=dry_run,
                                 test_mode=test_mode)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "action": action["id"], "error": str(exc)}

    def _execute(self, action: Dict[str, Any], context: Dict[str, Any],
                 dry_run: bool = False, test_mode: bool = False) -> Dict[str, Any]:
        atype = action.get("type")
        target = action.get("target") or ""
        params = action.get("params") or {}

        if atype == "builtin":
            if dry_run:
                return {"ok": True, "action": action["id"], "type": atype,
                        "detail": f"dry-run builtin:{target}"}
            if test_mode and target in DANGEROUS_BUILTINS:
                return {"ok": True, "action": action["id"], "type": atype,
                        "skipped": True,
                        "detail": f"skipped for safety: builtin:{target}"}
            if self.builtin_handler is None:
                return {"ok": False, "action": action["id"], "error": "no builtin handler"}
            result = self.builtin_handler(target)
            return {"ok": True, "action": action["id"], "type": atype, "detail": result}

        if atype == "hotkey":
            if dry_run:
                return {"ok": True, "action": action["id"], "type": atype,
                        "detail": f"dry-run hotkey:{target}",
                        "keys": parse_hotkey(target) if target else []}
            ok = send_hotkey(target)
            return {"ok": ok, "action": action["id"], "type": atype,
                    "detail": f"hotkey:{target}" if ok else f"failed hotkey:{target}"}

        if atype == "powershell":
            if dry_run:
                return {"ok": True, "action": action["id"], "type": atype,
                        "detail": f"dry-run powershell:{target}"}
            ok = run_powershell(target)
            return {"ok": ok, "action": action["id"], "type": atype,
                    "detail": f"powershell:{target}" if ok else f"failed powershell:{target}"}

        if atype == "url":
            if dry_run:
                return {"ok": True, "action": action["id"], "type": atype,
                        "detail": f"dry-run url:{target}"}
            ok = open_url(target)
            return {"ok": ok, "action": action["id"], "type": atype,
                    "detail": f"url:{target}" if ok else f"blocked url:{target}"}

        if atype == "webhook":
            url = str(params.get("url") or target)
            if dry_run:
                return {"ok": True, "action": action["id"], "type": atype,
                        "detail": f"dry-run webhook:{url}",
                        "method": str(params.get("method", "POST")).upper()}
            return self._run_webhook(action, url, params)

        if atype == "macro":
            steps = action.get("steps") or []
            if dry_run:
                return {"ok": True, "action": action["id"], "type": atype,
                        "detail": f"dry-run macro:{len(steps)} step(s)",
                        "steps": [s.get("type") for s in steps if isinstance(s, dict)]}
            return self._run_macro(action, steps, context, test_mode=test_mode)

        if atype == "python_plugin":
            if dry_run:
                return {"ok": True, "action": action["id"], "type": atype,
                        "detail": f"dry-run python_plugin:{target}"}
            return self._run_python_plugin(action, target, context)

        return {"ok": False, "action": action["id"], "error": f"unsupported type {atype}"}

    # -- webhook ------------------------------------------------------- #
    def _run_webhook(self, action: Dict[str, Any], url: str,
                     params: Dict[str, Any]) -> Dict[str, Any]:
        method = str(params.get("method") or "POST").upper()
        if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            method = "POST"
        headers = params.get("headers") if isinstance(params.get("headers"), dict) else {}
        payload = params.get("payload")
        body: Optional[bytes] = None
        if payload is not None and method not in ("GET",):
            try:
                body = json.dumps(payload).encode("utf-8")
            except Exception:
                body = None
        request_headers = {"User-Agent": "HandyCogman/2.0"}
        for key, val in headers.items():
            request_headers[str(key)] = str(val)
        if body is not None:
            request_headers.setdefault("Content-Type", "application/json")

        result: Dict[str, Any] = {"ok": False, "action": action["id"], "type": "webhook",
                                   "method": method, "url": url}
        lock = threading.Lock()
        done = threading.Event()

        def _worker() -> None:
            try:
                req = urllib.request.Request(url, data=body, method=method,
                                             headers=request_headers)
                with urllib.request.urlopen(req, timeout=_WEBHOOK_TIMEOUT) as resp:
                    with lock:
                        result["status"] = int(resp.status)
                        result["ok"] = 200 <= int(resp.status) < 400
            except urllib.error.HTTPError as exc:
                with lock:
                    result["status"] = int(exc.code)
                    result["ok"] = False
                    result["error"] = f"HTTP {exc.code}"
            except Exception as exc:  # noqa: BLE001
                with lock:
                    result["ok"] = False
                    result["error"] = str(exc)
            finally:
                done.set()

        thread = threading.Thread(target=_worker, daemon=True, name="WebhookWorker")
        thread.start()
        done.wait(timeout=_WEBHOOK_TIMEOUT + 2.0)
        with lock:
            snapshot = dict(result)
        if not snapshot.get("ok") and not snapshot.get("error"):
            snapshot["error"] = "timeout"
        return snapshot

    # -- macro --------------------------------------------------------- #
    def _run_macro(self, action: Dict[str, Any], steps: Sequence[Any],
                   context: Dict[str, Any], test_mode: bool = False) -> Dict[str, Any]:
        performed: List[str] = []
        failed = 0
        for raw in steps:
            if not isinstance(raw, dict):
                continue
            delay_ms = int(raw.get("delay_ms") or 0)
            if delay_ms > 0:
                time.sleep(min(delay_ms, 10000) / 1000.0)
            stype = str(raw.get("type") or "builtin").lower()
            starget = str(raw.get("target") or "")
            sparams = raw.get("params") if isinstance(raw.get("params"), dict) else {}
            step = {"id": f"{action['id']}_step", "name": stype, "type": stype,
                    "target": starget, "params": sparams}
            if stype == "system":
                if starget not in SYSTEM_TARGETS:
                    failed += 1
                    performed.append(f"system:{starget} (unknown target)")
                    continue
                if test_mode and starget in DANGEROUS_BUILTINS:
                    performed.append(f"system:{starget} (skipped for safety)")
                    continue
                if self.system_handler is not None:
                    self.system_handler(starget, sparams)
                performed.append(f"system:{starget}")
                continue
            res = self._execute(step, context, test_mode=test_mode)
            if res.get("ok"):
                performed.append(f"{stype}:{starget}")
            else:
                failed += 1
                performed.append(f"{stype}:{starget} (failed)")
        return {"ok": failed == 0, "action": action["id"], "type": "macro",
                "steps": performed, "failed": failed}

    # -- python plugin -------------------------------------------------- #
    def _run_python_plugin(self, action: Dict[str, Any], target: str,
                           context: Dict[str, Any]) -> Dict[str, Any]:
        fname = os.path.basename(str(target or ""))
        path = os.path.join(self.plugins_dir, fname)
        if not fname.endswith(".py") or not os.path.exists(path):
            return {"ok": False, "action": action["id"], "error": f"plugin not found: {fname}"}
        module_name = "ga_plugin_%s_%s" % (
            os.path.splitext(fname)[0], hashlib.md5(path.encode("utf-8")).hexdigest()[:8])
        try:
            spec = importlib.util.spec_from_file_location(module_name, path)
            if spec is None or spec.loader is None:
                return {"ok": False, "action": action["id"], "error": "plugin import failed"}
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "action": action["id"], "error": f"plugin error: {exc}"}
        runner = getattr(module, "run", None)
        if not callable(runner):
            return {"ok": False, "action": action["id"], "error": "plugin has no run(context)"}
        # The plugin always receives the action params as `payload`.
        plugin_context = dict(context or {})
        plugin_context.setdefault("action_id", action["id"])
        plugin_context.setdefault("payload", action.get("params") or {})
        try:
            output = runner(plugin_context)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "action": action["id"], "error": f"plugin raised: {exc}"}
        return {"ok": True, "action": action["id"], "type": "python_plugin",
                "detail": f"plugin:{fname}", "output": _safe_repr(output)}


def _safe_repr(value: Any) -> str:
    try:
        text = repr(value)
    except Exception:
        text = "<unprintable>"
    return text[:400]


# ---------------------------------------------------------------------- #
# Standalone helpers (also used by the --check self-tests)
# ---------------------------------------------------------------------- #
def open_url(url: str) -> bool:
    """Open a URL / custom protocol URI. Returns False for blocked schemes."""
    text = str(url or "").strip()
    if not text:
        return False
    scheme = text.split(":", 1)[0].lower() if ":" in text else ""
    if scheme not in ALLOWED_URL_SCHEMES:
        return False
    try:
        if sys.platform == "win32":
            os.startfile(text)  # noqa: S606 - scheme allow-listed above
        else:
            webbrowser.open(text)
        return True
    except Exception:  # noqa: BLE001
        return False


def run_powershell(command: str) -> bool:
    """Run a PowerShell command / script detached and non-blocking."""
    text = str(command or "").strip()
    if not text:
        return False
    try:
        if text.lower().endswith(".ps1"):
            path = text if os.path.isabs(text) else os.path.join(os.getcwd(), text)
            args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path]
        else:
            args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", text]
        flags = 0
        if sys.platform == "win32":
            flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(  # noqa: S603
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=flags,
            close_fds=True,
        )
        return True
    except Exception:  # noqa: BLE001
        return False


__all__ = [
    "ActionEngine",
    "ACTION_TYPES",
    "BUILTIN_ACTIONS",
    "ALLOWED_URL_SCHEMES",
    "parse_hotkey",
    "send_hotkey",
    "open_url",
    "run_powershell",
]
