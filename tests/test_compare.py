"""ADR-057: the comparison pipeline over the real routes, Postgres+RLS and scripted models."""

# ruff: noqa: F811  (pytest fixtures imported from the modules that define them)

from __future__ import annotations

import json
from itertools import count

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.agents.compare import CompareRequest, compare
from app.main import create_app
from app.orchestration.resilient import LLMUnavailableError
from tests.test_api import add_user, auth, make_state, world  # noqa: F401  (fixture)
from tests.test_retrieval import corpus  # noqa: F401  (fixture)


def body(corpus: dict, ids: list[int], **over: object) -> dict[str, object]:  # type: ignore[type-arg]
    return {"query": "artículo 1148 posesión", "jurisdiction_ids": ids, "persona": "general",
            "language": "es", **over}  # fmt: skip


def events_of(raw: str) -> list[tuple[str, dict]]:  # type: ignore[type-arg]
    return [
        (b.split("\n")[0][7:], json.loads(b.split("\n")[1][6:])) for b in raw.strip().split("\n\n")
    ]


def stream(client: TestClient, payload: dict) -> list[tuple[str, dict]]:  # type: ignore[type-arg]
    with client.stream("POST", "/compare/stream", json=payload, headers=auth(client)) as r:
        assert r.status_code == 200, r.read()
        return events_of("".join(r.iter_text()))


def test_each_cell_is_answered_and_cites_only_its_own_state(world) -> None:  # type: ignore[no-untyped-def]
    client, _, llm, corpus, *_ = world
    ev = stream(client, body(corpus, [corpus["nl"], corpus["jal"]]))
    assert [n for n, _ in ev if n in ("cell_start", "cell", "result")] == [
        "cell_start", "cell", "cell_start", "cell", "result",
    ]  # fmt: skip
    result = ev[-1][1]
    nl, jal = result["cells"]
    assert (nl["jurisdiction_id"], jal["jurisdiction_id"]) == (corpus["nl"], corpus["jal"])
    assert nl["status"] == jal["status"] == "answered"
    assert "Nuevo León" in nl["label"] and "Jalisco" in jal["label"]
    nl_ids = {c["cite_id"] for c in nl["result"]["citations"]}
    jal_ids = {c["cite_id"] for c in jal["result"]["citations"]}
    # the same article number exists in both states: each cell cites only its own
    assert nl_ids and all("-NL-" in c or "-FED-" in c for c in nl_ids)
    assert jal_ids and all("-JAL-" in c or "-FED-" in c for c in jal_ids)
    assert len(llm.calls) == 2  # one drafting call per cell, nothing that "compares"


def test_the_question_never_chooses_the_jurisdiction(world) -> None:  # type: ignore[no-untyped-def]
    """ADR-055 (1): naming another state in the text moves no cell."""
    client, _, _, corpus, *_ = world
    ev = stream(client, body(corpus, [corpus["nl"], corpus["fed"]],
                             query="artículo 1148 posesión en Jalisco, Código Civil del Estado de Jalisco"))  # fmt: skip
    for cell in ev[-1][1]["cells"]:
        assert cell["jurisdiction_id"] in (corpus["nl"], corpus["fed"])
        for c in (cell["result"] or {}).get("citations", []):
            assert "-JAL-" not in c["cite_id"]


def test_bad_requests_are_refused_before_any_model_call(world) -> None:  # type: ignore[no-untyped-def]
    client, _state, llm, corpus, *_ = world
    h = auth(client)
    for ids in ([corpus["nl"]], [corpus["nl"], corpus["nl"]], [corpus["nl"], 999_999],
                [corpus["nl"], corpus["jal"], corpus["fed"], corpus["ca"], 1]):  # fmt: skip
        r = client.post("/compare/stream", json=body(corpus, ids), headers=h)
        assert r.status_code == 422, (ids, r.status_code)
    assert (
        client.post("/compare/stream", json=body(corpus, [corpus["nl"], corpus["jal"]])).status_code
        == 401
    )
    assert llm.calls == []


def test_a_cell_that_fails_does_not_hide_the_others_and_says_why(  # type: ignore[no-untyped-def]
    app_engine, provisioner_engine, tenant_a, corpus
) -> None:
    class Down:
        def complete(self, *a: object, **k: object) -> object:
            raise LLMUnavailableError([("drafting-primary", "provider error")])

    with provisioner_engine.begin() as c:
        c.execute(text("UPDATE tenants SET slug = 'firm-a' WHERE id = :t"), {"t": tenant_a})
    add_user(app_engine, tenant_a, "ana@a.mx")
    with TestClient(create_app(make_state(app_engine, Down()))) as client:
        ev = stream(client, body(corpus, [corpus["nl"], corpus["jal"]]))
    cells = ev[-1][1]["cells"]
    assert [(c["status"], c["reason"]) for c in cells] == [("error", "llm_unavailable")] * 2


def test_the_rate_limit_stops_the_remaining_cells_with_a_reason(  # type: ignore[no-untyped-def]
    app_engine, provisioner_engine, tenant_a, corpus
) -> None:
    from tests.test_chat_service import ScriptedLLM

    with provisioner_engine.begin() as c:
        c.execute(text("UPDATE tenants SET slug = 'firm-a' WHERE id = :t"), {"t": tenant_a})
    add_user(app_engine, tenant_a, "ana@a.mx")
    with TestClient(
        create_app(make_state(app_engine, ScriptedLLM("FAITHFUL"), user_burst=1))
    ) as client:
        ev = stream(client, body(corpus, [corpus["nl"], corpus["jal"]]))
    cells = ev[-1][1]["cells"]
    assert cells[0]["status"] == "answered"
    assert (cells[1]["status"], cells[1]["reason"]) == ("not_run", "rate_limited")


def test_the_time_budget_stops_before_a_cell_never_inside_one(world, admin_engine) -> None:  # type: ignore[no-untyped-def]
    _, state, _, corpus, tenant_a, _ = world
    with admin_engine.connect() as c:
        user = c.execute(text("SELECT id FROM users WHERE email = 'ana@a.mx'")).scalar_one()
    ticks = count(step=400)  # each look at the clock is 400 s later; the budget is 600 s
    req = CompareRequest(query="artículo 1148 posesión", persona="general",
                         jurisdiction_ids=(corpus["nl"], corpus["jal"], corpus["fed"]))  # fmt: skip
    r = compare(state.engine, tenant_a, user, req, state.chat, clock=lambda: float(next(ticks)))
    assert [c.status for c in r.cells] == ["answered", "not_run", "not_run"]
    assert {c.reason for c in r.cells[1:]} == {"budget_time"}


def test_every_answered_cell_leaves_its_own_audit_row(world, admin_engine) -> None:  # type: ignore[no-untyped-def]
    client, _, _, corpus, tenant_a, _ = world
    q = "SELECT count(*) FROM audit_log WHERE tenant_id = :t"
    with admin_engine.connect() as c:
        before = c.execute(text(q), {"t": tenant_a}).scalar_one()
    stream(client, body(corpus, [corpus["nl"], corpus["jal"]]))
    with admin_engine.connect() as c:
        assert c.execute(text(q), {"t": tenant_a}).scalar_one() == before + 2


def test_a_state_column_answered_only_with_a_federal_only_code_is_marked() -> None:
    """Live check 2026-11-28: the Jalisco column of "¿Cuándo existe un contrato de arrendamiento?"
    cited only CCF art. 2398 (its own art. 1980 ranked lower)."""
    import uuid

    from app.agents.compare import only_federal_scope
    from app.chat.service import ChatResult, Citation

    def res(*apps: str | None, status: str = "answered") -> ChatResult:
        cites = tuple(
            Citation(cite_id=f"X-{i}", citation_string="x", applicability=a)  # type: ignore[arg-type]
            for i, a in enumerate(apps)
        )
        return ChatResult(request_id=uuid.uuid4(), status=status, answer="a", refusal_block=None,  # type: ignore[arg-type]
                          refusal_reason=None, citations=cites)  # fmt: skip

    assert only_federal_scope(res("federal_scope"))
    assert not only_federal_scope(
        res("federal_scope", None)
    )  # the state's own article is cited too
    assert not only_federal_scope(res())  # no citation
    assert not only_federal_scope(res("federal_scope", status="refused"))


def test_the_settings_bound_the_pipeline() -> None:
    import pytest

    from app.settings import Settings

    for bad in ({"compare_max_jurisdictions": 1}, {"compare_max_jurisdictions": 9},
                {"pipeline_max_seconds": 5}):  # fmt: skip
        with pytest.raises(ValueError):
            Settings(**bad)  # type: ignore[arg-type]
