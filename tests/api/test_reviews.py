# ruff: noqa: F811  (pytest fixtures imported from another test module)
"""ADR-094: a lawyer reviews a stored answer inside the product, over the real routes and Postgres + RLS."""

from __future__ import annotations

import json
import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from app.api.reviews import invited
from app.settings import Settings
from tests.api.test_api import auth
from tests.api.test_client_files import conversation, firm, matter  # noqa: F401

GOOD = {"faithful": "yes", "applicable": "partial", "complete": "no", "note": "Falta el art. 48."}


def _answer(admin_engine, tenant, conv: str, status: str = "answered") -> str:  # type: ignore[no-untyped-def]
    """A question and its stored answer (written as the superuser: no model involved)."""
    rid = str(uuid.uuid4())
    cites = [
        {"cite_id": "MX-FED-LFT-ART47-v1", "citation_string": "Ley Federal del Trabajo, art. 47"}
    ]
    with admin_engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO messages (tenant_id, conversation_id, seq, role, action, content) "
                "VALUES (:t, :c, 1, 'user', 'ask', '¿Qué pasa sin aviso escrito?')"
            ),
            {"t": tenant, "c": conv},
        )
        c.execute(
            text(
                "INSERT INTO messages (tenant_id, conversation_id, seq, role, action, content, status, citations, "
                "request_id) VALUES (:t, :c, 2, 'assistant', 'ask', 'Se presume injustificado [cite: MX-FED-LFT-"
                "ART47-v1].', :s, CAST(:j AS jsonb), :r)"
            ),
            {"t": tenant, "c": conv, "s": status, "j": json.dumps(cites), "r": rid},
        )
    return rid


def test_the_sample_is_the_same_answers_for_everyone_and_bounded() -> None:
    ids = [uuid.UUID(int=i << 100) for i in range(40)]
    picked = [i for i in ids if invited(i, 5)]
    assert picked == [i for i in ids if invited(i, 5)] and 0 < len(picked) < len(ids)
    assert all(invited(i, 1) for i in ids)
    with pytest.raises(ValidationError):
        Settings(review_sample_every=0)


def test_a_lawyer_reviews_an_answer_and_rewrites_it(firm, admin_engine) -> None:  # type: ignore[no-untyped-def]
    client, _, j, tenant_a, _ = firm
    ana = auth(client)
    conv = conversation(client, ana, j["fed"], None)
    rid = _answer(admin_engine, tenant_a, conv)
    url = f"/conversations/{conv}/reviews/{rid}"
    first = client.get(url, headers=ana)
    assert first.status_code == 200 and first.json()["review"] is None
    assert isinstance(first.json()["invited"], bool)
    saved = client.post(url, json=GOOD, headers=ana).json()["review"]
    assert saved["faithful"] == "yes" and saved["note"] == "Falta el art. 48."
    again = client.post(url, json={**GOOD, "complete": "yes", "note": ""}, headers=ana).json()[
        "review"
    ]
    assert again["complete"] == "yes" and again["note"] == ""
    with admin_engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM answer_reviews")).scalar_one() == 1


def test_only_who_sees_the_conversation_reviews_it_and_each_keeps_their_own(
    firm, admin_engine
) -> None:  # type: ignore[no-untyped-def]
    client, _, j, tenant_a, _ = firm
    ana, mario = auth(client), auth(client, email="mario@a.mx")
    bruno = auth(client, "firm-b", "bruno@b.mx")
    m = matter(client, ana)
    conv = conversation(client, ana, j["fed"], m)
    rid = _answer(admin_engine, tenant_a, conv)
    url = f"/conversations/{conv}/reviews/{rid}"
    assert client.post(url, json=GOOD, headers=ana).status_code == 200
    # a colleague outside the matter and another firm: as if it did not exist
    for h in (mario, bruno):
        assert client.get(url, headers=h).status_code == 404
        assert client.post(url, json=GOOD, headers=h).status_code == 404
    mario_id = next(
        c["user_id"]
        for c in client.get("/matters/colleagues", headers=ana).json()
        if c["email"] == "mario@a.mx"
    )
    assert client.post(
        f"/matters/{m}/members", json={"user_id": mario_id}, headers=ana
    ).status_code in (200, 201, 204)
    # a member reviews the same answer: his own review, Ana's untouched
    assert client.get(url, headers=mario).json()["review"] is None
    client.post(url, json={**GOOD, "faithful": "no"}, headers=mario)
    assert client.get(url, headers=ana).json()["review"]["faithful"] == "yes"
    assert client.get(url, headers=mario).json()["review"]["faithful"] == "no"


def test_only_a_delivered_answer_is_reviewed_and_the_grades_are_closed(firm, admin_engine) -> None:  # type: ignore[no-untyped-def]
    client, _, j, tenant_a, _ = firm
    ana = auth(client)
    conv = conversation(client, ana, j["fed"], None)
    refused = _answer(admin_engine, tenant_a, conv, status="refused")
    assert client.get(f"/conversations/{conv}/reviews/{refused}", headers=ana).status_code == 404
    assert (
        client.get(f"/conversations/{conv}/reviews/{uuid.uuid4()}", headers=ana).status_code == 404
    )
    conv2 = conversation(client, ana, j["fed"], None)
    rid = _answer(admin_engine, tenant_a, conv2)
    url = f"/conversations/{conv2}/reviews/{rid}"
    assert client.post(url, json={**GOOD, "faithful": "maybe"}, headers=ana).status_code == 422
    assert client.post(url, json={**GOOD, "note": "x" * 2001}, headers=ana).status_code == 422
    assert client.post(url, json={**GOOD, "score": 5}, headers=ana).status_code == 422


def test_a_lawyer_downloads_their_own_reviews_as_golden_candidates(firm, admin_engine) -> None:  # type: ignore[no-untyped-def]
    client, _, j, tenant_a, _ = firm
    ana, mario = auth(client), auth(client, email="mario@a.mx")
    conv = conversation(client, ana, j["fed"], None)
    rid = _answer(admin_engine, tenant_a, conv)
    client.post(f"/conversations/{conv}/reviews/{rid}", json=GOOD, headers=ana)
    mine = client.get("/reviews/mine", headers=ana).json()
    assert len(mine) == 1
    r = mine[0]
    assert r["question"] == "¿Qué pasa sin aviso escrito?" and r["cited"] == ["MX-FED-LFT-ART47-v1"]
    assert r["jurisdiction"]["country"] == "MX" and r["jurisdiction"]["level"] == "federal"
    assert (r["faithful"], r["applicable"], r["complete"]) == ("yes", "partial", "no")
    assert client.get("/reviews/mine", headers=mario).json() == []


def test_deleting_the_conversation_deletes_its_reviews(firm, admin_engine) -> None:  # type: ignore[no-untyped-def]
    client, _, j, tenant_a, _ = firm
    ana = auth(client)
    conv = conversation(client, ana, j["fed"], None)
    rid = _answer(admin_engine, tenant_a, conv)
    client.post(f"/conversations/{conv}/reviews/{rid}", json=GOOD, headers=ana)
    assert client.delete(f"/conversations/{conv}", headers=ana).status_code in (200, 204)
    with admin_engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM answer_reviews")).scalar_one() == 0
