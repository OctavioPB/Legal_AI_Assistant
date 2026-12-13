"""ADR-121: Oaxaca's Constitution and five codes: the PDF's text layer read in its `oaxaca` mode,
the `oaxaca` preparation, the reform date of the header and the names of the laws."""

from __future__ import annotations

import importlib.util
from datetime import date
from pathlib import Path
from types import ModuleType

from app.ingestion.normalizer_mx import parse
from app.ingestion.prep_mx import RULES, oaxaca

ROOT = Path(__file__).resolve().parents[2]


def _layer() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "pdf_text_layer", ROOT / "scripts" / "corpus" / "pdf_text_layer.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_page_header_is_recognised_and_only_ever_at_the_top_of_a_page() -> None:
    m = _layer()
    for line in (
        "H. Congreso del Estado Libre y Soberano de Oaxaca",
        "LXVI Legislatura Constitucional",
        "DIRECCIÓN DE INFORMÁTICA Y GACETA PARLAMENTARIA",
        "Decreto 2831 Página 2",
        "www.congresooaxaca.gob.mx 338",
    ):
        assert m._OAX_HEADER.match(line), line
    assert not m._OAX_HEADER.match("Artículo 5.- La Ley protegerá la organización de las familias.")


def test_oaxaca_mode_opens_transitorio_items_and_never_a_wrapped_reference() -> None:
    m = _layer()
    for line in (
        "Artículo 531.- El deudor sujeto a patria potestad",
        "ARTÍCULO 348 Bis.- Comete el delito",
        "PRIMERO.- El presente Decreto entrará en vigor",
        "Unico.- El presente decreto",
        "Artículo Primero: Se deroga el artículo 1150",
        "ARTICULO UNICO.- EL PRESENTE DECRETO",
        "N. DE E. A CONTINUACION SE TRANSCRIBEN LOS ARTICULOS TRANSITORIOS",
        "P.O. 31 DE DICIEMBRE DE 1949.",
        "P.O. EXTRA 19 DE MAYO DE 1988",
        "ARTICULOS TRANSITORIOS",
        "CAPITULO IX. Reincidencia y habitualidad.",
    ):
        assert m._OAX_OPENS.match(line), line
    # a cross-reference wrapped at the start of a line stays in its sentence
    assert not m._OAX_OPENS.match("artículo 531. Si en el curso del juicio")
    assert not m._OAX_OPENS.match("capítulo VI siguiente. Los demás papeles")
    assert m._OAX_MIXED_DIVISION.match("Capítulo VI siguiente")
    assert m._OAX_REPEAL_LINE.match("Derogado.")


LINES = [
    "CAPITULO I De las acciones Artículo l°.- El ejercicio de las acciones civiles requiere:",
    "Artículo 269.- Texto del artículo anterior.",
    "Artículo 270 Derogado.",
    "Artículo 280 Se deroga.",
    "Artículo 281.- Último artículo del código.",
    "ARTICULOS TRANSITORIOS",
    "Artículo 1º.- Este Código comenzará a regir a partir de su publicación.",
    "N. DE E. A CONTINUACION SE TRANSCRIBEN LOS ARTICULOS TRANSITORIOS DE LOS DECRETOS DE REFORMAS.",
    "P.O. 31 DE DICIEMBRE DE 1949.",
    "UNICO.- El presente decreto entrará en vigor a partir de su publicación.",
    "P.O. 18 DE ENERO DE 1986.",
    "DECRETO No. 136, QUE REFORMA EL ARTICULO 399 DEL PRESENTE CODIGO.",
    "T R A N S I T O R I O S :",
    "PRIMERO.- La presente reforma entrará en vigor el día de su publicación.",
]


def test_the_oaxaca_rule_fixes_headings_and_opens_one_block_per_decree() -> None:
    out, _ = oaxaca(LINES)
    assert "oaxaca" in RULES
    assert out[:3] == [
        "CAPITULO I De las acciones",
        "",
        "Artículo 1°.- El ejercicio de las acciones civiles requiere:",
    ]
    assert "Artículo 270.- Derogado." in out
    assert "Artículo 280.- Se deroga." in out
    # the code's own heading, one before each decree's date line, and no repeated heading after it
    assert out.count("TRANSITORIOS") == 3
    i = out.index("P.O. 18 DE ENERO DE 1986.")
    assert out[i - 2 : i] == ["TRANSITORIOS", ""]
    assert "T R A N S I T O R I O S :" not in out


def test_the_prepared_text_parses_articles_and_transitorios_apart() -> None:
    out, _ = oaxaca(LINES)
    src = "\n".join(out) + "\n"
    nodes = parse(src)
    arts = {n.token: n for n in nodes if n.node_type == "articulo" and ".trans" not in str(n.path)}
    assert set(arts) == {"ART1", "ART269", "ART270", "ART280", "ART281"}
    assert not arts["ART270"].is_current and not arts["ART280"].is_current
    assert arts["ART281"].is_current
    blocks = [n.path for n in nodes if n.node_type == "seccion" and n.label == "TRANSITORIOS"]
    assert blocks == ["d.trans1", "d.trans2", "d.trans3"]


def test_the_header_date_is_the_publication_never_the_approval() -> None:
    from app.ingestion.watch import published_on

    head = (
        "Última reforma: Decreto número 1596, aprobado por la LXVI Legislatura del Estado el 14 de "
        "julio del 2026, publicado en el Periódico Oficial número 31 Décima primera sección, de fecha "
        "1 de agosto del 2026. Constitución promulgada por bando solemne el martes 4 de abril de 1922."
    )
    assert published_on(head) == date(2026, 8, 1)
    cfm = (
        "DECRETO No. 1255 Última reforma: decreto 2756 aprobado por la LXIV Legislatura el 22 de "
        "septiembre del 2021, publicado en el Periódico Oficial número 42 Cuarta Sección, del 16 de "
        "octubre del 2021."
    )
    assert published_on(cfm) == date(2021, 10, 16)


def test_the_laws_are_named_with_their_state_and_kind() -> None:
    from app.corpus.verify import extract
    from app.ingestion.corpus import BY_KEY

    for key in ("CONST_OAX", "CC_OAX", "CFAM_OAX", "CP_OAX", "CPC_OAX", "CFM_OAX"):
        title = BY_KEY[key].title
        assert [r.official_id for r in extract("artículo 13 del " + title)] == [key], key
    # the municipal fiscal code is never read as a state "Código Fiscal"
    refs = extract("artículo 18 del Código Fiscal Municipal del Estado de Oaxaca")
    assert [r.official_id for r in refs] == ["CFM_OAX"]
