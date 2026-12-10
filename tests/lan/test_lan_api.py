"""ADR-088: LAN devices from the web, for the firm administrator at this PC only."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.api import lan as lan_api
from app.lan.access import DeviceStore
from tests.api.test_api import auth, world  # noqa: F401  (fixture)
from tests.rag.test_retrieval import corpus  # noqa: F401  (fixture)

PC = {"x-legalai-origin": "pc"}


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DeviceStore:
    s = DeviceStore(tmp_path / "devices.json", 10, 30)
    monkeypatch.setattr(lan_api, "_store", lambda _settings: s)
    monkeypatch.setattr(lan_api, "lan_address", lambda: "192.168.1.10")
    return s


def test_only_the_administrator_at_this_pc_manages_devices(world, store) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    client, *_ = world
    admin, member = auth(client), auth(client, "firm-a", "mario@a.mx")
    assert client.get("/lan/devices", headers={**member, **PC}).status_code == 403
    for origin in ({}, {"x-legalai-origin": "lan"}, {"x-legalai-origin": "PC "}):
        r = client.get("/lan/devices", headers={**admin, **origin})
        assert (r.status_code, r.json()["code"]) == (403, "lan_pc_only"), origin
    r = client.get("/lan/devices", headers={**admin, **PC})
    assert r.status_code == 200 and r.json()["devices"] == []
    assert r.json()["url"] == "http://192.168.1.10:3180"


def test_pairing_needs_the_gateway_and_gives_a_one_time_qr(world, store, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    client, *_ = world
    admin = {**auth(client), **PC}
    monkeypatch.setattr(lan_api, "_listening", lambda _port: False)
    r = client.post("/lan/pair", headers=admin)
    assert (r.status_code, r.json()["code"]) == (409, "lan_off")
    monkeypatch.setattr(lan_api, "_listening", lambda _port: True)
    r = client.post("/lan/pair", headers=admin)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["link"].startswith("http://192.168.1.10:3180/pair?code=")
    assert body["qr_svg"].lstrip().startswith("<svg") and "<script" not in body["qr_svg"]
    code = body["link"].split("code=")[1]
    token = store.redeem(code, "iPhone")
    assert token and store.redeem(code, "iPhone") is None, "the code works once"
    [dev] = client.get("/lan/devices", headers=admin).json()["devices"]
    assert dev["name"] == "iPhone"
    assert client.delete(f"/lan/devices/{dev['id']}", headers=admin).status_code == 204
    assert not store.check(token), "removed: access ends at once"
    r = client.delete(f"/lan/devices/{dev['id']}", headers=admin)
    assert (r.status_code, r.json()["code"]) == (404, "lan_device_not_found")
    # a phone on the network can neither pair nor remove
    phone = {**auth(client), "x-legalai-origin": "lan"}
    assert client.post("/lan/pair", headers=phone).status_code == 403
