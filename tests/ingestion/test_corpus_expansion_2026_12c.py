"""ADR-097: preparation rules, a Docling clean-up rule and a navigation fix added for Durango,
Quintana Roo, Colima, Campeche, Guerrero and Puebla."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from app.ingestion.normalizer_mx import normalize_text
from app.ingestion.normalizer_mx import parse as parse_mx
from app.ingestion.parser import clean_docling_text

ROOT = Path(__file__).resolve().parents[2]


def _script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "corpus" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _articles(text: str) -> list[str]:
    return [
        n.token
        for n in parse_mx(normalize_text(text))
        if n.node_type == "articulo" and not n.is_navigation
    ]


def test_an_article_holding_a_form_blank_is_an_article_not_an_index_entry() -> None:
    # the holographic-will article of several civil codes (CCF 1555, Colima 1451, ...)
    text = (
        "ART. 1450.- El depósito se hará personalmente.\n\n"
        "ART. 1451.- En el sobre cerrado que contenga el duplicado se pondrá la siguiente constancia: "
        '"Recibí el pliego cerrado que el señor .................... afirma contiene original de su '
        "testamento ológrafo, del cual, según afirmación del mismo señor, existe dentro de este sobre "
        'un duplicado". Se pondrá luego el lugar y la fecha en que se extiende la constancia, que será '
        "firmada por el encargado de la oficina.\n\n"
        "ART. 1452.- Cuando el testador no pueda ocurrir personalmente.\n"
    )
    assert _articles(text) == ["ART1450", "ART1451", "ART1452"]


def test_a_short_index_entry_is_still_navigation() -> None:
    text = (
        "ÍNDICE\n\nArtículo 1 ........................ 3\n\nArtículo 2 ........................ 4\n\n"
        "Artículo 1.- Texto del primero.\n\nArtículo 2.- Texto del segundo.\n"
    )
    assert _articles(text) == ["ART1", "ART2"]


def test_a_list_marker_or_quotation_mark_before_a_capital_heading_is_dropped() -> None:
    raw = (
        '- ART. 136.- La ley.\n\n"ART. 35.- El decreto.\n\n- Artículo de prensa, sin encabezado.\n'
    )
    out = clean_docling_text(raw)
    assert "ART. 136.- La ley." in out.splitlines()
    assert "ART. 35.- El decreto." in out.splitlines()
    assert "- Artículo de prensa, sin encabezado." in out.splitlines()


def test_decree_notes_split_in_both_spellings() -> None:
    prep = _script("prep_mx_state_text")
    out, n = prep.decree_notes(
        [
            "(REFORMADO, P.O. No. 46, 09 DE JUNIO DE 2023)DECRETO 471 ARTÍCULO 213. El Órgano.",
            "(ADICIONADO, P.O. 12 DE MARZO DE 2024) DECRETO 686 Artículo 187. De la divulgación.",
            "Artículo 188. Sin nota.",
        ]
    )
    assert out == [
        "(REFORMADO, P.O. No. 46, 09 DE JUNIO DE 2023)DECRETO 471",
        "ARTÍCULO 213. El Órgano.",
        "(ADICIONADO, P.O. 12 DE MARZO DE 2024) DECRETO 686",
        "Artículo 187. De la divulgación.",
        "Artículo 188. Sin nota.",
    ]
    assert n == 2


def test_plural_headings_become_singular_only_before_a_number_and_its_dash() -> None:
    prep = _script("prep_mx_state_text")
    out, n = prep.plural_headings(
        ["Artículos 129.- Derogado.", "Artículos 130 y 131 se refieren a otra cosa."]
    )
    assert out == ["Artículo 129.- Derogado.", "Artículos 130 y 131 se refieren a otra cosa."]
    assert n == 1


def test_dotted_index_is_dropped_up_to_the_first_article() -> None:
    prep = _script("prep_mx_state_text")
    lines = [
        "CONSTITUCIÓN",
        "ÍNDICE",
        "TÍTULO PRIMERO ........................ 1",
        "Capítulo I ..........",
        "TÍTULO PRIMERO",
        "Artículo 1o.- El Estado es libre.",
    ]
    out, n = prep.dotted_index(lines)
    assert out == ["CONSTITUCIÓN", "TÍTULO PRIMERO", "Artículo 1o.- El Estado es libre."]
    assert n == 3


def test_page_headers_keep_the_first_and_drop_the_repeats() -> None:
    prep = _script("prep_mx_state_text")
    header = "FECHA DE ULTIMA REFORMA: DEC. 296 P.O. 100 DEL 14 DE DICIEMBRE DE 2025."
    lines = [header, "ARTÍCULO 1. Texto."] + [header, "Texto."] * 25
    out, n = prep.page_headers(lines)
    assert out.count(header) == 1
    assert n == 25
    # a line repeated fewer times than a page header is never dropped
    few = [header, "x", header]
    assert prep.page_headers(few) == (few, 0)


def test_ojp_front_drops_the_reform_table_and_index_and_footnote_marks() -> None:
    prep = _script("prep_mx_state_text")
    lines = [
        "Orden Jurídico Poblano",
        "Código Penal del Estado Libre y Soberano de Puebla",
        "REFORMAS",
        "23/feb/2024",
        "ÚNICO.- Se reforman el artículo 12 y el artículo 19.",
        "CONTENIDO",
        "Artículo 1 ............................ 3",
        "TÍTULO PRIMERO ........................ 3",
        "TÍTULO PRIMERO",
        "Artículo 1",
        "Este Código se aplica en el Estado.",
        "Artículo 34 7",
        "Texto del 34.",
        "Artículo 3532",
        "Texto del 35.",
        "32 Artículo reformado el 14/sep/1998.",
    ]
    out, _ = prep.ojp_front(lines)
    assert out == [
        "Orden Jurídico Poblano",
        "Código Penal del Estado Libre y Soberano de Puebla",
        "TÍTULO PRIMERO",
        "Artículo 1",
        "Este Código se aplica en el Estado.",
        "Artículo 34",
        "Texto del 34.",
        "Artículo 35",
        "Texto del 35.",
        "32 Artículo reformado el 14/sep/1998.",
    ]
    # a file without the table is returned as it is
    assert prep.ojp_front(["Artículo 1", "Texto."]) == (["Artículo 1", "Texto."], 0)
