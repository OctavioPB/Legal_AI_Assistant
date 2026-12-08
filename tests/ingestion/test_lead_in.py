"""ADR-104: a list item is embedded with the sentence that introduces it (rag.md, "lead-ins travel
with what they introduce"); its stored text is still the exact slice of the source."""

from __future__ import annotations

from app.ingestion.chunker import LEADIN_MAX_CHARS, Chunker, lead_in
from app.ingestion.model import DocMeta
from app.ingestion.normalizer_mx import normalize_text, parse
from app.ingestion.tokens import ApproxCounter

META = DocMeta(
    country="MX", scope="FED", code="LAMP", title="Ley de Amparo", version_label="2026.01"
)
FILL = " ".join(["considerando"] * 60)
SRC = f"""Artículo 107.- El amparo indirecto procede:

I. Contra normas generales que por su sola entrada en vigor causen perjuicio al quejoso {FILL};

II. Contra actos u omisiones que provengan de autoridades distintas de los tribunales {FILL};

Artículo 108.- La demanda de amparo indirecto deberá formularse por escrito. {FILL}. Se expresará
el nombre del quejoso. {FILL}
"""


def chunks() -> dict[str, object]:
    src = normalize_text(SRC)
    return {c.cite_id: c for c in Chunker(ApproxCounter()).chunk(src, parse(src), META)}


def test_an_item_is_embedded_with_its_articles_lead_in_and_its_text_is_untouched() -> None:
    cs = chunks()
    frac = cs["MX-FED-LAMP-ART107-FRACI-v2026.01"]
    assert frac.text.startswith("I. Contra normas generales")  # type: ignore[attr-defined]
    lines = frac.embedded_text.split("\n")  # type: ignore[attr-defined]
    assert lines[1] == "Artículo 107.- El amparo indirecto procede:"
    assert lines[2].startswith("I. Contra normas generales")


def test_the_caput_and_an_article_without_a_list_are_not_glued() -> None:
    cs = chunks()
    caput = cs["MX-FED-LAMP-ART107-CAPUT-v2026.01"]
    assert caput.embedded_text.count("El amparo indirecto procede:") == 1  # type: ignore[attr-defined]
    art = cs["MX-FED-LAMP-ART108-v2026.01"]
    assert art.embedded_text.split("\n", 1)[1] == art.text  # type: ignore[attr-defined]


def test_lead_in_keeps_the_last_sentence_and_a_bounded_length() -> None:
    assert lead_in("Primera oración. Son causas de rescisión:") == "Son causas de rescisión:"
    assert lead_in("No termina en dos puntos.") == ""
    long = "Se entiende por " + "palabra " * 200 + "lo siguiente:"
    got = lead_in(long)
    assert len(got) <= LEADIN_MAX_CHARS and got.endswith("lo siguiente:")
    assert not got.startswith(" ")
