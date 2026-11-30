"""ADR-076 / ADR-078: repealed articles of the Código de Comercio glued in one Docling paragraph."""

from __future__ import annotations

from app.ingestion.parser import clean_docling_text


def test_a_heading_after_a_dof_date_starts_its_own_line() -> None:
    """ADR-076: 109 repealed CCOM articles, each glued after the previous one's reform note."""
    raw = (
        "Artículo 340.- (Se deroga). Artículo derogado DOF 27-08-1932 "
        "Artículo 341.- (Se deroga). Artículo derogado DOF 27-08-1932"
    )
    assert clean_docling_text(raw).split("\n") == [
        "Artículo 340.- (Se deroga). Artículo derogado DOF 27-08-1932",
        "Artículo 341.- (Se deroga). Artículo derogado DOF 27-08-1932",
    ]


def test_a_heading_after_a_bare_repeal_starts_its_own_line() -> None:
    """ADR-078: the CCOM's "Artículo 1192.- Se deroga Artículo 1193.- Se deroga", no period."""
    raw = "Artículo 1192.- Se deroga Artículo 1193.- Se deroga"
    assert clean_docling_text(raw).split("\n") == [
        "Artículo 1192.- Se deroga",
        "Artículo 1193.- Se deroga",
    ]


def test_a_cross_reference_after_a_repeal_is_left_alone() -> None:
    """Without the heading's ".-" it is prose: "se deroga el artículo 5 de ..." stays one line."""
    raw = "Por este decreto se deroga Artículo 5 de la ley anterior, en lo conducente."
    assert clean_docling_text(raw) == raw
