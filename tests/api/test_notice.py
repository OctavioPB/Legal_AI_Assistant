# ruff: noqa: F811  (pytest fixtures imported from another test module)
"""ADR-119: a visitor from the internet accepts the privacy notice before using the app."""

from __future__ import annotations

from tests.api.test_api import auth, settings, world  # noqa: F401
from tests.rag.test_retrieval import corpus  # noqa: F401  (fixture)

REMOTE = {"x-legalai-origin": "remote"}
VERSION = settings().privacy_notice_version


def test_the_notice_is_public_and_names_its_version(world) -> None:  # type: ignore[no-untyped-def]
    client, *_ = world
    r = client.get("/notice")
    assert r.status_code == 200 and r.json()["version"] == VERSION


def test_a_remote_visitor_must_accept_before_using_the_app(world) -> None:  # type: ignore[no-untyped-def]
    client, *_ = world
    h = {**auth(client), **REMOTE}
    r = client.get("/conversations?kind=chat", headers=h)
    assert r.status_code == 403 and r.json()["code"] == "notice_required"
    assert client.get("/me", headers=h).status_code == 200  # the notice page needs to know who
    a = client.get("/notice/acceptance", headers=h).json()
    assert a == {"version": VERSION, "accepted_at": None, "required": True}
    # a version the page did not show is not accepted
    r = client.post("/notice/acceptance", headers=h, json={"version": "1999-01-01"})
    assert r.status_code == 409 and r.json()["code"] == "notice_outdated"
    assert client.get("/conversations?kind=chat", headers=h).status_code == 403
    r = client.post("/notice/acceptance", headers=h, json={"version": VERSION})
    assert r.status_code == 200 and r.json()["accepted_at"] is not None
    assert (
        client.post("/notice/acceptance", headers=h, json={"version": VERSION}).status_code == 200
    )
    assert client.get("/conversations?kind=chat", headers=h).status_code == 200


def test_one_users_acceptance_does_not_open_the_app_for_a_colleague(world) -> None:  # type: ignore[no-untyped-def]
    client, *_ = world
    ana = {**auth(client), **REMOTE}
    client.post("/notice/acceptance", headers=ana, json={"version": VERSION})
    mario = {**auth(client, "firm-a", "mario@a.mx"), **REMOTE}
    assert client.get("/conversations?kind=chat", headers=mario).status_code == 403


def test_at_this_pc_and_on_the_home_network_the_notice_is_not_required(world) -> None:  # type: ignore[no-untyped-def]
    client, *_ = world
    h = auth(client)
    for origin in ({}, {"x-legalai-origin": "pc"}, {"x-legalai-origin": "lan"}):
        assert client.get("/conversations?kind=chat", headers={**h, **origin}).status_code == 200
    assert client.get("/notice/acceptance", headers=h).json()["required"] is False


def test_acceptance_needs_a_signed_in_user(world) -> None:  # type: ignore[no-untyped-def]
    client, *_ = world
    assert client.post("/notice/acceptance", json={"version": VERSION}).status_code == 401
