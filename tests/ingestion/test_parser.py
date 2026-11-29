from __future__ import annotations

from app.ingestion.chunker import Chunker
from app.ingestion.model import DocMeta
from app.ingestion.normalizer_mx import normalize_text, parse
from app.ingestion.parser import clean_docling_text
from app.ingestion.tokens import ApproxCounter

DOCLING_SAMPLE = """TÍTULO PRIMERO DISPOSICIONES GENERALES

Artículo 1. El presente Reglamento es de orden público:

- I. Proteger bienes jurídicos:
- a) El bienestar colectivo;
- b) La seguridad de la comunidad;
- II. Establecer mecanismos alternativos.

12

- Una viñeta que no es fracción.
"""


def test_docling_bullets_become_fracciones_and_incisos() -> None:
    cleaned = clean_docling_text(DOCLING_SAMPLE)
    assert "\nI. Proteger" in cleaned and "\na) El bienestar" in cleaned
    assert "- Una viñeta que no es fracción." in cleaned  # real bullets are left alone
    assert "\n12\n" not in cleaned  # isolated page number removed
    src = normalize_text(cleaned)
    nodes = parse(src)
    assert [n.node_type for n in nodes][:5] == [
        "titulo",
        "articulo",
        "fraccion",
        "inciso",
        "inciso",
    ]
    meta = DocMeta(country="MX", scope="NL", code="RJC", title="R", version_label="1")
    assert Chunker(ApproxCounter()).chunk(src, nodes, meta)


HEADER = "CÁMARA DE DIPUTADOS DEL H. CONGRESO DE LA UNIÓN Secretaría General Última Reforma DOF 14-05-2026"
TABLES = f"""Artículo 610.- Texto vigente del artículo.
| I.            | Se deroga.    | Fracción derogada DOF 01-05-2019 |
|---------------|---------------|----------------------------------|
| Artículo 611.- Se deroga. | Artículo 611.- Se deroga. | Artículo derogado DOF 01-05-2019 |
{HEADER}
| Artículo 617.- Se deroga.   | Artículo reformado DOF 30-11-2012. Derogado DOF 01-05-2019 |
Artículo 618.- Texto vigente nuevamente.
"""


def test_tables_become_statute_lines_and_headers_are_dropped() -> None:
    from app.ingestion.parser import clean_docling_text_with_report

    page_noise = "\n".join([HEADER] * 12)  # a header that repeats on every page
    cleaned, removed = clean_docling_text_with_report(TABLES + page_noise)
    assert removed == [HEADER] and HEADER not in cleaned
    lines = cleaned.split("\n")
    assert "I. Se deroga." in lines  # bare marker joined with its text
    assert lines.count("Artículo 611.- Se deroga.") == 1  # duplicated cell collapsed
    assert not any(ln.startswith("|") for ln in lines)


def test_derogated_articles_from_tables_are_typed_and_not_current() -> None:
    from app.ingestion.parser import clean_docling_text

    src = normalize_text(clean_docling_text(TABLES))
    nodes = parse(src)
    by = {n.label: n for n in nodes}
    assert by["Artículo 611"].is_current is False and by["Artículo 617"].is_current is False
    assert by["Artículo 610"].is_current is True and by["Artículo 618"].is_current is True
    assert by["Fracción I"].is_current is False


def test_a_sentence_that_mentions_deroga_is_not_a_derogation() -> None:
    src = normalize_text(
        "Artículo 5.- Es la norma que se deroga por el decreto siguiente en vigor."
    )
    assert parse(src)[0].is_current is True


def test_repeated_annotations_and_list_items_are_content_not_headers() -> None:
    from app.ingestion.parser import clean_docling_text_with_report

    note = "(REFORMADA, P.O. 08 DE ENERO DE 2018)"
    item = "- Personas trabajadoras expuestas a agentes causales de la cédula correspondiente"
    raw = "\n".join(f"Artículo {i}.- Texto.\n{note}\n{item}" for i in range(1, 15))
    cleaned, removed = clean_docling_text_with_report(raw)
    assert removed == [] and cleaned.count(note) == 14 and cleaned.count(item) == 14


def test_articles_glued_in_one_paragraph_are_split_before_each_heading() -> None:
    """Baja California's Civil Code: Docling joins several articles into one paragraph."""
    raw = (
        "ARTICULO 1.- Las disposiciones de este Codigo regiran en el Estado. ARTICULO 2.- La "
        "capacidad juridica es igual. ARTICULO 3.- Derogado; Articulo Derogado ARTICULO 36 Bis.- "
        "Los Oficiales deberan implementar el sistema que prevé el artículo 2 de este Codigo.\n"
        "(REFORMADO, P.O. 05 DE DICIEMBRE DE 2014) ARTICULO 461.- La Tutela es testamentaria.\n"
    )
    text = clean_docling_text(raw)
    assert [ln.split(".-")[0] for ln in text.splitlines() if ln.startswith("ARTICULO")] == [
        "ARTICULO 1", "ARTICULO 2", "ARTICULO 3", "ARTICULO 36 Bis", "ARTICULO 461",
    ]  # fmt: skip
    # a cross-reference ("el artículo 2 de este Codigo") is never a heading
    assert "prevé el artículo 2 de este Codigo." in text
    arts = [n.label for n in parse(normalize_text(text)) if n.node_type == "articulo"]
    assert len(arts) == 5


def test_a_printed_reform_history_is_one_hidden_unit_not_duplicate_articles() -> None:
    """Baja California's Civil Code ends with one line per touched article, after the code."""
    text = (
        "ARTICULO 2911.- El registro es público.\n\n"
        "EL GOBERNADOR CONSTITUCIONAL DEL ESTADO. (RÚBRICA)\n\n"
        "ARTÍCULO 3.- Fue derogado por Decreto No. 91, publicado en el Periódico Oficial No. 47,\n"
        "de fecha 1º. de noviembre de 2002;\n"
        "ARTÍCULO 134 TER.- Fue adicionado por Decreto No. 442, publicado en el Periódico Oficial.\n"
        "ARTICULO 2879.- Fue reformado mediante Decreto No. 205, publicado en el Periódico Oficial.\n"
    )
    nodes = parse(normalize_text(text))
    arts = [n.label for n in nodes if n.node_type == "articulo"]
    assert len(arts) == 1  # only art. 2911: a history line never opens an article
    [hist] = [n for n in nodes if n.label == "Historial de reformas"]
    assert hist.is_navigation  # stored, never searched
    assert "2879.- Fue reformado" in text[hist.start : hist.end]
