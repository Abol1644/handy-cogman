# Handy Cogman Plugins

Welcome to the plugin drop-in folder. **Everything in here is auto-discovered
at runtime** - there is no registry to edit, no manifest to sign, and no
restart of the Action Engine required (you can also hit **Reload Plugins** in
the Action Studio, or send `{"action": "reload_plugins"}` over the WebSocket).

```
plugins/
  README.md              <- you are here
  example_webhook.json   <- JSON plugin (webhook action)
  media_zen_macro.json   <- JSON plugin (multi-step macro)
  custom_hello.py        <- Python plugin (run(context) function)
```

---

## 1. JSON plugins

A JSON plugin describes **one** action. The file may also contain a JSON
array of actions, or an object with an `"actions"` array.

```json
{
  "id": "plugin_example_webhook",
  "name": "Example Webhook",
  "type": "webhook",
  "target": "https://example.com/hooks/handy-cogman",
  "params": {
    "method": "POST",
    "headers": { "Content-Type": "application/json" },
    "payload": { "source": "handy-cogman" }
  },
  "enabled": true
}
```

### Fields

| Field | Required | Description |
|-------|----------|-------------|
| `id` | no | Stable identifier. Auto-generated when omitted (`plugin_<file stem>`). |
| `name` | no | Human readable label shown in the Action Studio. |
| `type` | **yes** | One of `builtin`, `hotkey`, `powershell`, `url`, `webhook`, `macro`, `python_plugin`. |
| `target` | depends | The main argument of the action (see below). |
| `params` | no | Extra configuration (mainly for `webhook`). |
| `steps` | for `macro` | Ordered list of steps (see below). |
| `enabled` | no | `false` hides the action without deleting it. |

### Action types

| Type | `target` | Notes |
|------|----------|-------|
| `hotkey` | `"ctrl+shift+esc"` | Chords of `ctrl`, `alt`, `shift`, `win` + a key. Sent via the Windows `SendInput` API. |
| `powershell` | `"Get-Date"` or `"C:\\tools\\thing.ps1"` | Runs detached with `-NoProfile -ExecutionPolicy Bypass`. |
| `url` | `"https://..."` / `"spotify:"` | Only allow-listed schemes are opened (`http`, `https`, `spotify`, `tg`, `vscode`, ...). |
| `webhook` | fallback URL | Use `params.url`, `params.method`, `params.headers`, `params.payload`. Fired on a worker thread. |
| `macro` | - | Uses `steps`. |
| `python_plugin` | `"my_plugin.py"` | A file in this folder. |
| `builtin` | a builtin name | `toggle_app_menu`, `toggle_control_mode`, `system_shutdown`, `system_lock`, `toggle_mute`. |

### Macro steps

Each step is an object with `type`, `target`, optional `params` and an
optional `delay_ms` that is waited **before** the step runs.

```json
{
  "id": "plugin_media_zen",
  "name": "Media Zen",
  "type": "macro",
  "steps": [
    { "type": "hotkey",  "target": "ctrl+alt+m", "delay_ms": 0   },
    { "type": "hotkey",  "target": "play_pause",  "delay_ms": 350 },
    { "type": "system",  "target": "toggle_mute", "delay_ms": 250 }
  ]
}
```

`system` steps accept `set_volume`, `set_brightness`, `set_mute`,
`toggle_mute`, `toggle_control_mode`, `toggle_app_menu` and `system_lock`.

---

## 2. Python plugins

A Python plugin is any `.py` file in this folder that exposes a
module-level `run(context)` function.

```python
def run(context: dict) -> str:
    print("hello from", context.get("action_id"))
    return "ok"
```

`context` contains:

| Key | Description |
|-----|-------------|
| `action_id` | Id of the action that fired. |
| `source` | `"gesture"` when bound to a hand gesture, `"test"` when test-run from the UI. |
| `payload` | The `params` object of the action. |

The plugin runs in the backend process. **Keep it short** - it runs on the
same machine as the gesture loop, so a blocking call will stutter the
overlay. Use a background thread for anything slow.

Files starting with an underscore (`_helper.py`) are ignored by the
auto-discovery.

---

## 3. Binding a plugin to a gesture

1. Open the **Action Studio** (press `s` in the overlay, or `Alt+S` globally).
2. Click **"+ New Custom Action"** or pick the plugin from the list.
3. Press **Bind gesture** - hold your pose for 3 seconds.
4. Perform the gesture anywhere in the app.

---

## 4. Contributing

Drop your file in this folder and open a pull request. Please:

* Keep the JSON schema exactly as documented above.
* Do not hardcode secrets - read them from `config/settings.json` or an
  environment variable.
* Keep `.py` plugins side-effect free until they are actually triggered.

Happy hacking!
