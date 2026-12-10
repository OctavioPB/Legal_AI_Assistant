"""ADR-108: the United States Code keeps a repealed or transferred subdivision as a bracketed line. It was
text of the previous unit (shown as law in force), and the subdivisions after it hung from the wrong
parent (26 U.S.C. § 416(i)(1) "Key employee" sat under (g) as a duplicate "(1)")."""

from __future__ import annotations

from app.ingestion.normalizer_us import normalize_us_text, parse


def _units(text: str) -> dict[str, bool]:
    return {str(n.path): n.is_current for n in parse(normalize_us_text(text))}


def test_a_bracketed_repealed_subdivision_is_its_own_unit_not_in_force() -> None:
    units = _units(
        "§ 416. Special rules for top-heavy plans\n"
        "(g) Top-heavy plan defined For purposes of this section.\n"
        "(1) In general The term means a plan.\n"
        "[(h) Repealed. Pub. L. 104–188, title I, § 1431(c)(1)(E), Aug. 20, 1996, 110 Stat. 1803]\n"
        "(i) Definitions For purposes of this section\n"
        "(1) Key employee The term “key employee” means an employee.\n"
        "[(b)\n    Transferred]\n"
        "[(v)\n    , (w) Repealed. Pub. L. 103–322, title XI, § 110105(2), Sept. 13, 1994.]\n"
    )
    assert units["d.sec416.subh"] is False
    assert units["d.sec416.subi"] is True
    assert units["d.sec416.subi.sub1"] is True  # under (i), not a second "(1)" of (g)
    assert not any(p.endswith("_2") for p in units)
    assert units["d.sec416.subb"] is False  # "Transferred"
    assert units["d.sec416.subv"] is False  # "(v), (w) Repealed"


def test_a_form_blank_in_brackets_is_text() -> None:
    units = _units(
        "§ 1. Notice\n(a) The notice shall state:\n[one or more names of the parties]\n(b) Service.\n"
    )
    assert set(units) == {"d.sec1", "d.sec1.suba", "d.sec1.subb"}


def test_a_texas_article_is_divided_by_its_own_sections() -> None:
    units = _units(
        "Art. 11.071. PROCEDURE IN DEATH PENALTY CASE\n"
        "Sec. 1. APPLICATION TO DEATH PENALTY CASE. This article applies to a death penalty case.\n"
        "Sec. 2. Repealed by Acts 2023, 88th Leg., R.S., Ch. 933, eff. September 1, 2023.\n"
        "Sec. 3. (a) The applicant shall file the application.\n"
        "(b) The clerk shall forward it.\n"
        "Sec. 9. (a) The court shall hold a hearing.\n"
        "(b) The hearing shall be held within 30 days.\n"
        "Art. 11.08. APPLICANT CHARGED WITH FELONY. Text.\n"
    )
    assert units["d.art11p071.sec1"] is True
    assert units["d.art11p071.sec2"] is False
    assert {"d.art11p071.sec3.subb", "d.art11p071.sec9.subb"} <= set(units)  # no collision
    assert not any("_2" in p for p in units)
    assert "d.art11p08" in units


def test_sec_lines_outside_a_texas_article_are_unchanged() -> None:
    units = _units("§ 1. Definitions\n(a) In general.\nSec. 2. Text that is not a heading here.\n")
    assert set(units) == {"d.sec1", "d.sec1.suba"}
