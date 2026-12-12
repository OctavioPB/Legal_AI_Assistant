"""ADR-117: remote mode, the LAN gateway behind Tailscale Funnel. Every request reaches it from the
tunnel's loopback connection, so nothing may be trusted for coming from 127.0.0.1."""

from __future__ import annotations

import io
import json
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient

from app.api import lan as lan_api
from app.lan import __main__ as cli
from app.lan.access import COOKIE, DeviceStore, cross_site, decide_remote
from app.lan.gateway import build_app
from app.lan.remote import name_from_status
from app.settings import Settings
from tests.api.test_api import auth, world  # noqa: F401  (fixture)
from tests.rag.test_retrieval import corpus  # noqa: F401  (fixture)

HOST = "legal-pc.tailnet-1234.ts.net"


def test_remote_rules_never_trust_loopback() -> None:
    assert decide_remote(HOST, HOST, "/", False).reason == "not_paired"
    assert decide_remote("127.0.0.1:3190", HOST, "/", True).reason == "forbidden_host"
    assert decide_remote("evil.example", HOST, "/", True).reason == "forbidden_host"
    assert decide_remote(HOST, "", "/", True).reason == "forbidden_host"
    assert decide_remote(HOST.upper(), HOST, "/conversar", True).allowed
    assert decide_remote(f"{HOST}:443", HOST, "/", True).allowed
    assert decide_remote(HOST, HOST, "/pair?code=x", False).allowed  # the link checks its own code
    assert cross_site("POST", f"http://{HOST}", HOST, "https"), "the tunnel serves https only"
    assert not cross_site("POST", f"https://{HOST}", HOST, "https")


def test_the_public_name_comes_from_tailscale_status() -> None:
    assert name_from_status({"Self": {"DNSName": "Legal-PC.tailnet-1234.ts.net."}}) == HOST
    assert name_from_status({"Self": {"DNSName": ""}}) is None
    assert name_from_status({}) is None


async def _echo(request: httpx.Request) -> httpx.Response:
    body = json.dumps({
        "host": request.headers.get("host"), "cookie": request.headers.get("cookie"),
        "gateway": request.headers.get_list("x-legalai-gateway"),
    }).encode()  # fmt: skip
    # a stream, as from the network (`json=` would pre-read the body, which no real response does)
    return httpx.Response(200, stream=httpx.ByteStream(body),
                          headers={"content-type": "application/json"})  # fmt: skip


def _remote(tmp_path: Path) -> tuple[TestClient, DeviceStore]:
    s = Settings(lan_devices_path=str(tmp_path / "d.json"))
    store = DeviceStore(tmp_path / "d.json", 10, 30)
    app = build_app(s, store, None, transport=httpx.MockTransport(_echo), public_host=HOST)
    # the tunnel connects from loopback, as Tailscale does
    return TestClient(app, base_url=f"https://{HOST}", client=("127.0.0.1", 50000)), store


def test_a_visitor_from_the_internet_needs_the_link_then_reaches_only_the_login(
    tmp_path: Path,
) -> None:
    client, store = _remote(tmp_path)
    r = client.get("/conversar")
    assert r.status_code == 403 and "enlace de acceso" in r.text, "loopback socket is not trust"
    assert "Strict-Transport-Security" in r.headers
    assert client.get("/", headers={"host": "127.0.0.1:3190"}).status_code == 403
    code, _ = store.new_code(72 * 60)
    r = client.get(f"/pair?code={code}", follow_redirects=False,
                   headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0)"})  # fmt: skip
    assert r.status_code == 303 and r.headers["location"] == "/login"
    cookie = r.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=") and "Secure" in cookie and "HttpOnly" in cookie
    got = client.get("/login").json()
    assert got["gateway"] == ["remote"], "the web's PC-only pages refuse it (ADR-088)"
    assert got["host"] == HOST and got["cookie"] is None, "the device token stays at the gateway"
    assert [d.via for d in store.devices()] == ["remote"]
    bad = client.post("/api/v1/x", content=b"{}", headers={"origin": "https://evil.example"})
    assert bad.status_code == 403
    store.revoke(store.devices()[0].id)
    assert client.get("/login").status_code == 403, "revoking ends access at once"


def test_a_remote_link_lasts_hours_and_still_works_once(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    s = Settings(lan_devices_path=str(tmp_path / "d.json"), remote_host=HOST)
    monkeypatch.setattr(cli, "get_settings", lambda: s)
    monkeypatch.setattr(cli, "lan_address", lambda: None)
    out = io.StringIO()
    assert cli.main(["pair", "--remote"], out=out) == 0  # type: ignore[arg-type]
    text = out.getvalue()
    assert f"https://{HOST}/pair?code=" in text
    code = text.split("code=")[1].split()[0]
    stored = json.loads((tmp_path / "d.json").read_text(encoding="utf-8"))
    assert code not in json.dumps(stored)
    store = DeviceStore(tmp_path / "d.json", 10, 30)
    assert store.redeem(code, "x", "remote") and store.redeem(code, "x", "remote") is None


def test_without_tailscale_the_remote_commands_say_so(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    s = Settings(lan_devices_path=str(tmp_path / "d.json"))
    monkeypatch.setattr(cli, "get_settings", lambda: s)
    monkeypatch.setattr(cli, "lan_address", lambda: None)
    monkeypatch.setattr(cli, "public_name", lambda: None)
    for argv in (["pair", "--remote"], ["remote"]):
        out = io.StringIO()
        assert cli.main(argv, out=out) == 1  # type: ignore[arg-type]
        assert "Tailscale" in out.getvalue()


def test_the_devices_page_makes_remote_links_at_this_pc_only(world, tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    client, *_ = world
    store = DeviceStore(tmp_path / "devices.json", 10, 30)
    monkeypatch.setattr(lan_api, "_store", lambda _settings: store)
    monkeypatch.setattr(lan_api, "lan_address", lambda: "192.168.1.10")
    monkeypatch.setattr(lan_api, "public_name", lambda: HOST)
    admin = {**auth(client), "x-legalai-origin": "pc"}
    monkeypatch.setattr(lan_api, "_listening", lambda _port: False)
    r = client.post("/lan/pair?via=remote", headers=admin)
    assert (r.status_code, r.json()["code"]) == (409, "remote_off")
    monkeypatch.setattr(lan_api, "_listening", lambda _port: True)
    state = client.get("/lan/devices", headers=admin).json()
    assert state["remote_enabled"] and state["remote_url"] == f"https://{HOST}"
    r = client.post("/lan/pair?via=remote", headers=admin)
    assert r.status_code == 200 and r.json()["link"].startswith(f"https://{HOST}/pair?code=")
    remote = {**auth(client), "x-legalai-origin": "remote"}
    r = client.post("/lan/pair?via=remote", headers=remote)
    assert (r.status_code, r.json()["code"]) == (403, "lan_pc_only"), "a remote visitor cannot pair"


@pytest.mark.parametrize("mark", ["remote", "1"])
def test_the_gateway_mark_is_never_pc(mark: str) -> None:
    route = Path("web/src/app/api/v1/[...path]/route.ts").read_text(encoding="utf-8")
    assert (
        'mark === "remote" ? "remote" : "lan"' in route
        and 'if (mark === null) return "pc"' in route
    )
