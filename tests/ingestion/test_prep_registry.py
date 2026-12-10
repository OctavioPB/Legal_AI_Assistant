"""ADR-111: a source's declared preparation is a closed list the watcher can apply."""

from __future__ import annotations

from app.ingestion import prep_mx
from app.ingestion.corpus import CORPUS


def test_every_declared_rule_exists_and_a_prepared_source_is_watched_by_url() -> None:
    declared = [d for d in CORPUS if d.prep]
    assert len(declared) >= 23  # Durango, Nayarit and Morelos
    for d in declared:
        assert set(d.prep) <= set(prep_mx.RULES), d.key
        assert d.source_url and not d.inbox_only, d.key


def test_apply_runs_the_rules_in_order_like_the_command_line() -> None:
    text = "ARTCULO 3º.- Texto.\nOtra línea\n"
    assert prep_mx.apply(("slp",), text).startswith("ARTÍCULO 3")
    assert prep_mx.apply((), text) == text
