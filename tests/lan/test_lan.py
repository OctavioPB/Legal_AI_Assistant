"""ADR-083: LAN mode, ported from Library-RAG's ADR-035. The rules are pure; the gateway is tested with
a chosen client address and an echoing web server (no socket is opened)."""

from __future__ import annotations

import io
import json
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient

from app.lan import __main__ as cli
from app.lan.access import (
    COOKIE,
    DeviceStore,
    cross_site,
    decide,
    device_name,
    is_home_network,
)
from app.lan.gateway import build_app
from app.settings import Settings

LOCAL = "192.168.1.10"  # this PC on the home network
PHONE = "192.168.1.23"
PORT = 3180


# ── the rules ──────────────────────────────────────────────────────────────────────────────────
def test_only_loopback_and_private_networks_are_home() -> None:
    for ip in ("127.0.0.1", "::1", "192.168.1.23", "10.0.0.5", "172.16.3.4", "fd00::1", "fe80::1%3",
               "::ffff:192.168.1.23"):  # fmt: skip
        assert is_home_network(ip), ip
    for ip in ("8.8.8.8", "2001:4860::8888", "0.0.0.0", "224.0.0.1", "not-an-ip", ""):
        assert not is_home_network(ip), ip


def test_who_gets_through() -> None:
    host = f"{LOCAL}:{PORT}"
    assert decide("8.8.8.8", host, LOCAL, PORT, "/", True).reason == "not_home_network"
    assert decide(PHONE, "evil.example:3180", LOCAL, PORT, "/", True).reason == "forbidden_host"
    assert decide(PHONE, host, LOCAL, PORT, "/", False).reason == "not_paired"
    assert decide(PHONE, host, LOCAL, PORT, "/pair?code=x", False).allowed  # checks its own code
    assert decide(PHONE, host, LOCAL, PORT, "/conversar", True).allowed
    assert decide("127.0.0.1", f"127.0.0.1:{PORT}", LOCAL, PORT, "/", False).allowed
    assert not decide("127.0.0.1", "127.0.0.1:9999", LOCAL, PORT, "/", False).allowed


def test_a_state_change_from_another_site_is_cross_site() -> None:
    host = f"{LOCAL}:{PORT}"
    assert cross_site("POST", "http://evil.example", host)
    assert not cross_site("POST", f"http://{host}", host)
    assert not cross_site("POST", None, host)  # no Origin: not a browser's cross-site form
    assert not cross_site("GET", "http://evil.example", host)


def test_a_device_gets_a_readable_name() -> None:
    assert device_name("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)") == "iPhone"
    assert device_name("Mozilla/5.0 (Linux; Android 15; Pixel 9) Mobile") == "Android (teléfono)"
    assert device_name("") == "Dispositivo"


# ── the store ──────────────────────────────────────────────────────────────────────────────────
def test_a_code_works_once_and_only_digests_are_written(tmp_path: Path) -> None:
    store = DeviceStore(tmp_path / "devices.json", pairing_minutes=10, device_days=30)
    code, _ = store.new_code()
    token = store.redeem(code, "iPhone")
    assert token and store.check(token)
    assert store.redeem(code, "iPhone") is None, "spent"
    raw = (tmp_path / "devices.json").read_text(encoding="utf-8")
    assert code not in raw and token not in raw and "token_sha256" in raw
    other = DeviceStore(
        tmp_path / "devices.json", 10, 30
    )  # another process (the operator's command)
    assert other.check(token) and [d.name for d in other.devices()] == ["iPhone"]
    assert other.revoke(other.devices()[0].id) and not store.check(token), "revoked at once"


def test_codes_and_devices_expire(tmp_path: Path) -> None:
    expired = DeviceStore(tmp_path / "a.json", pairing_minutes=0, device_days=30)
    code, _ = expired.new_code()
    assert expired.redeem(code, "x") is None
    short = DeviceStore(tmp_path / "b.json", pairing_minutes=10, device_days=0)
    code, _ = short.new_code()
    token = short.redeem(code, "x")
    assert token and not short.check(token)
    assert not short.check(None) and not short.check("guess")


# ── the gateway ────────────────────────────────────────────────────────────────────────────────
async def _echo(request: httpx.Request) -> httpx.Response:
    body = (await request.aread()).decode("utf-8")
    echoed = json.dumps({
        "path": request.url.path, "query": request.url.query.decode(), "method": request.method,
        "host": request.headers.get("host"), "xff": request.headers.get("x-forwarded-for"),
        "cookie": request.headers.get("cookie"), "body": body,
        "accept_encoding": request.headers.get("accept-encoding"),
        "gateway": request.headers.get_list("x-legalai-gateway"),
    }).encode()  # fmt: skip
    # a stream, as from the network (`json=` would pre-read the body, which no real response does)
    return httpx.Response(200, stream=httpx.ByteStream(echoed), headers={
        "content-type": "application/json", "set-cookie": "legalai_session=abc; HttpOnly"})  # fmt: skip


def _gateway(tmp_path: Path, client_ip: str, handler=_echo) -> tuple[TestClient, DeviceStore]:  # type: ignore[no-untyped-def]
    s = Settings(lan_port=PORT, lan_devices_path=str(tmp_path / "d.json"))
    store = DeviceStore(tmp_path / "d.json", 10, 30)
    app = build_app(s, store, LOCAL, transport=httpx.MockTransport(handler))
    client = TestClient(app, base_url=f"http://{LOCAL}:{PORT}", client=(client_ip, 50000))
    return client, store


def test_an_unpaired_phone_gets_nothing_even_claiming_to_be_this_pc(tmp_path: Path) -> None:
    client, _ = _gateway(tmp_path, PHONE)
    r = client.get("/conversar", headers={"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1"})
    assert r.status_code == 403 and "no está emparejado" in r.text


def test_a_public_address_and_a_foreign_host_are_refused(tmp_path: Path) -> None:
    client, _ = _gateway(tmp_path, "8.8.8.8")
    assert client.get("/").status_code == 403
    phone, _ = _gateway(tmp_path, PHONE)
    assert phone.get("/", headers={"host": "rebind.example:3180"}).status_code == 403


def test_pairing_then_the_app_through_the_gateway(tmp_path: Path) -> None:
    client, store = _gateway(tmp_path, PHONE)
    code, _ = store.new_code()
    r = client.get(f"/pair?code={code}", follow_redirects=False,
                   headers={"user-agent": "Mozilla/5.0 (iPhone)"})  # fmt: skip
    assert r.status_code == 303 and r.headers["location"] == "/login"
    cookie = r.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=") and "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert client.get(f"/pair?code={code}").status_code == 403, "a code works once"
    client.cookies.set("legalai_session", "s1")
    got = client.get(
        "/investigacion?c=1", headers={"X-Forwarded-For": "1.2.3.4", "x-legalai-gateway": "0"}
    ).json()
    assert got["gateway"] == ["1"], (
        "ADR-088: only the gateway marks a request as coming from the LAN"
    )
    assert got["path"] == "/investigacion" and got["query"] == "c=1"
    assert got["host"] == f"{LOCAL}:{PORT}", "the web server builds its links for this address"
    assert got["xff"] == PHONE, "the real client address replaces whatever was sent"
    assert got["cookie"] == "legalai_session=s1", "the device token never reaches the web server"
    del client.headers["accept-encoding"]  # a client that asks for no compression at all
    plain = client.get("/login").json()
    assert plain["accept_encoding"] is None, "the gateway adds no encoding the client did not ask"
    post = client.post("/api/v1/conversations", content=b'{"x":1}',
                       headers={"origin": f"http://{LOCAL}:{PORT}"})  # fmt: skip
    assert post.json()["body"] == '{"x":1}' and "legalai_session=abc" in post.headers["set-cookie"]
    foreign = client.post("/api/v1/conversations", content=b"{}",
                          headers={"origin": "http://evil.example"})  # fmt: skip
    assert foreign.status_code == 403
    store.revoke(store.devices()[0].id)
    assert client.get("/conversar").status_code == 403, "revoking ends access at once"


def test_answers_are_streamed_through(tmp_path: Path) -> None:
    def sse(_: httpx.Request) -> httpx.Response:
        chunks = [b"event: stage\ndata: {}\n\n", b"event: result\ndata: {}\n\n"]
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              stream=httpx.ByteStream(b"".join(chunks)))  # fmt: skip

    client, _ = _gateway(tmp_path, "127.0.0.1", sse)
    client.base_url = httpx.URL(f"http://127.0.0.1:{PORT}")
    r = client.post("/api/v1/conversations/x/messages/stream", content=b"{}")
    assert r.headers["content-type"] == "text/event-stream" and r.text.count("event:") == 2


def test_the_web_server_must_be_on_loopback_and_its_absence_is_said(tmp_path: Path) -> None:
    s = Settings(lan_web_url="http://192.168.1.10:3100")
    with pytest.raises(SystemExit):
        build_app(s, DeviceStore(tmp_path / "d.json", 10, 30), LOCAL)

    def down(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client, _ = _gateway(tmp_path, "127.0.0.1", down)
    client.base_url = httpx.URL(f"http://127.0.0.1:{PORT}")
    r = client.get("/")
    assert r.status_code == 502 and "no responde" in r.text


# ── the operator's command ─────────────────────────────────────────────────────────────────────
def test_pair_prints_a_link_and_a_qr_and_devices_lists_them(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    s = Settings(lan_devices_path=str(tmp_path / "d.json"))
    monkeypatch.setattr(cli, "get_settings", lambda: s)
    monkeypatch.setattr(cli, "lan_address", lambda: LOCAL)
    out = io.StringIO()
    assert cli.main(["pair"], out=out) == 0  # type: ignore[arg-type]
    text = out.getvalue()
    assert f"http://{LOCAL}:{s.lan_port}/pair?code=" in text and "█" in text
    stored = json.loads((tmp_path / "d.json").read_text(encoding="utf-8"))
    code = text.split("code=")[1].split()[0]
    assert code not in json.dumps(stored) and len(stored["codes"]) == 1
    out = io.StringIO()
    assert cli.main(["devices"], out=out) == 0  # type: ignore[arg-type]
    assert "No hay dispositivos" in out.getvalue()
    monkeypatch.setattr(cli, "lan_address", lambda: None)
    assert cli.main(["pair"], out=io.StringIO()) == 1  # type: ignore[arg-type]
