"""ADR-057 + ADR-061: the comparison pipeline, run in the background, over the real routes,
Postgres+RLS and scripted models."""

# ruff: noqa: F811  (pytest fixtures imported from the modules that define them)

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import count

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.agents.compare import CompareRequest, compare
from app.main import create_app
from app.orchestration.resilient import LLMUnavailableError
from tests.api.test_api import add_user, auth, make_state, world  # noqa: F401  (fixture)
from tests.rag.test_retrieval import corpus  # noqa: F401  (fixture)


def body(corpus: dict, ids: list[int], **over: object) -> dict[str, object]:  # type: ignore[type-arg]
    return {"query": "artículo 1148 posesión", "jurisdiction_ids": ids, "persona": "general",
            "language": "es", **over}  # fmt: skip


class Deferred:
    """A pipeline pool that holds jobs until the test runs them (a queued run stays queued)."""

    def __init__(self) -> None:
        self.jobs: list[Callable[[], None]] = []

    def submit(self, job: Callable[[], None]) -> None:
        self.jobs.append(job)

    def run_all(self) -> None:
        while self.jobs:
            self.jobs.pop(0)()


def run_to_end(client: TestClient, payload: dict, h: dict[str, str] | None = None) -> dict:  # type: ignore[type-arg]
    """InlineJobs (the test default) runs the job inside the POST, so the run is finished here."""
    h = h or auth(client)
    r = client.post("/compare/runs", json=payload, headers=h)
    assert r.status_code == 202, r.text
    got = client.get(f"/compare/runs/{r.json()['id']}", headers=h)
    assert got.status_code == 200
    return got.json()  # type: ignore[no-any-return]


def start(client: TestClient, payload: dict, h: dict[str, str]) -> str:  # type: ignore[type-arg]
    r = client.post("/compare/runs", json=payload, headers=h)
    assert r.status_code == 202, r.text
    return str(r.json()["id"])


def test_each_cell_is_answered_and_cites_only_its_own_state(world) -> None:  # type: ignore[no-untyped-def]
    client, _, llm, corpus, *_ = world
    run = run_to_end(client, body(corpus, [corpus["nl"], corpus["jal"]]))
    assert run["status"] == "done" and run["progress"] == {} and run["finished_at"]
    nl, jal = run["cells"]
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
    run = run_to_end(client, body(corpus, [corpus["nl"], corpus["fed"]],
                     query="artículo 1148 posesión en Jalisco, Código Civil del Estado de Jalisco"))  # fmt: skip
    for cell in run["cells"]:
        assert cell["jurisdiction_id"] in (corpus["nl"], corpus["fed"])
        for c in (cell["result"] or {}).get("citations", []):
            assert "-JAL-" not in c["cite_id"]


def test_bad_requests_are_refused_before_any_model_call(world) -> None:  # type: ignore[no-untyped-def]
    client, _state, llm, corpus, *_ = world
    h = auth(client)
    for ids in ([corpus["nl"]], [corpus["nl"], corpus["nl"]], [corpus["nl"], 999_999],
                [corpus["nl"], corpus["jal"], corpus["fed"], corpus["ca"], 1]):  # fmt: skip
        r = client.post("/compare/runs", json=body(corpus, ids), headers=h)
        assert r.status_code == 422, (ids, r.status_code)
    assert (
        client.post("/compare/runs", json=body(corpus, [corpus["nl"], corpus["jal"]])).status_code
        == 401
    )
    assert llm.calls == []
    assert client.get("/compare/runs", headers=h).json() == []  # nothing was stored either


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
        run = run_to_end(client, body(corpus, [corpus["nl"], corpus["jal"]]))
    assert run["status"] == "done"  # the pipeline ended; each cell says why it has no answer
    assert [(c["status"], c["reason"]) for c in run["cells"]] == [("error", "llm_unavailable")] * 2


def test_the_rate_limit_stops_the_remaining_cells_with_a_reason(  # type: ignore[no-untyped-def]
    app_engine, provisioner_engine, tenant_a, corpus
) -> None:
    from tests.chat.test_chat_service import ScriptedLLM

    with provisioner_engine.begin() as c:
        c.execute(text("UPDATE tenants SET slug = 'firm-a' WHERE id = :t"), {"t": tenant_a})
    add_user(app_engine, tenant_a, "ana@a.mx")
    with TestClient(
        create_app(make_state(app_engine, ScriptedLLM("FAITHFUL"), user_burst=1))
    ) as client:
        cells = run_to_end(client, body(corpus, [corpus["nl"], corpus["jal"]]))["cells"]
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
    run_to_end(client, body(corpus, [corpus["nl"], corpus["jal"]]))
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
                {"pipeline_max_seconds": 5}, {"pipeline_max_active_per_user": 0},
                {"pipeline_runs_listed": 0}, {"pipeline_runs_listed": 101}):  # fmt: skip
        with pytest.raises(ValueError):
            Settings(**bad)  # type: ignore[arg-type]


# ── ADR-061: background runs ───────────────────────────────────────────────────────────────────
def test_a_run_is_kept_and_seen_only_by_its_author(world) -> None:  # type: ignore[no-untyped-def]
    client, _, _, corpus, *_ = world
    run = run_to_end(client, body(corpus, [corpus["nl"], corpus["jal"]]))
    h = auth(client)
    listed = client.get("/compare/runs", headers=h).json()
    assert [r["id"] for r in listed] == [run["id"]]
    assert listed[0]["query"] == "artículo 1148 posesión"
    colleague, other_firm = auth(client, email="mario@a.mx"), auth(client, "firm-b", "bruno@b.mx")
    for hh in (colleague, other_firm):
        assert client.get(f"/compare/runs/{run['id']}", headers=hh).status_code == 404
        assert client.get("/compare/runs", headers=hh).json() == []
        assert client.post(f"/compare/runs/{run['id']}/cancel", headers=hh).status_code == 404
        assert client.delete(f"/compare/runs/{run['id']}", headers=hh).status_code == 404
    assert client.get(f"/compare/runs/{run['id']}", headers=h).status_code == 200


def test_a_queued_run_shows_its_cells_as_pending_then_finishes(world) -> None:  # type: ignore[no-untyped-def]
    client, state, llm, corpus, *_ = world
    state.pipelines = Deferred()
    h = auth(client)
    r = client.post("/compare/runs", json=body(corpus, [corpus["nl"], corpus["jal"]]), headers=h)
    queued = r.json()
    assert r.status_code == 202 and queued["status"] == "queued" and llm.calls == []
    assert [c["status"] for c in queued["cells"]] == ["pending", "pending"]
    assert "Jalisco" in queued["cells"][1]["label"]
    state.pipelines.run_all()
    done = client.get(f"/compare/runs/{queued['id']}", headers=h).json()
    assert done["status"] == "done" and [c["status"] for c in done["cells"]] == ["answered"] * 2


def test_cancel_before_the_start_runs_no_cell(world) -> None:  # type: ignore[no-untyped-def]
    client, state, llm, corpus, *_ = world
    state.pipelines = Deferred()
    h = auth(client)
    rid = start(client, body(corpus, [corpus["nl"], corpus["jal"]]), h)
    assert client.post(f"/compare/runs/{rid}/cancel", headers=h).status_code == 202
    state.pipelines.run_all()
    run = client.get(f"/compare/runs/{rid}", headers=h).json()
    assert run["status"] == "cancelled" and llm.calls == []


def test_cancel_during_a_cell_lets_it_finish_and_stops_the_rest(  # type: ignore[no-untyped-def]
    world, admin_engine, settings, migrated_db
) -> None:
    """ADR-055 (5): a started cell ends validated; the next ones are not run."""
    import uuid

    from sqlalchemy import create_engine

    from app.agents.runs import cancel_run

    client, state, llm, corpus, tenant_a, _ = world
    state.pipelines = Deferred()
    h = auth(client)
    rid = start(client, body(corpus, [corpus["nl"], corpus["jal"], corpus["fed"]]), h)
    with admin_engine.connect() as c:
        user = c.execute(text("SELECT id FROM users WHERE email = 'ana@a.mx'")).scalar_one()
    # The Cancel request arrives on another connection while the cell holds the app's only one.
    other = create_engine(settings.app_url(migrated_db), pool_size=1, max_overflow=0)
    inner = llm.complete

    def complete(*a: object, **k: object) -> object:
        assert cancel_run(other, tenant_a, user, uuid.UUID(rid))  # the user presses Cancel mid-cell
        return inner(*a, **k)

    llm.complete = complete
    try:
        state.pipelines.run_all()
    finally:
        other.dispose()
    run = client.get(f"/compare/runs/{rid}", headers=h).json()
    assert run["status"] == "cancelled"
    assert [(c["status"], c.get("reason")) for c in run["cells"]] == [
        ("answered", None), ("not_run", "cancelled"), ("not_run", "cancelled"),
    ]  # fmt: skip


def test_a_user_may_hold_only_a_few_active_runs(world) -> None:  # type: ignore[no-untyped-def]
    client, state, _, corpus, *_ = world
    state.pipelines = Deferred()
    h = auth(client)
    payload = body(corpus, [corpus["nl"], corpus["jal"]])
    for _ in range(state.settings.pipeline_max_active_per_user):
        start(client, payload, h)
    r = client.post("/compare/runs", json=payload, headers=h)
    assert (r.status_code, r.json()["detail"]) == (429, "compare_queue_full")
    start(client, payload, auth(client, email="mario@a.mx"))  # a colleague has a queue of their own


def test_a_run_lost_in_a_restart_is_reported_interrupted(world) -> None:  # type: ignore[no-untyped-def]
    client, state, _, corpus, *_ = world
    state.pipelines = Deferred()
    h = auth(client)
    payload = body(corpus, [corpus["nl"], corpus["jal"]])
    rid = start(client, payload, h)
    state.started_at = datetime.now(UTC) + timedelta(hours=1)  # the process started again since
    run = client.get(f"/compare/runs/{rid}", headers=h).json()
    assert run["status"] == "interrupted" and run["progress"] == {}
    for _ in range(state.settings.pipeline_max_active_per_user):  # it no longer fills the queue
        start(client, payload, h)


def test_a_deleted_run_is_gone_and_its_queued_job_does_nothing(world) -> None:  # type: ignore[no-untyped-def]
    client, state, llm, corpus, *_ = world
    state.pipelines = Deferred()
    h = auth(client)
    rid = start(client, body(corpus, [corpus["nl"], corpus["jal"]]), h)
    assert client.delete(f"/compare/runs/{rid}", headers=h).status_code == 204
    state.pipelines.run_all()
    assert llm.calls == []
    assert client.get(f"/compare/runs/{rid}", headers=h).status_code == 404
