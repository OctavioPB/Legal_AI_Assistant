"""ADR-084 (document types), ADR-085 (links from a matter's documents to the law) and ADR-086 (search
inside a matter), over the real routes and Postgres + RLS."""

from __future__ import annotations

import typing
from pathlib import Path

from sqlalchemy import text

from app.api.files import Kind
from app.chat.cheatsheet import collect
from app.db.session import PUBLIC_CORPUS_TENANT_ID, tenant_transaction
from tests.api.test_api import auth
from tests.api.test_client_files import CONTRACT, conversation, firm, matter, upload  # noqa: F401
from tests.api.test_conversations import send
from tests.helpers import seed_lineage

LETTER = """AVISO DE RESCISIÓN DE LA RELACIÓN DE TRABAJO

Por medio del presente se le comunica que, a partir de esta fecha, se rescinde la relación de trabajo
sin responsabilidad para la empresa, por haber incurrido en faltas de probidad durante sus labores.

La causa consiste en la sustracción de mercancía del almacén el día tres de octubre.
"""


def _law_unit(state) -> str:  # type: ignore[no-untyped-def]
    with tenant_transaction(state.engine, PUBLIC_CORPUS_TENANT_ID, allow_public=True) as c:
        return str(
            c.execute(
                text(
                    "SELECT cite_id FROM chunks WHERE cite_id LIKE 'MX-FED-LFT-ART%' "
                    "AND NOT is_navigation ORDER BY cite_id LIMIT 1"
                )
            ).scalar_one()
        )


def _file(client, h, j, m, body: str = CONTRACT, kind: str = "contrato", title: str = "Contrato"):  # type: ignore[no-untyped-def]
    r = upload(client, h, body.encode(), title=title, kind=kind, jurisdiction_id=j["fed"],
               matter_id=m)  # fmt: skip
    assert r.status_code == 202 and r.json()["status"] == "ready", r.text
    units = client.get(f"/files/{r.json()['id']}/text", headers=h).json()
    return r.json()["id"], units


# ── ADR-084: document types ────────────────────────────────────────────────────────────────────
def test_the_document_types_cover_every_area_and_match_the_database() -> None:
    from importlib import import_module

    mig = import_module("app.db.migrations.versions.0024_matter_links_and_kinds")
    assert set(typing.get_args(Kind)) == set(mig.KINDS)
    for k in (
        "carta_despido",
        "recibo_nomina",
        "acta_registro_civil",
        "denuncia",
        "titulo_credito",
    ):
        assert k in mig.KINDS
    web = (Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "api.ts").read_text(
        "utf-8"
    )
    assert all(f'"{k}"' in web for k in mig.KINDS), "the page offers the same closed list"


def test_a_dismissal_letter_is_uploaded_with_its_own_type_and_an_unknown_type_is_refused(
    firm,  # noqa: F811
) -> None:  # type: ignore[no-untyped-def]
    client, _, j, *_ = firm
    ana = auth(client)
    m = matter(client, ana)
    fid, units = _file(client, ana, j, m, LETTER, "carta_despido", "Carta de despido")
    assert client.get(f"/files/{fid}", headers=ana).json()["kind"] == "carta_despido" and units
    bad = upload(
        client, ana, LETTER.encode(), title="x", kind="pasaporte", jurisdiction_id=j["fed"]
    )
    assert bad.status_code == 422


# ── ADR-085: links ─────────────────────────────────────────────────────────────────────────────
def test_a_clause_is_linked_to_the_law_listed_with_both_names_and_removed_with_its_file(
    firm,  # noqa: F811
) -> None:  # type: ignore[no-untyped-def]
    client, state, j, *_ = firm
    ana = auth(client)
    m = matter(client, ana)
    fid, units = _file(client, ana, j, m)
    clause = next(u for u in units if "PENA CONVENCIONAL" in u["text"])
    law = _law_unit(state)
    body = {"document_cite_id": clause["cite_id"], "law_cite_id": law, "note": "Pena excesiva"}
    r = client.post(f"/matters/{m}/links", json=body, headers=ana)
    assert r.status_code == 201, r.text
    link = r.json()
    assert (link["document_title"], link["note"], link["change"]) == (
        "Contrato",
        "Pena excesiva",
        None,
    )
    assert "CUARTA" in link["document_citation"] and link["law_citation"].startswith("Ley Federal")
    again = client.post(f"/matters/{m}/links", json={**body, "note": "Revisar"}, headers=ana)
    assert again.status_code == 201 and again.json()["id"] == link["id"], "one link per pair"
    [listed] = client.get(f"/matters/{m}", headers=ana).json()["links"]
    assert listed["note"] == "Revisar"
    assert client.delete(f"/files/{fid}", headers=ana).status_code == 204
    assert client.get(f"/matters/{m}", headers=ana).json()["links"] == [], "gone with its file"


def test_only_this_matters_document_and_a_real_law_unit_can_be_linked(firm) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    client, state, j, *_ = firm
    ana = auth(client)
    m1, m2 = matter(client, ana, "Uno"), matter(client, ana, "Dos")
    _, units2 = _file(client, ana, j, m2)
    law = _law_unit(state)
    other = {"document_cite_id": units2[0]["cite_id"], "law_cite_id": law}
    assert client.post(f"/matters/{m1}/links", json=other, headers=ana).status_code == 404
    _, units1 = _file(client, ana, j, m1)
    doc = units1[0]["cite_id"]
    for bad_law in ("MX-FED-LFT-ART99999-v1", units1[1]["cite_id"]):  # unknown; a document, not law
        r = client.post(f"/matters/{m1}/links", json={"document_cite_id": doc,
                                                      "law_cite_id": bad_law}, headers=ana)  # fmt: skip
        assert r.status_code == 404, bad_law
    ok = client.post(f"/matters/{m1}/links", json={"document_cite_id": doc, "law_cite_id": law},
                     headers=ana)  # fmt: skip
    assert ok.status_code == 201
    # RLS: a colleague outside the matter and another firm see no matter at all
    for who in (auth(client, "firm-a", "mario@a.mx"), auth(client, "firm-b", "bruno@b.mx")):
        assert client.get(f"/matters/{m1}", headers=who).status_code == 404
        assert client.post(f"/matters/{m1}/links", json={"document_cite_id": doc,
                                                         "law_cite_id": law}, headers=who).status_code == 404  # fmt: skip
        r = client.delete(f"/matters/{m1}/links/{ok.json()['id']}", headers=who)
        assert r.status_code == 404
    assert client.delete(f"/matters/{m1}/links/{ok.json()['id']}", headers=ana).status_code == 204


def test_a_reform_of_a_linked_article_raises_an_alert_and_marks_the_link(
    firm,  # noqa: F811
    ingestor_engine,
) -> None:  # type: ignore[no-untyped-def]
    client, state, j, *_ = firm
    ana = auth(client)
    m = matter(client, ana)
    _, units = _file(client, ana, j, m)
    law = _law_unit(state)
    client.post(f"/matters/{m}/links", json={"document_cite_id": units[0]["cite_id"],
                                             "law_cite_id": law}, headers=ana)  # fmt: skip
    seed_lineage(
        ingestor_engine, PUBLIC_CORPUS_TENANT_ID, "Ley Federal del Trabajo", law, law + "r2"
    )
    alerts = client.get("/reforms/alerts", headers=ana).json()
    assert [(a["where"], a["matter_id"], a["cite_id"]) for a in alerts] == [("matter_link", m, law)]
    [link] = client.get(f"/matters/{m}", headers=ana).json()["links"]
    assert (link["change"], link["current_cite_id"]) == ("amended", law + "r2")


def test_the_key_points_sheet_reads_the_links_as_material_and_their_units_as_sources(
    firm,  # noqa: F811
) -> None:  # type: ignore[no-untyped-def]
    client, state, j, tenant_a, _ = firm
    ana = auth(client)
    m = matter(client, ana)
    _, units = _file(client, ana, j, m)
    law = _law_unit(state)
    client.post(f"/matters/{m}/links", json={"document_cite_id": units[-1]["cite_id"],
                                             "law_cite_id": law, "note": "Ver plazo"},
                headers=ana)  # fmt: skip
    with tenant_transaction(state.engine, tenant_a) as c:
        user = c.execute(text("SELECT id FROM users WHERE email = 'ana@a.mx'")).scalar_one()
    with tenant_transaction(state.engine, tenant_a, user_id=user) as c:
        mat = collect(c, tenant_a, m, "es", state.chat)  # type: ignore[arg-type]
    assert (
        "Vínculos del abogado entre documentos y ley" in mat.user_text
        and "Ver plazo" in mat.user_text
    )
    assert {units[-1]["cite_id"], law} <= set(mat.saved)
    assert mat.counts["links"] == 1 and mat.counts["saved_sources"] == 0


# ── ADR-086: search ────────────────────────────────────────────────────────────────────────────
def test_a_matter_is_searched_across_its_documents_notes_links_and_conversations(firm) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    client, state, j, *_ = firm
    ana = auth(client)
    m, other = matter(client, ana, "Uno"), matter(client, ana, "Dos")
    _, units = _file(client, ana, j, m)
    _file(client, ana, j, other, LETTER, "carta_despido", "Carta")  # another matter's document
    client.post(f"/matters/{m}/notes", json={"body": "La pena convencional parece desproporcionada"},
                headers=ana)  # fmt: skip
    client.post(f"/matters/{m}/links", json={"document_cite_id": units[0]["cite_id"],
                "law_cite_id": _law_unit(state), "note": "honorarios pendientes"}, headers=ana)  # fmt: skip
    send(client, ana, conversation(client, ana, j["fed"], m), "pena convencional del contrato")

    hits = client.get(f"/matters/{m}/search", params={"q": "pena convencional"}, headers=ana).json()
    kinds = {h["kind"] for h in hits["hits"]}
    assert {"document", "note", "message"} <= kinds, kinds
    doc = next(h for h in hits["hits"] if h["kind"] == "document")
    assert doc["title"] == "Contrato" and doc["cite_id"].startswith("CF-")
    assert "\u0001" in doc["snippet"] and "\u0002" in doc["snippet"], "matches are marked"
    link = client.get(f"/matters/{m}/search", params={"q": "honorarios pendientes"}, headers=ana)
    assert any(h["kind"] == "link" for h in link.json()["hits"])
    # the other matter's dismissal letter is never found from this matter
    probity = client.get(f"/matters/{m}/search", params={"q": "probidad"}, headers=ana).json()
    assert all(h["kind"] != "document" for h in probity["hits"])
    found = client.get(f"/matters/{other}/search", params={"q": "probidad"}, headers=ana).json()
    assert [h["kind"] for h in found["hits"]] == ["document"]
    # RLS and input bounds
    mario = auth(client, "firm-a", "mario@a.mx")
    assert (
        client.get(f"/matters/{m}/search", params={"q": "pena"}, headers=mario).status_code == 404
    )
    assert client.get(f"/matters/{m}/search", params={"q": "a"}, headers=ana).status_code == 422


def test_one_search_spans_every_matter_the_user_can_see_and_no_other(firm) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    """ADR-090: the scope is what RLS shows (creator or member), never a colleague's own matter."""
    client, _, j, *_ = firm
    ana, mario = auth(client), auth(client, "firm-a", "mario@a.mx")
    m1, m2 = matter(client, ana, "Uno"), matter(client, ana, "Dos")
    _file(client, ana, j, m1)
    _file(client, ana, j, m2, LETTER, "carta_despido", "Carta")
    theirs = matter(client, mario, "De Mario")
    _file(client, mario, j, theirs, LETTER, "carta_despido", "Carta de Mario")
    hits = client.get("/matters-search/search", params={"q": "probidad"}, headers=ana).json()[
        "hits"
    ]
    assert {(h["kind"], h["matter_title"]) for h in hits} == {("document", "Dos")}
    both = client.get("/matters-search/search", params={"q": "contrato OR probidad"}, headers=ana)
    assert {h["matter_title"] for h in both.json()["hits"]} == {"Uno", "Dos"}
    own = client.get("/matters-search/search", params={"q": "probidad"}, headers=mario).json()
    assert {h["matter_title"] for h in own["hits"]} == {"De Mario"}
    bruno = auth(client, "firm-b", "bruno@b.mx")
    assert (
        client.get("/matters-search/search", params={"q": "probidad"}, headers=bruno).json()["hits"]
        == []
    )
