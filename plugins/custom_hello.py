"""Example Python plugin for Handy Cogman.

Drop a file like this one into ``plugins/`` and it is auto-discovered by the
Action Engine, listed in the Action Studio, and can be bound to any hand
gesture through the 3-second Shutter countdown.

The engine looks for a module-level ``run(context)`` function. ``context`` is
a plain dict and may contain:

``action_id``
    The id of the action that triggered the plugin.
``source``
    Where the action came from (``"gesture"``, ``"test"``, ...).
``payload``
    Optional user-supplied parameters.

The return value is ignored by the engine, but it is logged, so returning a
short human readable string is a good idea.
"""

from __future__ import annotations

import datetime
import os


def run(context: dict) -> str:
    """Called by the Action Engine when the bound gesture is recognised."""
    action_id = context.get("action_id", "unknown")
    payload = context.get("payload") or {}
    stamp = datetime.datetime.now().strftime("%H:%M:%S")

    message = f"[hello-plugin] {stamp} action={action_id} payload={payload}"
    print(message)

    # A plugin may do anything it wants. This example just drops a marker
    # file in the temp directory so the --check self-test can verify it ran.
    try:
        import tempfile
        marker = os.path.join(tempfile.gettempdir(), "handy_cogman_hello_plugin.txt")
        with open(marker, "w", encoding="utf-8") as handle:
            handle.write(message)
    except Exception:  # noqa: BLE001 - a plugin must never break the engine
        pass

    return message
