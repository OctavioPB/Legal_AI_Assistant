"""ADR-092: the Ley General del Sistema de Medios de Impugnación en Materia Electoral prints its article
headings alone on their line ("Artículo 1", no ".-"); before the rule it parsed to zero articles."""

from __future__ import annotations

from app.ingestion.chunker import Chunker
from app.ingestion.model import DocMeta
from app.ingestion.normalizer_mx import normalize_text, parse
from app.ingestion.tokens import ApproxCounter

LGSMIME = (
    "LIBRO PRIMERO\nDel Sistema de Medios de Impugnación\n\n"
    "Artículo 1\n\n"
    "1. La presente ley es de orden público, de observancia general en toda la República.\n\n"
    "Artículo 8\n\n"
    "1. Los medios de impugnación previstos en esta ley deberán presentarse dentro de los cuatro días "
    "contados a partir del día siguiente a aquél en que se tenga conocimiento del acto.\n\n"
    "Artículo reformado DOF 01-07-2008\n\n"
    "Artículo 9\n\n"
    "1. Los medios de impugnación deberán presentarse por escrito ante la autoridad responsable.\n"
)


def _units(text: str) -> dict[str, str]:
    src = normalize_text(text)
    meta = DocMeta(country="MX", scope="FED", code="LGSMIME", title="x", version_label="2025.11")
    return {
        c.cite_id.split("-LGSMIME-")[1]: c.text
        for c in Chunker(ApproxCounter()).chunk(src, parse(src), meta)
    }


def test_a_bare_article_heading_opens_its_article() -> None:
    units = _units(LGSMIME)
    for art in ("ART1", "ART8", "ART9"):
        assert any(k.startswith(f"{art}-") or k.startswith(f"{art}") for k in units), sorted(units)
    art8 = next(v for k, v in units.items() if k.startswith("ART8"))
    assert "cuatro días" in art8
    assert "por escrito" not in art8, "art. 9 is its own article"


def test_a_note_or_a_cross_reference_is_not_a_heading() -> None:
    nodes = parse(normalize_text(LGSMIME))
    labels = [n.label for n in nodes if n.node_type == "articulo"]
    assert labels == ["Artículo 1", "Artículo 8", "Artículo 9"], labels
    # a reference with words after the number stays prose inside its article
    text = "Artículo 3\n\nConforme al artículo 8 de esta ley.\nArtículo 4 de la ley citada.\n"
    assert [n.label for n in parse(normalize_text(text)) if n.node_type == "articulo"] == [
        "Artículo 3"
    ]
