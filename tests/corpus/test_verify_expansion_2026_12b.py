"""ADR-096: the citation grammar names the laws of Coahuila, Sinaloa, Chiapas, Sonora, Tamaulipas,
Tijuana and León, and reads Washington, Illinois and New Mexico citations."""

from __future__ import annotations

from pathlib import Path

from app.corpus.verify import extract, stem


def _one(text: str) -> tuple[str | None, str | None]:
    refs = extract(text)
    assert len(refs) == 1, (text, refs)
    return refs[0].official_id, stem(refs[0])


def test_state_codes_are_named_with_their_state() -> None:
    assert _one("artículo 1916 del Código Civil para el Estado de Coahuila de Zaragoza")[0] == (
        "CC_COAH"
    )
    assert _one("artículo 20 del Código Penal para el Estado de Sinaloa")[0] == "CP_SIN"
    assert _one("artículo 3 de la Ley para el Desarrollo Familiar del Estado de Tamaulipas")[0] == (
        "CFAM_TAMPS"
    )
    assert _one("artículo 5 del Código de Procedimientos Familiares del Estado de Sinaloa")[0] == (
        "CPF_SIN"
    )


def test_municipal_regulations_are_named_with_their_municipality() -> None:
    assert _one("artículo 10 del Reglamento de Justicia Cívica para el Municipio de León")[0] == (
        "RJUST_LEON"
    )
    assert _one("artículo 3 del Bando de la Policía y Gobierno para el Municipio de Tijuana")[
        0
    ] == ("BANDO_TIJ")


def test_washington_illinois_and_new_mexico_citations_resolve_to_their_document() -> None:
    assert _one("Under RCW 9A.32.030(1)(a), murder") == (
        "WA_CRIMES",
        "US-WA-RCW-SEC9AP32P030-SUB1",
    )
    assert _one("RCW 26.09.080 governs the division") == ("WA_FAMILY", "US-WA-RCW-SEC26P09P080")
    assert _one("see 720 ILCS 5/9-1(a)(1)") == ("IL_CRIMES", "US-IL-CRIM-SEC91-SUBA-SUB1")
    assert _one("750 ILCS 5/503") == ("IL_MARRIAGE", "US-IL-MARR-SEC503")
    assert _one("NMSA 1978, § 30-2-1(A)") == ("NM_CRIMES", "US-NM-NMSA-SEC30H2H1")
    assert _one("Section 40-4-7 NMSA 1978") == ("NM_DOMESTIC", "US-NM-NMSA-SEC40H4H7")
    assert _one("Wash. Const. art. I, § 7") == ("WA_CONST", "US-WA-CONST-ARTISEC7")
    assert _one("N.M. Const. art. II, § 10") == ("NM_CONST", "US-NM-CONST-ARTIISEC10")
    assert _one("What does article I, section 7 of the Washington Constitution protect?") == (
        "WA_CONST",
        "US-WA-CONST-ARTISEC7",
    )
    assert _one("A.R.S. § 25-211(A)") == ("AZ_FAMILY", "US-AZ-ARS-SEC25211")


def test_a_section_of_a_title_or_act_that_is_not_loaded_is_not_pinned_to_another_law() -> None:
    assert extract("RCW 11.04.015") == []
    assert extract("625 ILCS 5/11-501") == []


def test_the_grammar_files_hold_no_backspace_byte() -> None:
    root = Path(__file__).resolve().parents[2]
    for f in ("app/corpus/verify.py", "app/corpus/verify_ext.py"):
        assert "\b" not in (root / f).read_text(encoding="utf-8"), f
