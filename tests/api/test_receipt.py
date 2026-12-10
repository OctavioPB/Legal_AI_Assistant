"""ADR-081: the verification receipt of a delivered answer, over the real routes and Postgres+RLS."""

from __future__ import annotations

from sqlalchemy import Engine, text

from app.chat.receipt import NOT_VERIFIED, check_quotes
from app.db.session import PUBLIC_CORPUS_TENANT_ID
from tests.api.test_api import auth, world  # noqa: F401  (fixture)
from tests.api.test_conversations import create, send
from tests.helpers import seed_lineage
from tests.rag.test_retrieval import corpus  # noqa: F401  (fixture)

A, B = "MX-FED-LFT-ART47-v1", "MX-FED-LFT-ART48-v1"
ART47 = "Son causas de rescisión de la relación de trabajo, sin responsabilidad para el patrón: I. Engañarlo"


def test_quotations_are_checked_against_the_article_cited_in_their_own_sentence() -> None:
    texts = {A: [ART47], B: ["El trabajador podrá solicitar la reinstalación en el trabajo."]}
    answer = (
        'El artículo dice: "son causas de rescisión de la relación de trabajo" [cite: MX-FED-LFT-ART47-v1].\n'
        'También dice "son causas de rescisión de la relación" [cite: MX-FED-LFT-ART48-v1].\n'
        'Una cita "muy corta" no se cuenta [cite: MX-FED-LFT-ART47-v1].\n'
        "«sin responsabilidad para el patrón: I. Engañarlo» [cite: MX-FED-LFT-ART47-v1]."
    )
    quotes, sentences = check_quotes(answer, texts, min_words=5)
    assert sentences == 4
    assert [(q.verified, q.cite_ids) for q in quotes] == [
        (True, (A,)),
        (False, (B,)),  # the text exists, but in a fragment NOT cited in that sentence
        (True, (A,)),
    ]
    assert check_quotes("Sin comillas [cite: X].", texts, 5)[0] == []


def test_an_answer_has_a_receipt_its_colleague_and_another_firm_cannot_read(world) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    client, *_ = world
    h = auth(client)
    conv = create(client, h, world[3])
    msg = send(client, h, conv["id"], "artículo 47 rescisión probidad")[-1][1]["messages"][1]
    url = f"/conversations/{conv['id']}/receipts/{msg['request_id']}"
    r = client.get(url, headers=h)
    assert r.status_code == 200, r.text
    rec = r.json()
    assert rec["status"] == "answered" and rec["grounded"] is True
    assert rec["attempts"] >= 1 and rec["retrieved"] >= 1 and rec["model_id"]
    cited = [c["cite_id"] for c in msg["citations"]]
    assert rec["citations"] == len(cited) == rec["citations_resolved"]
    assert [u["cite_id"] for u in rec["units"]] == cited
    assert all(u["current"] and u["change"] is None and u["version_label"] for u in rec["units"])
    assert rec["sentences"] >= 1 and rec["not_verified"] == list(NOT_VERIFIED)
    # RLS: a colleague of the same firm (not the author, no shared matter) and another firm
    assert client.get(url, headers=auth(client, "firm-a", "mario@a.mx")).status_code == 404
    assert client.get(url, headers=auth(client, "firm-b", "bruno@b.mx")).status_code == 404
    other = f"/conversations/{conv['id']}/receipts/00000000-0000-0000-0000-00000000abcd"
    assert client.get(other, headers=h).status_code == 404


def test_a_cited_unit_reformed_after_the_answer_says_so_and_where_it_leads(
    world,  # noqa: F811
    admin_engine: Engine,
    ingestor_engine: Engine,
) -> None:  # type: ignore[no-untyped-def]
    client, *_ = world
    h = auth(client)
    conv = create(client, h, world[3])
    msg = send(client, h, conv["id"], "artículo 47 rescisión probidad")[-1][1]["messages"][1]
    old = msg["citations"][0]["cite_id"]
    with admin_engine.begin() as c:  # the reform retires the unit (superuser: a test-only step)
        c.execute(text("UPDATE chunks SET is_current = false WHERE cite_id = :c"), {"c": old})
    seed_lineage(ingestor_engine, PUBLIC_CORPUS_TENANT_ID, "Ley LFT", old, old + "r2")
    rec = client.get(f"/conversations/{conv['id']}/receipts/{msg['request_id']}", headers=h).json()
    unit = next(u for u in rec["units"] if u["cite_id"] == old)
    assert (unit["current"], unit["change"], unit["successor"]) == (False, "amended", old + "r2")
    assert (
        rec["citations_resolved"] == rec["citations"]
    )  # the old text is still stored (invariant 3)
