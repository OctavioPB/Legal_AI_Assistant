"""ADR-056: the planner role and the sub-question searches it adds."""

# ruff: noqa: F811  (pytest fixtures imported from the modules that define them)

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from sqlalchemy import Engine

from app.agents.planner import PLANNER_ALIAS, PLANNER_SCHEMA, clean, plan, planned
from app.db.session import tenant_transaction
from app.ingestion.tokens import ApproxCounter
from app.orchestration.client import LLMResult
from app.prompts.composer import Composer
from app.rag.context import load_session_context
from app.rag.pipeline import Retrieval, retrieve
from app.settings import Settings
from tests.fakes import FakeEmbedder, FakeReranker
from tests.rag.test_retrieval import corpus  # noqa: F401  (fixture)

S = Settings(refusal_tau=0.3)
ONE = Settings(refusal_tau=0.3, retrieval_rerank_top=1)  # one own hit: room is visible
Q = "¿Cuántos días de vacaciones me tocan y cuánto es la prima vacacional?"


class PlannerLLM:
    """Answers the planner with a fixed text; records what it was sent."""

    supports_schema = True

    def __init__(self, text: str | Exception) -> None:
        self.text, self.calls = text, []  # type: ignore[var-annotated]

    def complete(self, alias: Any, **kw: Any) -> LLMResult:
        self.calls.append((alias, kw))
        if isinstance(self.text, Exception):
            raise self.text
        return LLMResult(text=self.text, alias=alias, resolved_model_id="fake-utility")


def issues(*qs: str) -> str:
    return json.dumps({"issues": list(qs)})


# ── what code accepts from the model ─────────────────────────────────────────────────────────────
def test_clean_keeps_only_distinct_short_issues() -> None:
    long = " ".join(["palabra"] * (S.planner_max_words + 1))
    got = clean(["¿Cuántos días de vacaciones?", "  ¿Cuánto es la   prima vacacional? ",
                 "¿cuantos DIAS de vacaciones?", Q, long, 7, ""], Q, S)  # fmt: skip
    assert got == ("¿Cuántos días de vacaciones?", "¿Cuánto es la prima vacacional?")


def test_one_issue_or_none_means_no_subqueries() -> None:
    assert clean(["¿Cuántos días de vacaciones?"], Q, S) == ()
    assert clean([], Q, S) == ()
    assert clean("not a list", Q, S) == ()


def test_the_count_is_capped() -> None:
    many = [f"¿Cuestión número {n}?" for n in range(10)]
    assert len(clean(many, Q, S)) == S.planner_max_subqueries


# ── the planner call ────────────────────────────────────────────────────────────────────────────
def test_the_question_goes_in_the_user_turn_never_the_system_prompt() -> None:
    llm = PlannerLLM(issues("¿Cuántos días de vacaciones?", "¿Cuánto es la prima vacacional?"))
    p = plan(llm, Composer(), Q, S, tenant_id="t", max_tokens=512, supports_schema=True)
    assert p.subqueries == ("¿Cuántos días de vacaciones?", "¿Cuánto es la prima vacacional?")
    assert p.prompt_version == "utility/planner@v1" and p.resolved_model_id == "fake-utility"
    alias, kw = llm.calls[0]
    assert alias == PLANNER_ALIAS and kw["user"] == Q and Q not in kw["system"]
    assert kw["schema"] == PLANNER_SCHEMA and kw["max_tokens"] == S.planner_max_tokens


def test_a_failing_or_garbled_planner_never_fails_the_answer() -> None:
    from app.orchestration.resilient import LLMUnavailableError

    down = plan(PlannerLLM(LLMUnavailableError([("cheap-utility", "x")])), Composer(), Q, S,
                tenant_id="t", max_tokens=512, supports_schema=True)  # fmt: skip
    assert down.subqueries == () and down.error == "LLMUnavailableError"
    bad = plan(PlannerLLM("no es json"), Composer(), Q, S, tenant_id="t", max_tokens=512,
               supports_schema=True)  # fmt: skip
    assert bad.subqueries == () and bad.error == "bad_json"


def test_it_runs_only_for_the_workflows_switched_on() -> None:
    class Deps:
        settings = S
        llm = PlannerLLM(issues("a b", "c d"))
        composer = Composer()

        class aliases:
            @staticmethod
            def spec(_a: str) -> Any:
                return type("Spec", (), {"max_answer_tokens": 512})()

    assert planned(Deps, Q, "conversar", "t") is None and Deps.llm.calls == []  # off by default
    Deps.settings = Settings(refusal_tau=0.3, planner_workflows=("conversar",))
    assert planned(Deps, Q, "conversar", "t") is not None
    assert planned(Deps, Q, "dossier_builder", "t") is None


def test_the_settings_bound_the_planner() -> None:
    for bad in ({"planner_max_subqueries": 0}, {"planner_max_subqueries": 6},
                {"planner_hits_per_subquery": 0}, {"planner_max_words": 2},
                {"planner_max_tokens": 1024}):  # fmt: skip
        with pytest.raises(ValueError):
            Settings(**bad)  # type: ignore[arg-type]


# ── what a sub-question may add to retrieval ────────────────────────────────────────────────────
def _run(engine: Engine, tenant: uuid.UUID, jid: int, query: str, extra: tuple[str, ...],
         settings: Settings = ONE) -> Retrieval:  # fmt: skip
    with tenant_transaction(engine, tenant) as c:
        ctx = load_session_context(c, tenant, jid, language="es")
        return retrieve(c, ctx, query, embedder=FakeEmbedder(), reranker=FakeReranker(),
                        counter=ApproxCounter(), settings=settings, extra_queries=extra)  # fmt: skip


def test_a_subquestion_only_adds_after_the_questions_own_hits(  # type: ignore[no-untyped-def]
    app_engine, corpus, tenant_a
) -> None:
    alone = _run(app_engine, tenant_a, corpus["nl"], "artículo 48 reinstalación Junta", ())
    both = _run(app_engine, tenant_a, corpus["nl"], "artículo 48 reinstalación Junta",
                ("posesión de buena fe prescripción adquisitiva",))  # fmt: skip
    assert [h.cite_id for h in both.hits][: len(alone.hits)] == [h.cite_id for h in alone.hits]
    (sub,) = both.extra
    assert sub.added and all("CCNL-ART1148" in i for i in sub.added)
    assert [h.cite_id for h in both.hits][len(alone.hits) :] == list(sub.added)
    assert alone.extra == ()


def test_a_subquestion_never_rescues_a_refused_question(  # type: ignore[no-untyped-def]
    app_engine, corpus, tenant_a
) -> None:
    r = _run(app_engine, tenant_a, corpus["nl"], "mecánica cuántica de agujeros negros",
             ("posesión de buena fe prescripción adquisitiva",),
             Settings(refusal_tau=0.9, retrieval_rerank_top=1))  # fmt: skip
    assert r.refusal is not None and r.extra == () and r.fragments == ()


def test_a_subquestion_naming_another_state_finds_nothing_there(  # type: ignore[no-untyped-def]
    app_engine, corpus, tenant_a
) -> None:
    """ADR-055 (1): a sub-question is text for the arms; the scope is the session's."""
    r = _run(app_engine, tenant_a, corpus["nl"], "artículo 48 reinstalación Junta",
             ("posesión jalisciense reglas propias de Jalisco",))  # fmt: skip
    assert not any("CCJAL" in h.cite_id for h in r.hits)
    assert not any("CCJAL" in i for x in r.extra for i in x.ids)


def test_a_subquestion_below_tau_adds_nothing(  # type: ignore[no-untyped-def]
    app_engine, corpus, tenant_a
) -> None:
    r = _run(app_engine, tenant_a, corpus["nl"], "artículo 48 reinstalación Junta",
             ("mecánica cuántica de agujeros negros",),
             Settings(refusal_tau=0.6, retrieval_rerank_top=1))  # fmt: skip
    if r.refusal is None:
        (sub,) = r.extra
        assert sub.ids == () and sub.added == ()


# ── the answer path ─────────────────────────────────────────────────────────────────────────────
def test_the_answer_reports_each_issue_from_code(  # type: ignore[no-untyped-def]
    app_engine, corpus, tenant_a
) -> None:
    from app.chat.service import ChatDeps, ChatRequest, answer_query
    from app.observability.trace import InMemoryTracer
    from app.orchestration.aliases import AliasRegistry

    nl_id: list[str] = []

    class Both:
        """Plans two issues, then answers citing whatever unit of art. 1148 it was shown."""

        supports_schema = True

        def __init__(self) -> None:
            self.calls: list[str] = []

        def complete(self, alias: Any, **kw: Any) -> LLMResult:
            self.calls.append(alias)
            if alias == PLANNER_ALIAS:
                return LLMResult(text=issues("reinstalación ante la Junta",
                                             "posesión de buena fe prescripción adquisitiva"),
                                 alias=alias, resolved_model_id="fake-utility")  # fmt: skip
            ids = [i for i in kw["system"].split('"') if "CCNL-ART1148" in i]
            nl_id.extend(ids[:1])
            text = f"La posesión de buena fe se pierde por la prescripción [cite: {ids[0]}]."
            return LLMResult(text=text, alias=alias, resolved_model_id="fake-draft")

    s = Settings(refusal_tau=0.3, retrieval_rerank_top=1, planner_workflows=("conversar",))
    llm, tracer = Both(), InMemoryTracer()
    deps = ChatDeps(embedder=FakeEmbedder(), reranker=FakeReranker(), counter=ApproxCounter(),
                    settings=s, composer=Composer(), llm=llm, aliases=AliasRegistry(),  # type: ignore[arg-type]
                    tracer=tracer, require_pinned_models=False)  # fmt: skip
    with tenant_transaction(app_engine, tenant_a) as c:
        ctx = load_session_context(c, tenant_a, corpus["nl"], language="es")
        req = ChatRequest(query="artículo 48 reinstalación Junta y posesión de buena fe",
                          persona="general", workflow="conversar")  # fmt: skip
        res = answer_query(c, ctx, req, deps)
    assert llm.calls[0] == PLANNER_ALIAS
    assert res.status == "answered"
    by_q = {i.query: i for i in res.issues}
    assert by_q["posesión de buena fe prescripción adquisitiva"].supported
    tr = tracer.get(tenant_a, res.request_id)
    assert tr.planner is not None and tr.planner["prompt_version"] == "utility/planner@v1"
    assert len(tr.planner["searches"]) == 2  # type: ignore[arg-type]
    assert tr.versions["planner_prompt"] == "utility/planner@v1"
