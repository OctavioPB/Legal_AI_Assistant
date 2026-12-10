"""ADR-095: the citation grammar names the state, municipal and US laws loaded on 2026-12-01."""

from __future__ import annotations

from app.corpus.verify import extract, stem


def _stems(text: str) -> list[str | None]:
    return [stem(r) for r in extract(text) if r.official_id]


def test_mexican_state_laws_are_named_with_their_state() -> None:
    assert _stems("Conforme al artículo 2.345 del Código Civil del Estado de México.") == [
        "MX-MEX-CCMEX-ART2P345"
    ]
    assert _stems("El artículo 4 del Código Penal de Yucatán.") == ["MX-YUC-CPYUC-ART4"]
    assert _stems("El artículo 10 del Código Familiar del Estado de Zacatecas.") == [
        "MX-ZAC-CFAMZAC-ART10"
    ]
    assert _stems("El artículo 1 de la Constitución Política del Estado de Aguascalientes.") == [
        "MX-AGS-CONSTAGS-ART1"
    ]


def test_a_state_constitution_is_never_read_as_the_federal_one() -> None:
    refs = extract("El artículo 5 de la Constitución Política de Yucatán.")
    assert [r.official_id for r in refs] == ["CONST_YUC"]


def test_federal_laws_keep_their_names() -> None:
    assert _stems("El artículo 47 de la Ley Federal del Trabajo.") == ["MX-FED-LFT-ART47"]


def test_us_federal_code_rules_and_constitution() -> None:
    assert _stems(
        "Under 42 U.S.C. § 1983 and Fed. R. Civ. P. 56(a); U.S. Const. amend. XIV, § 1; "
        "U.S. Const. art. I, § 8; 26 U.S.C. § 61; Fed. R. Evid. 401."
    ) == [
        "US-FED-USC42-SEC1983", "US-FED-FRCP-RULE56-SUBA", "US-FED-CONST-AMENDXIVSEC1",
        "US-FED-CONST-ARTISEC8", "US-FED-IRC-SEC61", "US-FED-FRE-RULE401",
    ]  # fmt: skip


def test_state_codes_and_florida_chapters() -> None:
    assert _stems(
        "Cal. Penal Code § 187(a); Tex. Code Crim. Proc. art. 38.22; Tex. Const. art. I, § 8; "
        "Fla. Stat. § 61.075(1)(a); Fla. Stat. § 448.110"
    ) == [
        "US-CA-PEN-SEC187-SUBA", "US-TX-CR-ART38P22", "US-TX-CONST-ART1SEC8",
        "US-FL-FS-SEC61P075-SUB1", "US-FL-FS-SEC448P110",
    ]  # fmt: skip
    ids = [r.official_id for r in extract("Fla. Stat. § 61.075 and Fla. Stat. § 448.110")]
    assert ids == ["FL_FAMILY", "FL_LABOR"]
