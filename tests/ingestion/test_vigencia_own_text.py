"""ADR-102: a node is repealed by its OWN text, never by a note that follows its text.

Found while loading Mexico City (ADR-101): art. 1916 of its Civil Code (daño moral) was stored as
repealed because the line "(DEROGADO ÚLTIMO PÁRRAFO, G.O. ...)" sits inside it, and CPEUM art. 3
(education) because of "Párrafo tercero. Se deroga."; every fracción under them was hidden with
them. The other way round, an article whose whole text is "(DEROGADO, P.O. ...)" was searched as
law in force. In the United States any subsection that merely MENTIONED "repealed" was hidden.
"""

from __future__ import annotations

from datetime import date

from app.ingestion.normalizer_mx import normalize_text
from app.ingestion.normalizer_mx import parse as parse_mx
from app.ingestion.normalizer_us import normalize_us_text
from app.ingestion.normalizer_us import parse as parse_us


def _current(nodes: list, label: str) -> bool:
    return next(n for n in nodes if n.label == label).is_current


_MX = """ARTICULO 1915.- La reparación del daño debe consistir en el restablecimiento de la situación anterior.

ARTICULO 1916.- Por daño moral se entiende la afectación que una persona sufre en sus sentimientos.

(DEROGADO ÚLTIMO PÁRRAFO, G.O. 19 DE MAYO DE 2006)

ARTICULO 152.- (DEROGADO, G.O. 25 DE MAYO DE 2000)

(DEROGADO, G.O. 13 DE JUNIO DE 2016)

ARTICULO 153.- Son impedimentos para celebrar el matrimonio:

I. La falta de edad requerida por la ley;

II. (DEROGADA, G.O. 13 DE ENERO DE 2004)

Artículo 3o. Toda persona tiene derecho a la educación.

Párrafo tercero. Se deroga.

I. Garantizada por el artículo 24 la libertad de creencias, dicha educación será laica;

Artículo 611.-

Se deroga.
"""


def test_a_note_after_an_articles_text_does_not_repeal_it() -> None:
    nodes = parse_mx(normalize_text(_MX))
    assert _current(nodes, "Artículo 1916")
    assert _current(nodes, "Artículo 3")
    assert _current(nodes, "Fracción I")  # under art. 3: hidden with it before
    assert _current(nodes, "Artículo 153")


def test_an_article_or_fraccion_whose_text_is_the_repeal_note_is_repealed() -> None:
    nodes = parse_mx(normalize_text(_MX))
    assert not _current(nodes, "Artículo 152")  # searched as law in force before
    assert not _current(nodes, "Fracción II")
    assert not _current(nodes, "Artículo 611")  # the marker on the line after the heading


_US = """§ 1. Short title. This act may be cited as the Example Act. A law repealed by this act stays repealed.
§ 2. Repealed.
§ 5-45.1. (Repealed).
§ 3. Amending and repealing. The provisions of this act may be amended or repealed by another act.
§ 4. (a) This section shall remain in effect only until January 1, 2030, and as of that date is repealed.
(b) Repealed by Acts 2023, 88th Leg., Ch. 24, Sec. 7.
(c), (d) Repealed by Acts 1999, 76th Leg., ch. 574.
§ 129.057. USE OF MACHINE IN EARLY VOTING. A machine deployed for early voting may not be deployed on election day.
Repealed by Acts 2025, 89th Leg., R.S., Ch. 1184 (S.B. 2753), Sec. 31(10), eff. September 1, 2025.
§ 5.02. DEFINITIONS. In this chapter, "family violence" has the meaning assigned by the Family Code.
Repealed by Acts 2025, 89th Leg., R.S., Ch. 202 (H.B. 1610), Sec. 3.01, eff. April 1, 2027.
"""


def test_a_us_section_that_mentions_repeal_stays_in_force() -> None:
    nodes = parse_us(normalize_us_text(_US), today=date(2026, 12, 7))
    assert _current(nodes, "§ 1")
    assert _current(nodes, "§ 3")
    assert _current(nodes, "(a)")  # a sunset clause dated in the future


def test_a_us_node_whose_own_text_is_the_repeal_is_repealed() -> None:
    nodes = parse_us(normalize_us_text(_US), today=date(2026, 12, 7))
    assert not _current(nodes, "§ 2")
    assert not _current(nodes, "§ 5-45.1")
    assert not _current(nodes, "(b)")
    assert not _current(nodes, "(c)")


def test_a_texas_repeal_line_repeals_its_section_from_its_effective_date() -> None:
    before = parse_us(normalize_us_text(_US), today=date(2026, 12, 7))
    assert not _current(before, "§ 129.057")  # eff. September 1, 2025
    assert _current(before, "§ 5.02")  # eff. April 1, 2027: in force until then
    after = parse_us(normalize_us_text(_US), today=date(2027, 4, 1))
    assert not _current(after, "§ 5.02")
