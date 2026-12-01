"""ADR-087: divisions and articles that Docling glued on one line, taken from the stored Nuevo León,
Baja California and Jalisco civil codes."""

from __future__ import annotations

from app.ingestion.chunker import Chunker
from app.ingestion.model import DocMeta
from app.ingestion.normalizer_mx import normalize_text, parse
from app.ingestion.parser import split_glued_divisions
from app.ingestion.tokens import ApproxCounter

NL = (
    "CAPITULO XVI DEL ESTADO DE INTERDICCION Art. 635.- Son nulos todos los actos de administración "
    "ejecutados por los incapacitados.\n"
    "Art. 640.- Tampoco pueden alegarla los menores que lo eran. TITULO DECIMO DE LA EMANCIPACIÓN Y DE "
    "LA MAYOR EDAD CAPITULO I DE LA EMANCIPACION Art. 641.- DEROGADO. P.O. 08 DE ENERO DE 2018.\n"
    "Art. 642.- (DEROGADO, P.O. 10 DE JUNIO DE 1970) (REFORMADO, P.O. 10 DE JUNIO DE 1970) Art. 643.- "
    "El emancipado tiene la libre administración de sus bienes."
)


def test_nuevo_leon_s_three_glued_forms_are_split() -> None:
    assert split_glued_divisions(NL).split("\n") == [
        "CAPITULO XVI DEL ESTADO DE INTERDICCION",
        "Art. 635.- Son nulos todos los actos de administración ejecutados por los incapacitados.",
        "Art. 640.- Tampoco pueden alegarla los menores que lo eran.",
        "TITULO DECIMO DE LA EMANCIPACIÓN Y DE LA MAYOR EDAD",
        "CAPITULO I DE LA EMANCIPACION",
        "Art. 641.- DEROGADO. P.O. 08 DE ENERO DE 2018.",
        "Art. 642.- (DEROGADO, P.O. 10 DE JUNIO DE 1970) (REFORMADO, P.O. 10 DE JUNIO DE 1970)",
        "Art. 643.- El emancipado tiene la libre administración de sus bienes.",
    ]


def test_the_split_text_gives_each_article_its_unit_under_its_own_chapter() -> None:
    text = "LIBRO PRIMERO DE LAS PERSONAS\nTITULO NOVENO DE LA TUTELA\n" + split_glued_divisions(NL)
    src = normalize_text(text)
    meta = DocMeta(country="MX", scope="NL", code="CCNL", title="x", version_label="2026.11")
    units = {
        c.cite_id.split("-CCNL-")[1]: c
        for c in Chunker(ApproxCounter()).chunk(src, parse(src), meta)
    }
    for art in ("ART635", "ART640", "ART641", "ART643"):
        assert f"{art}-v2026.11" in units, sorted(units)
    assert "CAPITULO XVI DEL ESTADO DE INTERDICCION" in units["ART635-v2026.11"].breadcrumb
    assert "CAPITULO I DE LA EMANCIPACION" in units["ART643-v2026.11"].breadcrumb
    assert "TITULO" not in units["ART640-v2026.11"].text, (
        "art. 640 no longer carries the next title"
    )


def test_baja_california_and_jalisco_divisions_glued_to_each_other_are_split() -> None:
    assert split_glued_divisions("TÍTULO DÉCIMO DE LA MAYORÍA DE EDAD CAPÍTULO ÚNICO").split(
        "\n"
    ) == [
        "TÍTULO DÉCIMO DE LA MAYORÍA DE EDAD",
        "CAPÍTULO ÚNICO",
    ]
    assert split_glued_divisions("los mayores de edad. TÍTULO SEPTIMO").split("\n") == [
        "los mayores de edad.",
        "TÍTULO SEPTIMO",
    ]


def test_prose_notes_and_cross_references_are_left_alone() -> None:
    for line in (
        "conforme a lo dispuesto en el Título Décimo de este Código.",  # mixed case: prose
        "(REFORMADO, P.O. 10 DE JUNIO DE 1970) Art. 2o.- La capacidad jurídica es igual.",
        "Art. 639.- Los menores no pueden alegar la nulidad de los artículos 635 y 636.",
        "Art. 5.- Se estará a lo previsto (en su caso) en el artículo 6.",  # ")" then no heading
        "CAPITULO III DE LOS CONTRATOS EN GENERAL",  # a division alone
    ):
        assert split_glued_divisions(line) == line, line
