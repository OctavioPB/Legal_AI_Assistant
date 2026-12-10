"""The LAN gateway (ADR-083): the only process that listens on the home network in LAN mode.

It decides from the SOCKET's address (uvicorn without proxy headers: no header can claim to be this
PC), answers only loopback and private addresses with an allowed Host, redeems pairing links, and
forwards every other request, streamed both ways (answers arrive as server-sent events, uploads are
bodies of up to 25 MB), to the web server on loopback. The web server, the API, Postgres, Redis and
the models never listen on the network. The device cookie is removed before forwarding; the client's
real address replaces any X-Forwarded-For it sent.

Remote mode (ADR-117, `public_host` given): the same app bound to loopback behind Tailscale Funnel.
The socket is the tunnel's, so access is decided by the public Host and the device cookie only
(`decide_remote`); the cookie is `Secure` (the tunnel serves HTTPS) and forwarded requests are
marked `remote`, so the web's PC-only pages (ADR-088) refuse them like a phone on the home network.
"""

from __future__ import annotations

import contextlib
import html
import ipaddress
import urllib.parse
from collections.abc import AsyncIterator
from typing import Any

import httpx
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response, StreamingResponse
from starlette.routing import Route

from app.lan.access import (
    COOKIE,
    PAIR_PATH,
    DeviceStore,
    cross_site,
    decide,
    decide_remote,
    device_name,
)
from app.settings import Settings

# Hop-by-hop headers (RFC 9110 7.6.1) and what the gateway owns: never forwarded either way.
_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer",
    "transfer-encoding", "upgrade", "host", "x-forwarded-for", "x-forwarded-host",
    "x-forwarded-proto", "x-forwarded-port", "x-real-ip", "forwarded", "x-legalai-gateway",
}  # fmt: skip

_PAGES = {
    "not_home_network": (
        "Solo se atiende a dispositivos de la red local de este equipo.",
        "Only devices on this computer's home network are served.",
    ),
    "forbidden_host": (
        "Dirección no reconocida. Abra la dirección que muestra el equipo.",
        "Unrecognised address. Open the address shown on the computer.",
    ),
    "not_paired_remote": (
        "Este dispositivo no está autorizado. Abra el enlace de acceso que le enviaron; si ya lo "
        "usó o venció, pida uno nuevo a quien le dio acceso.",
        "This device is not authorised. Open the access link you were sent; if it was already "
        "used or has expired, ask the person who gave you access for a new one.",
    ),
    "not_paired": (
        "Este dispositivo no está emparejado. En el equipo, ejecute «python -m app.lan pair» y "
        "escanee el código QR.",
        "This device is not paired. On the computer, run "
        "“python -m app.lan pair” and scan the QR code.",
    ),
    "bad_code": (
        "El enlace de emparejamiento no es válido, ya se usó o venció. Genere otro en el equipo.",
        "The pairing link is invalid, already used or expired. Create another on the computer.",
    ),
    "cross_site": (
        "Solicitud rechazada: no viene de esta aplicación.",
        "Request refused: it does not come from this app.",
    ),
    "upstream": (
        "La aplicación no responde en el equipo. ¿Está iniciada?",
        "The app is not answering on the computer. Is it running?",
    ),
}


def _page(key: str, status: int) -> HTMLResponse:
    es, en = _PAGES[key]
    body = (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Legal AI Assistant</title></head><body style="font-family:system-ui,sans-serif;'
        'max-width:32rem;margin:3rem auto;padding:0 1rem;line-height:1.5">'
        f"<h1>Legal AI Assistant</h1><p>{html.escape(es)}</p>"
        f'<p lang="en">{html.escape(en)}</p></body></html>'
    )
    return HTMLResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


def _assert_loopback(url: str) -> None:
    host = urllib.parse.urlsplit(url).hostname or ""
    try:
        ok = ipaddress.ip_address(host).is_loopback
    except ValueError:
        ok = host == "localhost"
    if not ok:
        raise SystemExit(f"lan_web_url must be a loopback address, got {url!r}")


def build_app(
    s: Settings,
    store: DeviceStore,
    local_ip: str | None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    public_host: str | None = None,
) -> Starlette:
    """`public_host` switches on remote mode (ADR-117): the tunnel's public name, e.g.
    `pc.tailnet.ts.net`. Without it the gateway is the home-network one of ADR-083."""
    _assert_loopback(s.lan_web_url)
    upstream = s.lan_web_url.rstrip("/")
    client = httpx.AsyncClient(
        transport=transport, timeout=httpx.Timeout(None, connect=10.0), follow_redirects=False
    )
    # httpx adds its own Accept-Encoding / Accept / User-Agent; forward only what the client sent
    # (found live: the web server gzipped responses for a client that had not asked for it)
    for default in ("accept-encoding", "accept", "user-agent"):
        del client.headers[default]
    max_age = s.lan_device_days * 86400
    remote = public_host is not None
    mark = "remote" if remote else "1"

    async def handle(request: Request) -> Response:
        client_ip = request.client.host if request.client else ""
        host = request.headers.get("host", "")
        token = request.cookies.get(COOKIE)
        path = request.url.path
        if remote:
            access = decide_remote(host, public_host or "", path, store.check(token))
            if access.reason == "not_paired":
                access = type(access)(False, "not_paired_remote")
        else:
            access = decide(client_ip, host, local_ip, s.lan_port, path, store.check(token))
        if not access.allowed:
            return _secure(_page(access.reason, 403))
        origin = request.headers.get("origin")
        if cross_site(request.method, origin, host, "https" if remote else "http"):
            return _secure(_page("cross_site", 403))
        if path == PAIR_PATH:
            code = request.query_params.get("code", "")
            name = device_name(request.headers.get("user-agent", ""))
            new = store.redeem(code, name, "remote" if remote else "lan")
            if new is None:
                return _secure(_page("bad_code", 403))
            out = RedirectResponse("/login", status_code=303)
            out.set_cookie(COOKIE, new, max_age=max_age, httponly=True, samesite="strict",
                           path="/", secure=remote)  # fmt: skip
            return _secure(out)
        return _secure(await _forward(request, client_ip))

    def _secure(response: Response) -> Response:
        if remote:  # the tunnel serves HTTPS only; browsers keep to it for this name
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    async def _forward(request: Request, client_ip: str) -> Response:
        headers = [
            (k, v) for k, v in request.headers.items() if k.lower() not in _HOP and k != "cookie"
        ]
        cookies = [
            f"{k}={v}" for k, v in request.cookies.items() if k != COOKIE
        ]  # the device token never reaches the web server or its logs
        if cookies:
            headers.append(("cookie", "; ".join(cookies)))
        headers += [("host", request.headers.get("host", "")), ("x-forwarded-for", client_ip)]
        # ADR-088: the web tells the API that this request came through the gateway (never a
        # client); ADR-117: "remote" when it came through the tunnel
        headers.append(("x-legalai-gateway", mark))
        url = upstream + request.url.path + (f"?{request.url.query}" if request.url.query else "")
        req = client.build_request(request.method, url, headers=headers, content=_body(request))
        try:
            resp = await client.send(req, stream=True)
        except httpx.HTTPError:
            return _page("upstream", 502)
        out_headers: list[tuple[str, str]] = [
            (k, v) for k, v in resp.headers.multi_items() if k.lower() not in _HOP
        ]
        response = StreamingResponse(
            resp.aiter_raw(), status_code=resp.status_code, background=BackgroundTask(resp.aclose)
        )
        response.raw_headers = [(k.encode("latin-1"), v.encode("latin-1")) for k, v in out_headers]
        return response

    @contextlib.asynccontextmanager
    async def lifespan(_: Starlette) -> AsyncIterator[None]:
        yield
        await client.aclose()

    methods = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    return Starlette(routes=[Route("/{path:path}", handle, methods=methods)], lifespan=lifespan)


async def _iter(request: Request) -> AsyncIterator[bytes]:
    async for chunk in request.stream():
        yield chunk


def _body(request: Request) -> Any:
    return None if request.method in ("GET", "HEAD") else _iter(request)
