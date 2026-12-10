"""rag.md "baselines before optimization": per-arm switches for eval runs (semantic only, lexical
only, fused order without rerank). The product defaults are unchanged."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine

from app.db.session import tenant_transaction
from app.ingestion.tokens import ApproxCounter
from app.rag.context import load_session_context
from app.rag.pipeline import retrieve
from app.settings import Settings
from tests.fakes import FakeReranker
from tests.rag.test_crossref_retrieval import lft  # noqa: F401 (fixture)
from tests.rag.test_retrieval import EMB

Q = "¿Puede el trabajador solicitar la reinstalación o la indemnización?"


def run(app_engine: Engine, fed: int, q: str = Q, **kw: object):  # type: ignore[no-untyped-def]
    tenant = uuid.uuid4()
    s = Settings(refusal_tau=0.0, **kw)  # type: ignore[arg-type]
    with tenant_transaction(app_engine, tenant) as c:
        ctx = load_session_context(c, tenant, fed, language="es")
        return retrieve(c, ctx, q, embedder=EMB, reranker=FakeReranker(), counter=ApproxCounter(),
                        settings=s)  # fmt: skip


def test_defaults_are_the_product() -> None:
    s = Settings()
    assert s.retrieval_arms == "both" and s.retrieval_rerank_order is True


@pytest.mark.parametrize("arms", ["semantic", "lexical"])
def test_one_arm_empties_the_other(app_engine: Engine, lft: int, arms: str) -> None:  # noqa: F811
    q = "reinstalación indemnización"  # every word is in the text: the lexical arm answers too
    both = run(app_engine, lft, q)
    one = run(app_engine, lft, q, retrieval_arms=arms)
    assert both.semantic_ids and both.lexical_ids  # the fixture feeds both arms
    if arms == "semantic":
        assert one.semantic_ids == both.semantic_ids and one.lexical_ids == ()
    else:
        assert one.lexical_ids == both.lexical_ids and one.semantic_ids == ()
    assert set(h.cite_id for h in one.hits) <= set(both.semantic_ids) | set(both.lexical_ids)


def test_without_rerank_order_the_same_candidates_keep_the_fused_order(
    app_engine: Engine,
    lft: int,  # noqa: F811
) -> None:
    ranked = run(app_engine, lft, retrieval_rerank_top=3)
    fused = run(app_engine, lft, retrieval_rerank_top=3, retrieval_rerank_order=False)
    assert {h.cite_id for h in fused.hits} <= set(fused.semantic_ids) | set(fused.lexical_ids)
    # the gate reads the same rerank scores either way: same best score, only order may differ
    assert max(h.score for h in fused.hits) <= max(h.score for h in ranked.hits) + 1e-9
