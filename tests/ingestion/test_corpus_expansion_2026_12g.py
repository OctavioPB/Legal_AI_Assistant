"""ADR-110: the `veracruz` and `glued-articles` preparations, and the new states' names."""

from __future__ import annotations

import importlib.util
import sys
from collections import Counter
from pathlib import Path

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


_HDR = (
    "CÓDIGO CIVIL PARA EL ESTADO DE VERACRUZ DE IGNACIO DE LA LLAVE H. CONGRESO DEL ESTADO DE "
    "VERACRUZ Secretaría General Coordinación de Investigaciones Legislativas Última Actualización "
    "8 DE OCTUBRE DE 2025"
)

# The Congress of Veracruz's text layer (abridged): the page header as the first line and again
# inside a paragraph it interrupts, headings without ".-" (one with the degree sign), and a
# "TRANSITORIOS" heading glued to its first article.
_VER = [
    _HDR + " CODIGO CIVIL PARA EL ESTADO DE VERACRUZ DE IGNACIO DE LA LLAVE",
    "",
    "ARTICULO 7° En las acciones mancomunadas por título de herencia se observarán las reglas:",
    "",
    "ARTICULO 32 Son personas morales:",
    "",
    "ARTICULO 64 A toda solicitud de cambio de nombre se le dará publicidad en la Gaceta "
    + _HDR
    + " Oficial del Estado.",
    "",
    "ARTICULO 65.- La sentencia se inscribirá en el Registro Civil.",
    "",
    "TRANSITORIOS PRIMERO.- El presente Decreto entrará en vigor el día siguiente.",
]


def test_veracruz_drops_page_headers_and_splits_headings() -> None:
    out, changed = _prep().veracruz(_VER)
    text = "\n".join(out)
    assert changed > 0
    assert out[0].endswith("8 DE OCTUBRE DE 2025")  # kept once, first: the watcher reads its date
    assert text.count("H. CONGRESO DEL ESTADO DE VERACRUZ") == 1
    units = _units(text)
    assert list(units) == ["ART7", "ART32", "ART64", "ART65"]
    assert "en la Gaceta Oficial del Estado." in units["ART64"]
    assert "PRIMERO.- El presente Decreto" not in units["ART65"]
    assert "TRANSITORIOS" in out
    # nothing but the repeated header leaves; no word is added
    before, after = Counter(" ".join(_VER).split()), Counter(text.split())
    assert before - after == Counter(_HDR.split())
    assert not after - before


def test_veracruz_refuses_a_text_without_its_header() -> None:
    try:
        _prep().veracruz(["ARTICULO 1 Las leyes obligan."])
    except SystemExit:
        return
    raise AssertionError("expected SystemExit")


def test_glued_articles_splits_headings_after_names_notes_and_repeals() -> None:
    lines = [
        "Sección Tercera Partidos Políticos Estatales Artículo 47. Derogado.",
        "Artículo Adicionado Artículo 123.- Queda prohibido a los precandidatos lo siguiente:",
        "Artículo 244.- DEROGADO, P.O. 14 DE ENERO DE 2005 Artículo 245.- DEROGADO, P.O. 14 DE ENERO"
        " DE 2005",
        "que acrediten dicho parentesco. ARTÍCULO 419. El juzgado tendrá por radicada la sucesión.",
    ]
    out, changed = _prep().glued_articles(lines)
    assert changed == 4
    assert "Artículo 47. Derogado." in out
    assert "Artículo 123.- Queda prohibido a los precandidatos lo siguiente:" in out
    assert "Artículo 245.- DEROGADO, P.O. 14 DE ENERO DE 2005" in out
    assert "ARTÍCULO 419. El juzgado tendrá por radicada la sucesión." in out
    assert sorted(" ".join(lines).split()) == sorted(" ".join(out).split())


def test_glued_articles_leaves_cross_references_and_notes_on_their_heading() -> None:
    lines = [
        "lo previsto por el Artículo 75. (DEROGADO, P.O. 1 DE ENERO DE 2000)",
        "se procederá de acuerdo con lo dispuesto en el Artículo 558. Artículo Reformado",
        "las fracciones IV y V del Artículo 392. Las demás se rigen por este Código.",
        "(REFORMADO, P.O. 21 DE JULIO DE 1997) Artículo 3o.- Intentada una acción.",
        "Artículo 10.- Las acciones se ejercitan ante el juez competente.",
    ]
    out, changed = _prep().glued_articles(lines)
    assert changed == 0
    assert out == lines


def test_every_new_law_is_named_by_its_own_title() -> None:
    from app.corpus.verify import extract
    from app.ingestion.corpus import BY_KEY

    branches = {
        f"{kind}_{st}"
        for kind in ("CONST", "CP", "CPC", "CF", "CE", "CPA")
        for st in ("NL", "GTO", "JAL", "BC", "MICH")
    }
    keys = [k for k in BY_KEY if k in branches or k.endswith(("_CHIH", "_VER"))]
    assert len(keys) == 45
    for key in keys:
        found = [r.official_id for r in extract("artículo 10 del " + BY_KEY[key].title)]
        assert found == [key], key

    def ids(text: str) -> list[str | None]:
        return [r.official_id for r in extract(text)]

    # Baja California never names Baja California Sur's code, and the civil codes keep their names
    assert ids("artículo 2 del Código Penal de Baja California Sur") == ["CP_BCS"]
    assert ids("artículo 2 del Código Penal de Baja California") == ["CP_BC"]
    assert ids("artículo 2 del Código Civil de Nuevo León") == ["CC_NL"]
    assert ids("artículo 5 de la Ley Electoral de Nuevo León") == ["CE_NL"]
    # a state constitution named without "Política" is never read as the federal one
    assert ids("artículo 2 de la Constitución de Chihuahua") != ["CPEUM"]
