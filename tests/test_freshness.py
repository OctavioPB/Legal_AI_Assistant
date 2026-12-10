"""Freshness report (ADR-111): the pure rules, no database."""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.ingestion.corpus import BY_KEY
from app.ingestion.freshness import Row, classify, mode_of, place_of, render, summarize

NOW = datetime(2026, 12, 9, tzinfo=UTC)


def _row(key: str, mode: str, status: str, **kw: object) -> Row:
    base: dict[str, object] = {
        "key": key,
        "title": key,
        "country": "MX",
        "place": "NL",
        "mode": mode,
        "status": status,
        "version": "2026.11",
        "valid_from": None,
        "loaded_days": 10,
        "checked_days": 1,
        "last_outcome": "unchanged",
        "detail": "",
    }
    base.update(kw)
    return Row(**base)  # type: ignore[arg-type]


def test_how_a_reform_reaches_each_kind_of_source() -> None:
    assert mode_of(BY_KEY["LFT"]) == "url"
    assert mode_of(BY_KEY["CC_GTO"]) == "listing"
    assert mode_of(BY_KEY["CC_BC"]) == "listing"
    assert mode_of(BY_KEY["CC_SLP"] if "CC_SLP" in BY_KEY else BY_KEY["CPC_NL"]) == "manual"
    assert place_of(BY_KEY["CC_GTO"]) == "GTO"
    assert place_of(BY_KEY["LFT"]) == "FED"


def test_an_automatic_source_must_be_looked_at_and_not_failing() -> None:
    kw = {"loaded": True, "stale_days": 3}
    assert classify("url", checked_days=1, last_outcome="unchanged", **kw) == "ok"  # type: ignore[arg-type]
    assert classify("url", checked_days=9, last_outcome="unchanged", **kw) == "stale"  # type: ignore[arg-type]
    assert classify("url", checked_days=1, last_outcome="blocked", **kw) == "failing"  # type: ignore[arg-type]
    assert classify("url", checked_days=None, last_outcome=None, **kw) == "never"  # type: ignore[arg-type]
    assert classify("manual", checked_days=None, last_outcome=None, **kw) == "manual"  # type: ignore[arg-type]
    assert (
        classify("url", loaded=False, checked_days=1, last_outcome="unchanged", stale_days=3)
        == "not_loaded"
    )


def test_the_report_counts_and_names_what_needs_a_person() -> None:
    rows = [
        _row("A", "url", "ok"),
        _row("B", "url", "failing", last_outcome="failed", detail="layout"),
        _row("C", "manual", "manual", loaded_days=400, valid_from=date(2025, 1, 1)),
        _row("D", "manual", "manual", loaded_days=5),
    ]
    assert summarize(rows)["MX-NL"] == {"laws": 4, "auto": 2, "manual": 2}
    out = render(rows, now=NOW, manual_days=180)
    assert "4 leyes" in out and "2 se siguen solas" in out
    assert "| B | failing | failed |" in out
    assert "| C | 2026.11 | 2025-01-01 | 400 |" in out
    assert "| D |" not in out  # loaded 5 days ago: not old
