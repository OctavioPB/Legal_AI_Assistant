"""LAN devices from the web (ADR-088): the firm administrator, sitting at THIS PC, lists the devices
paired with LAN mode (ADR-083), creates a pairing QR and removes a device.

Who is "at this PC": the web server listens on loopback only, and the LAN gateway marks every
request it forwards (`x-legalai-gateway`, set by the gateway, never by a client). The web's API
route turns that into `x-legalai-origin: pc | lan` on its own request to the API, which listens on
loopback too, so no device on the network can set it. A request from a phone is refused with
`lan_pc_only`, as Library-RAG serves pairing to loopback clients only. The device store is the same
file the gateway and `python -m app.lan` use (SHA-256 digests only).
"""

from __future__ import annotations

import io
import socket
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status
from pydantic import BaseModel

from app.api.auth import Principal
from app.api.deps import CodedError, StateDep, require_admin
from app.lan.access import PAIR_PATH, DeviceStore, lan_address
from app.settings import Settings

router = APIRouter(prefix="/lan")
AdminDep = Annotated[Principal, Depends(require_admin)]


def at_this_pc(x_legalai_origin: Annotated[str | None, Header()] = None) -> None:
    if x_legalai_origin != "pc":
        raise CodedError(status.HTTP_403_FORBIDDEN, "lan_pc_only")


PcDep = Depends(at_this_pc)


class Device(BaseModel):
    id: str
    name: str
    created: datetime
    last_seen: datetime
    expires: datetime


class LanState(BaseModel):
    enabled: bool  # the gateway is listening right now
    url: str | None  # http://<this PC on the home network>:<port>
    devices: list[Device]


class Pairing(BaseModel):
    link: str
    expires: datetime
    qr_svg: str  # a standalone SVG document; the page shows it as an image


def _store(s: Settings) -> DeviceStore:
    from pathlib import Path

    return DeviceStore(Path(s.lan_devices_path), s.lan_pairing_minutes, s.lan_device_days)


def _listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


@router.get("/devices", response_model=LanState, dependencies=[PcDep])
def devices(p: AdminDep, st: StateDep) -> LanState:
    ip = lan_address()
    return LanState(
        enabled=_listening(st.settings.lan_port),
        url=f"http://{ip}:{st.settings.lan_port}" if ip else None,
        devices=[
            Device(
                id=d.id,
                name=d.name,
                created=datetime.fromisoformat(d.created),
                last_seen=datetime.fromisoformat(d.last_seen),
                expires=datetime.fromisoformat(d.expires),
            )
            for d in _store(st.settings).devices()
        ],
    )


@router.post("/pair", response_model=Pairing, dependencies=[PcDep])
def pair(p: AdminDep, st: StateDep) -> Pairing:
    ip = lan_address()
    if ip is None:
        raise CodedError(status.HTTP_409_CONFLICT, "lan_no_address")
    if not _listening(st.settings.lan_port):
        raise CodedError(status.HTTP_409_CONFLICT, "lan_off")
    import segno

    code, expires = _store(st.settings).new_code()
    link = f"http://{ip}:{st.settings.lan_port}{PAIR_PATH}?code={code}"
    out = io.BytesIO()
    segno.make(link, error="m").save(out, kind="svg", scale=6, border=2, dark="#111111",
                                      light="#ffffff", xmldecl=False)  # fmt: skip
    return Pairing(link=link, expires=expires, qr_svg=out.getvalue().decode("utf-8"))


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[PcDep])  # fmt: skip
def revoke(device_id: str, p: AdminDep, st: StateDep) -> Response:
    if not _store(st.settings).revoke(device_id):
        raise CodedError(status.HTTP_404_NOT_FOUND, "lan_device_not_found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
