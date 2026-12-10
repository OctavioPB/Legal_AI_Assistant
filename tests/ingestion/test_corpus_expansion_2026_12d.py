"""ADR-098: Docling clean-up rules, a page-header rule and a reform-date form added for Tabasco,
Hidalgo and Tlaxcala; the citation grammar names their laws."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from pathlib import Path

from app.corpus.verify import extract
from app.ingestion.corpus import BY_KEY
from app.ingestion.normalizer_mx import normalize_text
from app.ingestion.normalizer_mx import parse as parse_mx
from app.ingestion.parser import clean_docling_text
from app.ingestion.watch import published_on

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


def test_hidalgos_not_sign_and_list_marker_around_a_heading_are_dropped() -> None:
    raw = (
        "Artículo 3039.- El registro.\n\n"
        "- ¬Artículo 3040.-¬ (DEROGADO, P.O. ALCANCE DOS 22 DE DICIEMBRE DE 2014).\n"
        "- ¬Artículo 3041.-¬ (DEROGADO, P.O. ALCANCE DOS 22 DE DICIEMBRE DE 2014).\n\n"
        "¬CAPITULO I¬\n\nArtículo 3042.- El texto.\n"
    )
    out = clean_docling_text(raw)
    assert "¬" not in out
    assert "\nArtículo 3040.- (DEROGADO" in out
    assert _articles(out) == ["ART3039", "ART3040", "ART3041", "ART3042"]


def test_a_stray_period_after_the_word_articulo_is_removed_at_line_start_only() -> None:
    raw = (
        "Artículo 102.- Divorcio es la disolución.\n\n"
        "Artículo.- 103.- Podrá solicitarse por uno o ambos cónyuges.\n\n"
        "Artículo.-120.- Cuando se trate de citar a peritos.\n\n"
        "Artículo. 179. Las penas serán de uno a cinco años.\n\n"
        "Lo dispuesto en el Artículo. 5 no aplica.\n"
    )
    out = clean_docling_text(raw)
    assert "\nArtículo 103.- Podrá" in out
    assert "\nArtículo 120.- Cuando" in out
    assert "\nArtículo 179. Las penas" in out
    assert "en el Artículo. 5 no aplica" in out  # mid-line: a reference, untouched
    assert _articles(out)[:4] == ["ART102", "ART103", "ART120", "ART179"]


def test_a_dash_glued_to_a_capital_heading_is_dropped() -> None:
    out = clean_docling_text("ARTÍCULO 219.- Reconvención.\n\n-ARTÍCULO 220.- Incompetencia.\n")
    assert "\nARTÍCULO 220.- Incompetencia." in out
    assert "-ARTÍCULO" not in out


def test_tabascos_reform_date_is_the_publication_not_the_decree() -> None:
    assert published_on(
        "Ultima reforma mediante Decreto 287 publicado en el Periódico Oficial del Estado número "
        '8764 Suplemento "M", de fecha 2 de septiembre de 2026, mediante el cual se adiciona ...'
    ) == date(2026, 9, 2)
    assert published_on(
        "Ultima reforma mediante Decreto 123 de fecha 10 de octubre de 2019, publicado en el "
        'Periódico Oficial del Estado número 8046 Spto "H" de fecha 16 de octubre de 2019, ...'
    ) == date(2019, 10, 16)
    assert published_on(
        "Última reforma mediante Decreto 283, publicado en el Periódico Oficial del Estado número "
        '8762 Suplemento "L" de fecha 26 de agosto de 2026, mediante ...'
    ) == date(2026, 8, 26)


def test_hidalgo_and_tlaxcala_dates_need_no_new_form() -> None:
    assert published_on(
        "CÓDIGO CIVIL PARA EL ESTADO DE HIDALGO.\n\nÚLTIMA REFORMA PUBLICADA EN ALCANCE TRES DEL "
        "PERIÓDICO OFICIAL: 22 DE AGOSTO DE 2025.\n"
    ) == date(2025, 8, 22)
    assert published_on(
        "ÚLTIMA REFORMA PUBLICADA EN EL PERIÓDICO OFICIAL: NO. EXTRAORDINARIO, EL 18 DE JUNIO DEL "
        "2024.\n"
    ) == date(2024, 6, 18)


def test_tabascos_electoral_header_is_kept_once() -> None:
    prep = _script("prep_mx_state_text")
    head = "Ley Electoral y de Partidos Politicos del Estado de Tabasco."
    lines = [head, "Artículo 1"] + [f"texto {i}\n{head}" for i in range(25)]
    lines = "\n".join(lines).split("\n")
    out, dropped = prep.page_headers(lines)
    assert out.count(head) == 1 and out[0] == head
    assert dropped == 25


def test_every_new_law_is_named_by_its_own_title() -> None:
    keys = [k for k in BY_KEY if k.endswith(("_TAB", "_HGO", "_TLAX"))]
    assert len(keys) == 23
    for key in keys:
        assert [r.official_id for r in extract("artículo 10 del " + BY_KEY[key].title)] == [key], (
            key
        )
    assert [
        r.official_id
        for r in extract("artículo 5 de la Constitución Política del Estado de Tlaxcala")
    ] == ["CONST_TLAX"]
    assert [
        r.official_id for r in extract("artículo 9 de la Ley Electoral del Estado de Tabasco")
    ] == ["CE_TAB"]
