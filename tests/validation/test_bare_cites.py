"""ADR-075: a bracket holding only whole cite_ids, the `cite:` marker omitted, is a citation."""

from __future__ import annotations

from app.validation.types import ValidationConfig
from app.validation.validator import canonical_answer, normalize_bare_cites, validate
from tests.validation.test_validator import ART47, ART51, RS

ANSWER = f"La rescisión procede por más de tres faltas en treinta días [{ART47}; {ART51}]."


def test_a_bracket_of_whole_ids_becomes_a_citation() -> None:
    text, n = normalize_bare_cites(ANSWER)
    assert n == 1 and f"[cite: {ART47}; {ART51}]" in text
    assert normalize_bare_cites(f"Texto [{ART47}].")[0] == f"Texto [cite: {ART47}]."
    assert (
        normalize_bare_cites(f"Texto [{ART47} {ART51}].")[0] == f"Texto [cite: {ART47}; {ART51}]."
    )


def test_anything_else_in_brackets_is_left_as_text() -> None:
    for kept in (
        "[análisis propio] Esto es razonamiento.",
        "[razonamiento estratégico] Táctica.",
        f"[cite: {ART47}] ya canónica",
        f"[art. 47 y {ART47}] mezcla de palabras e id",
        "[MX-FED-LFT-ART47] id incompleto, sin versión",
        "[EJEMPLO-NO-CITAR] un id de ejemplo del prompt",
        "[1] una nota numerada",
    ):
        assert normalize_bare_cites(kept) == (kept, 0), kept


def test_the_normalized_citation_is_validated_like_any_other() -> None:
    assert validate(ANSWER, RS, workflow="dossier_builder").grounded
    off = validate(
        ANSWER, RS, workflow="dossier_builder", config=ValidationConfig(bare_cites=False)
    )
    assert not off.grounded  # before ADR-075: no citation seen at all
    stranger = "MX-FED-CPF-ART1-v2026.11"  # well formed but NOT in this query's retrieved set
    bad = validate(
        f"La regla aplica al caso concreto de esta consulta [{stranger}].",
        RS,
        workflow="dossier_builder",
    )
    assert not bad.grounded and stranger in bad.invalid


def test_the_delivered_text_is_canonical_so_the_page_renders_its_chips() -> None:
    text, gaps = canonical_answer(ANSWER)
    assert gaps == 0 and "[cite: " in text and f"[{ART47};" not in text
