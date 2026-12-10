"""ADR-059: reform-impact notes of a matter, over the real routes, Postgres+RLS, a real reform
lineage (the watcher's fixture: LFT v1 -> v2) and a scripted model."""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.chat.impact import word_diff
from app.ingestion.corpus import BY_KEY
from app.ingestion.tokens import ApproxCounter
from app.ingestion.watch import FetchResult, Watcher
from app.main import create_app
from app.orchestration.client import LLMResult
from tests.api.test_api import add_user, auth, make_state
from tests.lawtext import (
    EMB,
    LFT_URL,
    ROBOTS,
    WATCH_SETTINGS,
    FakeFetcher,
    FakeParser,
    ingest_law,
    ok,
    pdf,
    v1,
    v2,
)

OLD = "v2026.05.14"
AMENDED = f"MX-FED-LFT-ART47-FRACII-{OLD}"
UNCHANGED = f"MX-FED-LFT-ART48-{OLD}"
REMOVED = f"MX-FED-LFT-ART49-{OLD}"


class NoteLLM:
    """Writes a note that cites every unit it was shown (old and current), nothing else."""

    supports_schema = True

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def complete(self, alias: Any, **kw: Any) -> LLMResult:
        self.calls.append({"alias": alias, **kw})
        heads = re.findall(r'cite_id="([^"]+)"', kw["system"])
        also = [i for grp in re.findall(r'also="([^"]*)"', kw["system"]) for i in grp.split()]
        ids = list(dict.fromkeys([*heads, *also]))
        cites = "; ".join(ids)
        body = (
            "## QUÉ CAMBIÓ\n"
            f"- La fracción citada por el asunto cambió de redacción con la reforma [cite: {cites}].\n"
            "## QUÉ REVISAR EN EL ASUNTO\n"
            "- [razonamiento estratégico] Revise los argumentos del asunto que se apoyan en ella."
        )
        return LLMResult(text=body, alias=alias, resolved_model_id="fake-draft")


@pytest.fixture
def reformed(ingestor_engine: Engine, tmp_path: Path) -> None:
    ingest_law(ingestor_engine, v1())
    f = FakeFetcher({ROBOTS: FetchResult(404), LFT_URL: ok(pdf(v2()))})
    w = Watcher(settings=WATCH_SETTINGS, engine=ingestor_engine, fetcher=f, parser=FakeParser(),
                embedder=EMB, counter=ApproxCounter(), inbox=tmp_path / "inbox",
                history=tmp_path / "history", out=io.StringIO())  # fmt: skip
    [o] = w.run((BY_KEY["LFT"],))
    assert o.outcome == "ingested", o.detail


@pytest.fixture
def app(app_engine, provisioner_engine, tenant_a, tenant_b, reformed):  # type: ignore[no-untyped-def]
    with provisioner_engine.begin() as c:
        c.execute(text("UPDATE tenants SET slug = 'firm-a' WHERE id = :t"), {"t": tenant_a})
        c.execute(text("UPDATE tenants SET slug = 'firm-b' WHERE id = :t"), {"t": tenant_b})
    add_user(app_engine, tenant_a, "ana@a.mx", "admin")
    add_user(app_engine, tenant_a, "mario@a.mx")
    add_user(app_engine, tenant_b, "bruno@b.mx")
    llm = NoteLLM()
    state = make_state(app_engine, llm)
    with TestClient(create_app(state)) as client:
        yield client, llm, state


def matter_citing(client: TestClient, h: dict[str, str], *ids: str) -> str:
    r = client.post("/matters", json={"title": "Pérez vs. ACME",
                                      "description": "Despido de un trabajador por faltas de probidad."},
                    headers=h)  # fmt: skip
    assert r.status_code == 201, r.text
    mid = str(r.json()["id"])
    for i in ids:
        assert (
            client.post(f"/matters/{mid}/sources", json={"cite_id": i}, headers=h).status_code
            == 204
        )
    return mid


def generate(client: TestClient, h: dict[str, str], mid: str, cite_id: str) -> dict[str, Any]:
    with client.stream("POST", f"/matters/{mid}/impact/stream", json={"cite_id": cite_id},
                       headers=h) as r:  # fmt: skip
        assert r.status_code == 200, r.read()
        raw = "".join(r.iter_text())
    events = [(b.split("\n")[0][7:], json.loads(b.split("\n")[1][6:]))
              for b in raw.strip().split("\n\n")]  # fmt: skip
    assert events[-1][0] == "result", events[-1]
    return events[-1][1]  # type: ignore[no-any-return]


def test_word_diff_is_code_and_says_what_was_removed_and_added() -> None:
    d = word_diff("el patrón deberá dar aviso", "el patrón deberá dar aviso escrito", "es", 3000)
    assert d == "+ agregado: «escrito»"
    d = word_diff("pagar seis días", "pagar doce días", "es", 3000)
    assert d == "- suprimido: «seis»\n+ agregado: «doce»"
    assert word_diff("x", None, "es", 3000).startswith("(sin texto vigente")
    assert len(word_diff("a " * 2000, "b " * 2000, "en", 100)) <= 102


def test_a_note_on_an_amended_unit_is_validated_and_stored(app) -> None:  # type: ignore[no-untyped-def]
    client, llm, _ = app
    h = auth(client)
    mid = matter_citing(client, h, AMENDED)
    note = generate(client, h, mid, AMENDED)
    assert note["status"] == "answered" and note["change"] == "amended"
    assert note["cite_id"] == AMENDED and note["current_cite_id"].endswith("-v2026.10.01")
    cited = {c["cite_id"] for c in note["citations"]}
    assert AMENDED in cited and note["current_cite_id"] in cited  # both versions, as shown
    (call,) = llm.calls
    assert call["alias"] == "drafting-primary"
    assert "nota breve para el abogado" in call["system"]
    # the matter's free text and the code's comparison travel in the USER turn only
    assert "faltas de probidad" in call["user"] and "faltas de probidad" not in call["system"].split(
        "<contexto_recuperado>")[0]  # fmt: skip
    assert "calculada por el sistema (no es fuente)" in call["user"]
    assert "agregado" in call["user"] or "suprimido" in call["user"]
    # ADR-070: each fragment says which text it is (both versions share one citation otherwise)
    old_v, new_v = AMENDED.rpartition("-v")[2], note["current_cite_id"].rpartition("-v")[2]
    assert f"texto anterior, versión {old_v}" in call["system"]
    assert f"texto vigente, versión {new_v}" in call["system"]
    listed = client.get(f"/matters/{mid}/impact", headers=h).json()
    assert [n["id"] for n in listed] == [note["id"]]


def test_a_removed_unit_is_noted_from_its_old_text_alone(app) -> None:  # type: ignore[no-untyped-def]
    client, llm, _ = app
    h = auth(client)
    mid = matter_citing(client, h, REMOVED)
    note = generate(client, h, mid, REMOVED)
    assert note["change"] == "removed" and note["current_cite_id"] is None
    assert note["status"] == "answered"
    assert {c["cite_id"] for c in note["citations"]} == {REMOVED}
    assert "(sin texto vigente" in llm.calls[0]["user"]


def test_only_a_unit_the_matter_cited_and_a_reform_changed_is_noted(app) -> None:  # type: ignore[no-untyped-def]
    client, llm, _ = app
    h = auth(client)
    mid = matter_citing(client, h, UNCHANGED)
    r = client.post(f"/matters/{mid}/impact/stream", json={"cite_id": AMENDED}, headers=h)
    assert (r.status_code, r.json()["code"]) == (422, "impact_not_cited")
    r = client.post(f"/matters/{mid}/impact/stream", json={"cite_id": UNCHANGED}, headers=h)
    assert (r.status_code, r.json()["code"]) == (422, "impact_no_reform")
    assert llm.calls == []


def test_a_note_is_as_private_as_its_matter(app) -> None:  # type: ignore[no-untyped-def]
    client, _, _ = app
    h = auth(client)
    mid = matter_citing(client, h, AMENDED)
    note = generate(client, h, mid, AMENDED)
    for other in (auth(client, email="mario@a.mx"), auth(client, "firm-b", "bruno@b.mx")):
        assert client.get(f"/matters/{mid}/impact", headers=other).status_code == 404
        r = client.post(f"/matters/{mid}/impact/stream", json={"cite_id": AMENDED}, headers=other)
        assert r.status_code == 404
        assert (
            client.delete(f"/matters/{mid}/impact/{note['id']}", headers=other).status_code == 404
        )
    assert client.delete(f"/matters/{mid}/impact/{note['id']}", headers=h).status_code == 204
    assert client.get(f"/matters/{mid}/impact", headers=h).json() == []


def test_editorial_notes_and_list_markers_are_not_a_change() -> None:
    """The CPF of 2026-11-13: the lineage marked 25 of 67 articles "amended" whose words were the
    same once the publication's notes and Docling's list markers were removed."""
    from app.chat.impact import editorial_only

    old = ("Artículo 13.- Son autores o partícipes del delito: I.- Los que acuerden o preparen su "
           "realización. Párrafo adicionado DOF 14-01-1985 Fracción reformada DOF 10-01-1994 "
           "2. IX.- Atentas las circunstancias. Fe de erratas al artículo DOF 31-08-1931. "
           "Reformado DOF 09-03-1946, 13-01-1984")  # fmt: skip
    new = ("Última reforma DOF 13-11-2026 Artículo 13.- Son autores o partícipes del delito: "
           "I.- Los que acuerden o preparen su realización. IX.- Atentas las circunstancias.")  # fmt: skip
    assert editorial_only(old, new)
    assert not editorial_only("prisión de seis meses a seis años", "prisión de tres a siete años")
    # Docling's list markers before lettered and roman items (CPF art. 15, fracc. VIII-X)
    assert editorial_only("VIII.- Error: 2. A) Sobre el tipo; 3. IX.- Atentas; 4. X.- Caso fortuito.",
                          "VIII.- Error: A) Sobre el tipo; IX.- Atentas; X.- Caso fortuito.")  # fmt: skip
    assert not editorial_only("Artículo 1.- Pena de 2 años.", "Artículo 1.- Pena de años.")
    assert editorial_only(
        "conducta.\n2. Si los errores del art\u00edculo",
        "conducta.\n- Si los errores del art\u00ed\u00adculo",
    )
    assert not editorial_only("Los que acuerden su realización.", "Los que acuerden.")


def test_removed_text_that_sits_in_another_unit_today_moved_it_was_not_repealed() -> None:
    """The CPF of 2026-11-13 stores art. 13 fracc. VI-VIII inside art. 12: a note must not call
    that text repealed."""
    from app.chat.impact import moved_elsewhere, removed_runs

    tail = "VI.- Los que dolosamente presten ayuda o auxilien a otro para su comisión;"
    old = f"Artículo 13.- Son autores: I.- Los que acuerden. {tail}"
    new = "Artículo 13.- Son autores: I.- Los que acuerden."
    runs = removed_runs(old, new, 8)
    assert runs and runs[0][0] == "vi"
    units = [("MX-FED-CPF-ART12-v2", f"Artículo 12.- Existe tentativa punible. {tail}"),
             ("MX-FED-CPF-ART13-v2", new)]  # fmt: skip
    assert moved_elsewhere(runs, units, "MX-FED-CPF-ART13", 8) == ["MX-FED-CPF-ART12-v2"]
    assert moved_elsewhere(runs, units[1:], "MX-FED-CPF-ART13", 8) == []  # truly removed


def test_a_note_longer_than_its_table_allows_is_refused_not_an_internal_error(app) -> None:  # type: ignore[no-untyped-def]
    """ADR-070: found live 2026-11-29 (art. 426, 3 of 3): a grounded note over 12 000 characters
    passed the validator (limit 200 000) and broke the table's CHECK; now the workflow's limit is
    the table's, so it is refused like any runaway output."""
    client, llm, _ = app
    h = auth(client)
    mid = matter_citing(client, h, AMENDED)
    real = llm.complete
    pad = "\n- [razonamiento estratégico] Revise los argumentos del asunto." * 400  # > 12 000 chars

    def long_note(alias: Any, **kw: Any) -> LLMResult:
        r = real(alias, **kw)
        return LLMResult(text=r.text + pad, alias=r.alias, resolved_model_id=r.resolved_model_id)

    llm.complete = long_note  # type: ignore[method-assign]
    note = generate(client, h, mid, AMENDED)  # a result, not an internal error
    assert note["status"] == "refused" and note["content"] is None
    assert len(llm.calls) == 2  # the first attempt and its one regeneration, then the refusal
