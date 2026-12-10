"""ADR-101: Mexico City through the inbox, the `cdmx` preparation and the codes' names."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from app.corpus.verify import extract
from app.ingestion.corpus import BY_KEY
from app.ingestion.normalizer_mx import normalize_text
from app.ingestion.normalizer_mx import parse as parse_mx

ROOT = Path(__file__).resolve().parents[2]


def _prep():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        "prep_mx_state_text", ROOT / "scripts" / "corpus" / "prep_mx_state_text.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["prep_mx_state_text"] = mod
    spec.loader.exec_module(mod)
    return mod


def _units(text: str) -> dict[str, str]:
    norm = normalize_text(text)
    return {
        n.token: norm[n.start : n.end]
        for n in parse_mx(norm)
        if n.node_type == "articulo" and not n.is_navigation and "TRANS" not in n.path.upper()
    }


def _trans_units(text: str) -> int:
    norm = normalize_text(text)
    return sum(1 for n in parse_mx(norm) if n.node_type == "seccion" and "trans" in n.path)


# The shapes of the Consejería's texts as Docling gives them (abridged): the Constitution's
# headings without ".-" (one glued to its chapter), the page header, a reform note with the next
# heading glued after it, a run of repealed articles on one line, and the transcribed decrees'
# transitorios under their dates and under "TRANSITORIOS DEL DECRETO ..." headings.
_CDMX = """CONSEJERÍA JURÍDICA Y DE SERVICIOS LEGALES

CAPÍTULO I DE LAS NORMAS ARTÍCULO 4 PRINCIPIOS DE INTERPRETACIÓN

1. Los derechos humanos se interpretan conforme a la Constitución.

ARTÍCULO 5 CIUDAD GARANTISTA

1. Las autoridades garantizarán los derechos.

ARTICULO 80

Las resoluciones serán claras. (REFORMADO, G.O. 10 DE SEPTIEMBRE DE 2009) ARTICULO 81

Todas las resoluciones deben ser congruentes.

ARTICULO 82 (DEROGADO, D.O.F. 14 DE MARZO DE 1973)

Procede la apelación en ambos efectos. ARTICULO 83 (DEROGADO, D.O.F. 14 DE MARZO DE 1973) ARTICULO 84 Para que el juicio ejecutivo tenga lugar se necesita un título.

ARTICULOS TRANSITORIOS

ARTICULO 1o. Este Código comenzará a regir el 1o. de octubre de 1932.

N. DE E. A CONTINUACIÓN SE TRANSCRIBEN LOS ARTÍCULOS TRANSITORIOS DE LOS DECRETOS DE REFORMAS AL PRESENTE CÓDIGO.

D.O.F. 18 DE ENERO DE 1952.

ARTICULO 5o.- Quedan derogadas las disposiciones del Código Civil de 1932.

G.O. 20 DE AGOSTO DE 2026.

TRANSITORIOS DEL DECRETO POR EL QUE SE REFORMA EL ARTÍCULO 81, PUBLICADO EN LA GACETA OFICIAL.

PRIMERO.- Publíquese en la Gaceta Oficial de la Ciudad de México.
"""


def test_cdmx_splits_headings_and_opens_every_decrees_transitorios() -> None:
    out, changed = _prep().cdmx(_CDMX.split("\n"))
    text = "\n".join(out)
    assert changed > 0
    assert "CONSEJERÍA JURÍDICA" not in text
    units = _units(text)
    assert list(units) == ["ART4", "ART5", "ART80", "ART81", "ART82", "ART83", "ART84"]
    assert "PRINCIPIOS DE INTERPRETACIÓN" in units["ART4"]
    assert "Todas las resoluciones deben ser congruentes." in units["ART81"]
    assert "Para que el juicio ejecutivo" in units["ART84"]
    # the decrees' numbered "ARTICULO 5o." is a transitorio, never the code's art. 5
    assert "Quedan derogadas" not in units["ART5"]
    assert out.count("TRANSITORIOS") == 3
    assert _trans_units(text) == 3
    # nothing but line breaks, the page header and the transitorios headings changes
    header = {"CONSEJERÍA", "JURÍDICA", "Y", "DE", "SERVICIOS", "LEGALES"}
    words_before = [w for w in _CDMX.split() if w not in header | {"ARTICULOS", "TRANSITORIOS"}]
    words_after = [w for w in text.split() if w not in header | {"TRANSITORIOS"}]
    assert sorted(words_before) == sorted(words_after)


def test_cdmx_leaves_headings_with_their_own_separator_alone() -> None:
    lines = [
        "ARTICULO 138 Bis. - La rectificación de las actas procede.",
        "ARTICULO 323 Octavus.- En el Registro se harán las inscripciones.",
        "ARTICULO 2448 G.- (DEROGADO, G.O. 14 DE MAYO DE 2010)",
        "ARTÍCULO 123.- Al que prive de la vida a otro, se le impondrá de ocho a veinte años.",
    ]
    assert _prep().cdmx(lines) == (lines, 0)


def test_cdmx_drops_the_codes_title_printed_again_on_its_table_pages() -> None:
    lines = [
        "CÓDIGO FISCAL DE LA CIUDAD DE MÉXICO",
        "",
        "ARTÍCULO 130.- El Impuesto Predial se calculará por períodos bimestrales,",
        "",
        "CÓDIGO FISCAL DE LA CIUDAD DE MÉXICO",
        "",
        "aplicando al valor catastral la tarifa a que se refiere este artículo:",
    ]
    out, changed = _prep().cdmx(lines)
    assert changed == 1
    assert out.count("CÓDIGO FISCAL DE LA CIUDAD DE MÉXICO") == 1
    assert out[0] == "CÓDIGO FISCAL DE LA CIUDAD DE MÉXICO"  # the title itself stays


def test_every_mexico_city_code_is_named_by_its_title_and_by_the_city() -> None:
    keys = [k for k in BY_KEY if k.endswith("_CDMX")]
    assert len(keys) == 6
    for key in keys:
        assert [r.official_id for r in extract("artículo 10 del " + BY_KEY[key].title)] == [key], (
            key
        )
    for phrase, key in (
        ("artículo 1916 del Código Civil de la Ciudad de México", "CC_CDMX"),
        ("artículo 123 del Código Penal del Distrito Federal", "CP_CDMX"),
        ("artículo 9 de la Constitución Política de la Ciudad de México", "CONST_CDMX"),
        ("artículo 1916 del Código Civil Federal", "CCF"),
        ("artículo 1 de la Constitución", "CPEUM"),
    ):
        assert [r.official_id for r in extract(phrase)] == [key], phrase
