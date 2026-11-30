"""ADR-078: a case that raised is not a result; the run says so and exits non-zero."""

from __future__ import annotations

from evals.golden import CaseResult
from evals.run import errored


def _r(cid: str, error: str | None = None) -> CaseResult:
    return CaseResult(id=cid, category="statutory_lookup", gating=True, expected="answer",
                      has_gold=True, hits=(), gold_rank=None, leaked=(), distractors_in_top=(),
                      gate_refused=False, error=error)  # fmt: skip


def test_errored_lists_only_cases_that_raised() -> None:
    """gd2-006 in golden-20261129T232004Z: a socket error on the embedding call, empty hits."""
    results = [_r("a"), _r("gd2-006", "ValueError: embedding request rejected (400)"), _r("b")]
    assert errored(results) == ["gd2-006"]
    assert errored([_r("a"), _r("b")]) == []
