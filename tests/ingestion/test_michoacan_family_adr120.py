"""ADR-120: the Código Familiar de Michoacán: the `michoacan` preparation and its name."""

from __future__ import annotations

from app.ingestion.prep_mx import RULES, michoacan

LINES = [
    "Artículo 955. Texto del penúltimo artículo.",
    "Artículos 956. Queda prohibido el castigo corporal.",
    "T R A N S I T O R I O S",
    "PRIMERO. El presente Código entrará en vigor ...",
    "[N. DE E. A CONTINUACIÓN SE TRANSCRIBEN LOS ARTÍCULOS TRANSITORIOS DE LOS DECRETOS DE REFORMA.]",
    "P.O. 8 DE ABRIL DE 2016.",
    "ÚNICO. El presente Decreto entrará en vigor al día siguiente.",
    "P.O. 5 DE ABRIL DE 2021.",
    "PRIMERO. El presente Decreto entrará en vigor ...",
]


def test_michoacan_opens_a_transitorios_block_per_transcribed_decree() -> None:
    out, changed = michoacan(LINES)
    assert "michoacan" in RULES
    assert out[1].startswith("Artículo 956. Queda prohibido")
    assert out[2] == "TRANSITORIOS"
    # each decree's date line, after the editor's note, gets its own heading
    assert out.count("TRANSITORIOS") == 3
    i = out.index("P.O. 8 DE ABRIL DE 2016.")
    assert out[i - 2 : i] == ["TRANSITORIOS", ""]
    assert changed == 1 + 1 + 2 + 2


def test_a_date_line_before_the_editors_note_is_left_alone() -> None:
    out, _ = michoacan(["P.O. 8 DE ABRIL DE 2016.", "Artículo 1. Texto."])
    assert out == ["P.O. 8 DE ABRIL DE 2016.", "Artículo 1. Texto."]


def test_the_prepared_text_parses_every_decree_as_transitorios() -> None:
    from app.ingestion.normalizer_mx import parse

    out, _ = michoacan(LINES)
    src = "\n".join(out) + "\n"
    nodes = parse(src)
    blocks = [n.path for n in nodes if n.node_type == "seccion" and n.label == "TRANSITORIOS"]
    assert blocks == ["d.trans1", "d.trans2", "d.trans3"]
    art = next(n for n in nodes if n.path == "d.art956")
    assert "ÚNICO" not in src[art.start : art.end]
    assert {n.path for n in nodes if n.node_type == "transitorio"} >= {
        "d.trans2.unico",
        "d.trans3.primero",
    }


def test_the_family_code_is_named_by_its_title_and_never_as_the_civil_code() -> None:
    from app.corpus.verify import extract
    from app.ingestion.corpus import BY_KEY

    title = BY_KEY["CFAM_MICH"].title
    assert [r.official_id for r in extract("artículo 443 del " + title)] == ["CFAM_MICH"]
    civil = "artículo 5 del Código Civil para el Estado de Michoacán de Ocampo"
    assert [r.official_id for r in extract(civil)] == ["CC_MICH"]
