"""ADR-100: the declared `morelos` preparation of the Consejería Jurídica's texts, Nayarit's reform
date form, and the citation grammar naming the laws of Nayarit and Morelos."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from pathlib import Path

from app.corpus.verify import extract
from app.ingestion.corpus import BY_KEY
from app.ingestion.normalizer_mx import normalize_text
from app.ingestion.normalizer_mx import parse as parse_mx
from app.ingestion.watch import published_on

ROOT = Path(__file__).resolve().parents[2]


def _script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "corpus" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _units(text: str) -> dict[str, str]:
    norm = normalize_text(text)
    nodes = parse_mx(norm)
    return {
        n.token: norm[n.start : n.end]
        for n in nodes
        if n.node_type == "articulo" and not n.is_navigation
    }


# The shape of a Morelos text as Docling gives it (CFAM_MOR, abridged): page furniture, front matter
# with an exposición de motivos that names books, asterisks on reformed headings, notes that quote
# the superseded wording (sometimes opening with the same heading), a note glued to a line.
_MORELOS = """Consejería Jurídica del Poder Ejecutivo del Estado de Morelos.

Dirección General de Normatividad.

Subdirección de Jurismática.

CÓDIGO FAMILIAR PARA EL ESTADO LIBRE Y SOBERANO DE MORELOS

OBSERVACIONES GENERALES.- El artículo quinto transitorio deroga del artículo 59 al 934 del Código Civil.

- Se reforman los artículos 1, 2, 3, 4 por Decreto No. 1154.

LIBRO QUINTO

Las Normas Jurídicas que contiene este proyecto de Código Familiar han sido objeto de análisis.

LIBRO PRIMERO DE LAS PERSONAS

ARTÍCULO *1.- SUJETO DE DERECHO. La persona jurídica individual es todo ser humano desde la concepción.

NOTAS:

REFORMA VIGENTE.- Reformado por Artículo Único del Decreto No. 1154. Antes decía: SUJETO DE DERECHO.

ARTÍCULO 1.- SUJETO DE DERECHO. La persona es todo ser humano desde su nacimiento.

ARTÍCULO *4.- DE LA MINORÍA DE EDAD. La minoría de edad comprende desde el nacimiento hasta que cumpla dieciocho

Consejería Jurídica del Poder Ejecutivo del Estado de Morelos.

Dirección General de Normatividad. Subdirección de Jurismática.

años de edad. Cuando exista duda, se presumirá menor de edad. NOTAS:

REFORMA VIGENTE.- Reformado por el Decreto No. 324. Antes decía: DE LA MINORÍA DE EDAD. La minoría

Para los efectos legales, la minoría dura hasta los dieciocho años.

ARTÍULO *35.- ORIGEN DE LA OBLIGACIÓN DE DAR ALIMENTOS. La obligación de dar alimentos se deriva de la ley.

Artículo *506: INCAPACIDAD PARA HEREDAR POR DELITO. - Por razón de delito son incapaces de heredar:

I.- El que haya sido condenado por homicidio; y
II.- El que haya acusado al autor de la herencia. REFORMA SIN VIGENCIA.- Reformada la fracción II. Antes decía: II.- El que haya hecho contra el autor una acusación.

ARTÍCULO *1365 PRESCRIPCIÓN DE LA PRETENSIÓN. La pretensión para exigir la reparación prescribe en dos años.
"""


def test_morelos_drops_furniture_front_matter_and_the_superseded_wording_of_notes() -> None:
    prep = _script("prep_mx_state_text")
    out, dropped = prep.morelos(_MORELOS.split("\n"))
    text = "\n".join(out)
    assert dropped > 0
    for gone in (
        "Consejería Jurídica",
        "Jurismática",
        "OBSERVACIONES GENERALES",
        "LIBRO QUINTO",
        "Antes decía",
        "REFORMA VIGENTE",
        "REFORMA SIN VIGENCIA",
        "desde su nacimiento",  # the old art. 1, quoted under the same heading
        "la minoría dura hasta",  # the old art. 4's continuation
        "hecho contra el autor una acusación",
        "*",
    ):
        assert gone not in text, gone
    units = _units(text)
    assert list(units) == ["ART1", "ART4", "ART35", "ART506", "ART1365"]
    assert "desde la concepción" in units["ART1"]
    # the article's own text, cut by a page break, is kept whole
    assert "dieciocho" in units["ART4"] and "se presumirá menor de edad." in units["ART4"]
    assert "El que haya acusado al autor de la herencia." in units["ART506"]
    assert units["ART1365"].startswith("ARTÍCULO 1365.- PRESCRIPCIÓN DE LA PRETENSIÓN.")


def test_morelos_keeps_every_line_of_a_text_without_its_marks() -> None:
    prep = _script("prep_mx_state_text")
    lines = [
        "LIBRO PRIMERO",
        "ARTÍCULO 1.- La ley se aplica a todos los habitantes del Estado de Morelos por igual.",
        "ARTÍCULO 2.- Nadie puede alegar ignorancia de la ley.",
        "TRANSITORIOS",
        "PRIMERO.- Este Código entrará en vigor al día siguiente.",
    ]
    out, dropped = prep.morelos(lines)
    assert (out, dropped) == (lines, 0)


# The shape of a Nayarit text as Docling gives it (CONST_NAY, abridged): page headers, the
# letter-spaced transitorios heading, the later decrees' transitorios transcribed after an editor's
# note as bare "P.O." date lines (one of them numbers its articles), and a trailing index.
_NAYARIT = """Constitución Política del Estado Libre y Soberano de Nayarit

TÍTULO PRIMERO

ARTÍCULO 1.- El Estado de Nayarit es parte integrante de la Federación.

Poder Legislativo del Estado de Nayarit

Secretaría General

ARTÍCULO 2.- El Estado se divide Poder Legislativo del Estado de Nayarit Secretaría General en municipios libres.

T R A N S I T O R I O S

PRIMERO.- Esta Constitución entrará en vigor el día de su publicación.

NOTA DE EDITOR: A CONTINUACIÓN SE TRANSCRIBEN LOS ARTÍCULOS TRANSITORIOS DE LOS DECRETOS DE REFORMA.

P.O. 5 DE MAYO DE 2025.

ARTICULO 10.- El presente decreto entrará en vigor al día siguiente de su publicación.

P.O. 6 DE NOVIEMBRE DE 2026.

ÚNICO.- El presente decreto entrará en vigor el día de su publicación.

Constitución Política del Estado Libre y Soberano de Nayarit

ÍNDICE

TÍTULO PRIMERO .................................................. 1
"""


def test_nayarit_drops_page_headers_and_index_and_opens_every_decrees_transitorios() -> None:
    prep = _script("prep_mx_state_text")
    out, changed = prep.nayarit(_NAYARIT.split("\n"))
    text = "\n".join(out)
    assert changed > 0
    for gone in (
        "Poder Legislativo",
        "Secretaría General",
        "T R A N S I T O R I O S",
        "ÍNDICE",
        "....",
    ):
        assert gone not in text, gone
    assert out.count("TRANSITORIOS") == 3
    units = _units(text)
    # the decree's numbered "ARTICULO 10" is a transitorio, never the Constitution's art. 10
    assert list(units) == ["ART1", "ART2"]
    assert units["ART2"].rstrip().endswith("se divide en municipios libres.")


def test_nayarit_refuses_an_index_that_is_not_the_last_thing_in_the_file() -> None:
    prep = _script("prep_mx_state_text")
    lines = ["TÍTULO PRIMERO .......... 1", "ARTÍCULO 1.- El Estado de Nayarit es libre."]
    try:
        prep.nayarit(lines)
    except SystemExit:
        return
    raise AssertionError("an index before an article must stop the preparation")


def test_nayarits_reform_date_is_read_from_its_header() -> None:
    head = "CÓDIGO CIVIL PARA EL ESTADO DE NAYARIT\n\nÚLTIMA ENMIENDA PUBLICADA EN EL PERIODICO OFICIAL: 17 DE DICIEMBRE DE 2025.\n"
    assert published_on(head) == date(2025, 12, 17)
    typo = "ÚLTIMA ENMIENDA PUBLICADA EN EL PÉRIODICO OFICIAL: 6 DE NOVIEMBRE DE 2026.\n"
    assert published_on(typo) == date(2026, 11, 6)
    accent = "ÚLTIMA ENMIENDA PUBLICADA EN EL PERIÓDICO OFICIAL: 13 DE JUNIO DE 2022\n"
    assert published_on(accent) == date(2022, 6, 13)
    # the first publication alone is not a reform date
    assert (
        published_on(
            "Código publicado en la Sección Tercera, el día lunes 19 de diciembre de 2022\n"
        )
        is None
    )


def test_every_new_law_is_named_by_its_own_title() -> None:
    keys = [k for k in BY_KEY if k.endswith(("_NAY", "_MOR"))]
    assert len(keys) == 16
    for key in keys:
        found = [r.official_id for r in extract("artículo 10 del " + BY_KEY[key].title)]
        assert found == [key], key
    assert [
        r.official_id for r in extract("artículo 5 del Código Procesal Familiar de Morelos")
    ] == ["CPF_MOR"]
    assert [
        r.official_id
        for r in extract(
            "artículo 3 de la Ley de Justicia y Procedimientos Administrativos de Nayarit"
        )
    ] == ["CPA_NAY"]
    # "la Constitución de Morelos" is never the federal one, nor is the bare "Código Civil de Nayarit"
    assert [
        r.official_id
        for r in extract("artículo 2 de la Constitución Política del Estado de Morelos")
    ] == ["CONST_MOR"]
    assert [r.official_id for r in extract("artículo 2 del Código Civil de Nayarit")] == ["CC_NAY"]
