"""ADR-054 B: the state's own law ahead of the federal-matters-only codes in a state session."""

from __future__ import annotations

import uuid

from app.rag.pipeline import local_first
from app.rag.types import Hit
from app.settings import Settings


def hit(cite: str) -> Hit:
    return Hit(chunk_id=uuid.uuid4(), cite_id=cite, citation_string=cite, document_id=uuid.uuid4(),
               node_id=uuid.uuid4(), text="t", breadcrumb="b", score=0.0, rank=0)  # fmt: skip


CCF = "MX-FED-CCF-ART2398-v2026.11"
JAL = "MX-JAL-CCJAL-ART1980-v2024.06"
LFT = "MX-FED-LFT-ART47-v2026.11"
LOW = "MX-JAL-CCJAL-ART5-v2024.06"


def ids(order: list[tuple[Hit, float]]) -> list[str]:
    return [h.cite_id for h, _ in order]


def test_the_states_own_article_goes_ahead_of_the_federal_civil_code() -> None:
    """Live 2026-11-28: Jalisco's column cited only CCF art. 2398; its own art. 1980 ranked lower."""
    order = [(hit(CCF), 0.80), (hit(LFT), 0.70), (hit(JAL), 0.66), (hit(LOW), 0.40)]
    assert ids(local_first(order, 0.58)) == [JAL, CCF, LFT, LOW]


def test_only_units_that_clear_tau_are_lifted_and_nothing_is_dropped() -> None:
    order = [(hit(CCF), 0.80), (hit(LOW), 0.40)]
    assert ids(local_first(order, 0.58)) == [CCF, LOW]  # 0.40 < tau: not lifted
    assert sorted(ids(local_first(order, 0.1))) == sorted([CCF, LOW])


def test_federal_law_that_is_not_federal_matters_only_does_not_move() -> None:
    """The LFT and the CPEUM govern in every state: only CCF/CPF are federal-matters-only."""
    order = [(hit(LFT), 0.80), (hit(JAL), 0.70)]
    assert ids(local_first(order, 0.58)) == [LFT, JAL]


def test_it_is_on_by_default_since_its_measurement() -> None:
    assert Settings().retrieval_local_first is True
