"""ADR-083: LAN mode, the operator's command on this PC.

    uv run python -m app.lan serve            # the gateway on the home network (http://<PC>:3180)
    uv run python -m app.lan pair             # a one-time pairing link + QR code, valid 10 minutes
    uv run python -m app.lan devices          # paired devices
    uv run python -m app.lan revoke <id>      # a device loses access at once
    uv run python -m app.lan remote           # ADR-117: the gateway for Tailscale Funnel (loopback)
    uv run python -m app.lan pair --remote    # a one-time https link to send, valid 72 hours

The web server must be running on loopback (`dev-up.ps1`); `dev-up.ps1 -Lan` starts the gateway and
prints a pairing QR code.
"""

from __future__ import annotations

import argparse
import io
import sys
import typing
from pathlib import Path

from app.lan.access import PAIR_PATH, DeviceStore, lan_address
from app.lan.remote import keep_awake, public_name
from app.settings import Settings, get_settings


def store_of(s: Settings) -> DeviceStore:
    return DeviceStore(Path(s.lan_devices_path), s.lan_pairing_minutes, s.lan_device_days)


def qr_text(text: str) -> str:
    """The QR code for a terminal, with half-block characters (two modules per line)."""
    import segno

    qr = segno.make(text, error="m")
    rows = [list(r) for r in qr.matrix_iter(scale=1, border=2)]
    if len(rows) % 2:
        rows.append([0] * len(rows[0]))
    blocks = {(1, 1): "█", (1, 0): "▀", (0, 1): "▄", (0, 0): " "}
    return "\n".join(
        "".join(blocks[(int(a), int(b))] for a, b in zip(top, bottom, strict=True))
        for top, bottom in zip(rows[0::2], rows[1::2], strict=True)
    )


def main(argv: list[str] | None = None, out: io.TextIOBase | None = None) -> int:
    if out is None and isinstance(sys.stdout, io.TextIOWrapper):
        # a Windows console piped in cp1252 cannot encode the QR's block characters (found live)
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    w = out or sys.stdout
    ap = argparse.ArgumentParser(prog="app.lan")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    pr = sub.add_parser("pair")
    pr.add_argument("--remote", action="store_true", help="link through the tunnel (ADR-117)")
    sub.add_parser("remote")
    sub.add_parser("devices")
    rv = sub.add_parser("revoke")
    rv.add_argument("device_id")
    a = ap.parse_args(argv)
    s = get_settings()
    store = store_of(s)
    ip = lan_address()

    if a.cmd == "pair" and a.remote:
        host = s.remote_host or public_name()
        if host is None:
            w.write("Tailscale no está conectado en este equipo (ADR-117: tailscale up).\n")
            return 1
        code, expires = store.new_code(s.remote_pairing_hours * 60)
        link = f"https://{host}{PAIR_PATH}?code={code}"
        w.write(f"Enlace de acceso para enviar (WhatsApp, correo):\n  {link}\n")
        w.write(f"Sirve una sola vez, hasta el {expires.astimezone():%d/%m %H:%M}. "
                "Después, la persona inicia sesión con su cuenta.\n")  # fmt: skip
        return 0
    if a.cmd == "remote":
        return _serve_remote(s, store, w)
    if a.cmd == "pair":
        if ip is None:
            w.write("No se encontró una dirección de red local en este equipo.\n")
            return 1
        code, expires = store.new_code()
        link = f"http://{ip}:{s.lan_port}{PAIR_PATH}?code={code}"
        w.write(f"{qr_text(link)}\n\nEscanee el código con el teléfono o abra:\n  {link}\n")
        w.write(f"Sirve una sola vez, hasta las {expires.astimezone():%H:%M}. "
                "Después, cada persona inicia sesión con su cuenta.\n")  # fmt: skip
        return 0
    if a.cmd == "devices":
        devs = store.devices()
        if not devs:
            w.write("No hay dispositivos emparejados.\n")
        for d in devs:
            w.write(f"{d.id}  {d.name:20} visto {d.last_seen}  vence {d.expires}\n")
        return 0
    if a.cmd == "revoke":
        ok = store.revoke(a.device_id)
        w.write("Dispositivo eliminado: ya no tiene acceso.\n" if ok else "No existe ese id.\n")
        return 0 if ok else 1

    import uvicorn

    from app.lan.gateway import build_app

    if ip is None:
        w.write("No se encontró una dirección de red local en este equipo.\n")
        return 1
    w.write(f"Modo red local: http://{ip}:{s.lan_port}  (empareje con: python -m app.lan pair)\n")
    # proxy_headers=False: the client address is the socket's; no header can say "I am this PC"
    uvicorn.run(build_app(s, store, ip), host="0.0.0.0", port=s.lan_port,
                proxy_headers=False, server_header=False, log_level="warning")  # fmt: skip
    return 0


def _serve_remote(s: Settings, store: DeviceStore, w: io.TextIOBase | typing.TextIO) -> int:
    """ADR-117: the gateway on LOOPBACK for Tailscale Funnel. Nothing on the home network can reach
    it; the tunnel brings the internet's requests, and each needs a paired device and an account."""
    import uvicorn

    from app.lan.gateway import build_app

    host = s.remote_host or public_name()
    if host is None:
        w.write("Tailscale no está conectado en este equipo (ADR-117: tailscale up).\n")
        return 1
    awake = keep_awake()
    w.write(f"Modo remoto: https://{host}  (pasarela en 127.0.0.1:{s.remote_port}; "
            f"equipo despierto: {'sí' if awake else 'no'})\n")  # fmt: skip
    uvicorn.run(build_app(s, store, None, public_host=host), host="127.0.0.1",
                port=s.remote_port, proxy_headers=False, server_header=False,
                log_level="warning")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
