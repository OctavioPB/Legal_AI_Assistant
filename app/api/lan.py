"""LAN devices from the web (ADR-088): the firm administrator, sitting at THIS PC, lists the devices
paired with LAN mode (ADR-083), creates a pairing QR and removes a device.

Who is "at this PC": the web server listens on loopback only, and the LAN gateway marks every
request it forwards (`x-legalai-gateway`, set by the gateway, never by a client). The web's API
route turns that into `x-legalai-origin: pc | lan` on its own request to the API, which listens on
loopback too, so no device on the network can set it. A request from a phone is refused with
`lan_pc_only`, as Library-RAG serves pairing to loopback clients only. The device store is the same
file the gateway and `python -m app.lan` use (SHA-256 digests only).

ADR-117: the same page creates links for the remote gateway (Tailscale Funnel): an https link valid
for `remote_pairing_hours`, to send to a lawyer elsewhere. The origin of those requests is
`remote`, so the page itself is still served only at this PC.
"""

from __future__ import annotations

import io
import socket
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Response, status
from pydantic import BaseModel

from app.api.auth import Principal
from app.api.deps import CodedError, StateDep, require_admin
from app.lan.access import PAIR_PATH, DeviceStore, lan_address
from app.lan.remote import public_name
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
    via: Literal["lan", "remote"] = "lan"


class LanState(BaseModel):
    enabled: bool  # the gateway is listening right now
    url: str | None  # http://<this PC on the home network>:<port>
    remote_enabled: bool = False  # ADR-117: the remote gateway is listening
    remote_url: str | None = None  # https://<this PC's tunnel name>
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
    remote_on = _listening(st.settings.remote_port)
    host = (st.settings.remote_host or public_name()) if remote_on else None
    return LanState(
        enabled=_listening(st.settings.lan_port),
        url=f"http://{ip}:{st.settings.lan_port}" if ip else None,
        remote_enabled=remote_on and host is not None,
        remote_url=f"https://{host}" if host else None,
        devices=[
            Device(
                id=d.id,
                name=d.name,
                created=datetime.fromisoformat(d.created),
                last_seen=datetime.fromisoformat(d.last_seen),
                expires=datetime.fromisoformat(d.expires),
                via="remote" if d.via == "remote" else "lan",
            )
            for d in _store(st.settings).devices()
        ],
    )


@router.post("/pair", response_model=Pairing, dependencies=[PcDep])
def pair(
    p: AdminDep, st: StateDep, via: Annotated[Literal["lan", "remote"], Query()] = "lan"
) -> Pairing:
    if via == "remote":
        host = st.settings.remote_host or public_name()
        if host is None or not _listening(st.settings.remote_port):
            raise CodedError(status.HTTP_409_CONFLICT, "remote_off")
        code, expires = _store(st.settings).new_code(st.settings.remote_pairing_hours * 60)
        link = f"https://{host}{PAIR_PATH}?code={code}"
    else:
        ip = lan_address()
        if ip is None:
            raise CodedError(status.HTTP_409_CONFLICT, "lan_no_address")
        if not _listening(st.settings.lan_port):
            raise CodedError(status.HTTP_409_CONFLICT, "lan_off")
        code, expires = _store(st.settings).new_code()
        link = f"http://{ip}:{st.settings.lan_port}{PAIR_PATH}?code={code}"
    import segno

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
