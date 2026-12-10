"""Remote mode (ADR-117): helpers that talk to the LOCAL Tailscale daemon and to Windows.

`public_name` asks the local `tailscale` command for this machine's tunnel name (no request leaves
the machine for it); `keep_awake` stops Windows from sleeping while the remote gateway runs,
because a lawyer elsewhere cannot wake it. Both fail soft: no Tailscale means no name, which the
caller says.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

_WINDOWS_CLI = Path(r"C:\Program Files\Tailscale\tailscale.exe")


def tailscale_cli() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    return str(_WINDOWS_CLI) if _WINDOWS_CLI.exists() else None


def name_from_status(status: dict[str, object]) -> str | None:
    """This machine's public name from `tailscale status --json` ("pc.tailnet.ts.net.")."""
    me = status.get("Self")
    if not isinstance(me, dict):
        return None
    name = me.get("DNSName")
    if not isinstance(name, str) or not name.strip("."):
        return None
    return name.rstrip(".").lower()


def public_name() -> str | None:
    cli = tailscale_cli()
    if cli is None:
        return None
    try:
        out = subprocess.run(
            [cli, "status", "--json"], capture_output=True, timeout=10, check=True
        ).stdout
        return name_from_status(json.loads(out))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def keep_awake() -> bool:
    """Windows: keep the system awake while this process runs (released when it exits)."""
    if sys.platform != "win32":
        return False
    import ctypes

    es_continuous, es_system_required = 0x80000000, 0x00000001
    # getattr: `windll` exists only on Windows, and CI type-checks on Linux
    kernel32 = getattr(ctypes, "windll").kernel32  # noqa: B009
    return bool(kernel32.SetThreadExecutionState(es_continuous | es_system_required))
