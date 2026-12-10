"""ADR-076: the five federal laws approved from the official index are named by the citation grammar,
so explicit references resolve (ADR-022) and the brief verifier finds them (ADR-019)."""

from __future__ import annotations

from pathlib import Path

from tests.corpus.test_verify_extract import refs


def test_the_approved_federal_laws_resolve_to_their_cite_id_stems() -> None:
    assert refs("artículo 75 del Código de Comercio") == [("named", "MX-FED-CCOM-ART75")]
    assert refs("artículo 1 de la Ley General de Sociedades Mercantiles") == [
        ("named", "MX-FED-LGSM-ART1")
    ]
    assert refs("artículo 170 de la Ley General de Títulos y Operaciones de Crédito") == [
        ("named", "MX-FED-LGTOC-ART170")
    ]
    assert refs("artículo 19 del Código Nacional de Procedimientos Penales") == [
        ("named", "MX-FED-CNPP-ART19")
    ]
    assert refs("artículo 1 del Código Nacional de Procedimientos Civiles y Familiares") == [
        ("named", "MX-FED-CNPCF-ART1")
    ]


def test_their_abbreviations_are_whole_words_only() -> None:
    assert refs("art. 19 del CNPP") == [("named", "MX-FED-CNPP-ART19")]
    assert refs("art. 75 CCom") == [("named", "MX-FED-CCOM-ART75")]


def test_the_name_catalog_holds_no_control_characters() -> None:
    """A shell heredoc once turned `\\b` into a backspace byte in this file (2026-11-29)."""
    src = (Path(__file__).resolve().parents[2] / "app" / "corpus" / "verify.py").read_bytes()
    assert b"\x08" not in src
