"""ADR-109: fracciones hidden by Docling's list marker, suffixes in lower case and Quáter, a repeal
followed by its publication note, and the article's closing text after a repealed last item."""

from __future__ import annotations

from app.ingestion.normalizer_mx import parse


def nodes(body: str) -> dict[str, tuple[str, bool]]:
    src = (
        "LEY X\n\nArtículo 47.- Son causas de rescisión:\n\nXIV. La sentencia ejecutoriada;\n\n"
        + body
    )
    return {n.path.split(".", 2)[-1]: (n.label, n.is_current) for n in parse(src)}


def test_a_dash_marked_bis_fraction_is_its_own_unit() -> None:
    """LFT art. 47: '- XIV Bis. La falta de documentos ...' was text of fracción XIV."""
    got = nodes(
        "Fracción reformada DOF 30-11-2012\n\n- XIV Bis. La falta de documentos; y\n\nXV. Las análogas.\n"
    )
    assert got["fracxivbis"] == ("Fracción XIV Bis", True)
    assert "fracxv" in got


def test_lower_case_bis_and_quater_are_suffixes() -> None:
    got = nodes("- XIV bis. El banco central.\n\nXIV Quáter. Postular.\n\nXIV Quater. Designar.\n")
    assert got["fracxivbis"][0] == "Fracción XIV Bis"
    assert got["fracxivquater"][0] == "Fracción XIV Quáter"


def test_the_marker_is_kept_before_anything_but_a_fraction() -> None:
    """Nayarit's fake bold ('- I I. .') and a dash before prose stay text."""
    got = nodes("- I I. . Las partes señalarán la cuenta.\n\n- La Comisión Permanente.\n")
    assert list(got) == ["parr1", "art47", "fracxiv"]


def test_a_repeal_with_its_publication_note_is_a_repeal() -> None:
    got = nodes("XV.- DEROGADA. P.O. 25 DE MARZO DE 2000.\n\nXVI. Derogada (DOF 12-01-2015).\n")
    assert got["fracxv"][1] is False and got["fracxvi"][1] is False


def test_live_text_after_a_repealed_last_item_keeps_it_visible() -> None:
    """CP_QRO: 'III. Derogada. (P. O. No. 39, 27-V-22)' then 'Obra dolosamente el que ...'."""
    got = nodes(
        "XV. Derogada. (P. O. No. 39, 27-V-22)\n\n"
        "Obra dolosamente el que, conociendo las circunstancias del hecho típico, quiere el resultado.\n"
    )
    assert got["fracxv"][1] is True


def test_notes_after_a_repealed_last_item_do_not_revive_it() -> None:
    got = nodes(
        "XV. Derogada.\n\n(REFORMADO, G.O. 13 DE ENERO DE 2004)\n\n"
        "Nota: Se reformó mediante decreto 50, publicado en el P.O. No. 2944.\n\n"
        "REFORMADO POR DEC. 110 P.O. 50 DEL 23 DE JUNIO DE 2019.\n\n"
        "https://po.tamaulipas.gob.mx/wp-content/uploads/2023/06/x.pdf\n"
    )
    assert got["fracxv"][1] is False


def test_a_paragraph_opening_with_its_own_note_is_live_text() -> None:
    """CC_NL: '(ADICIONADO, P.O. 14 DE DICIEMBRE DE 2016) En cualquiera de los supuestos ...'."""
    got = nodes(
        "XV.- DEROGADA. P.O. 14 DE DICIEMBRE DE 2016.\n\n"
        "(ADICIONADO, P.O. 14 DE DICIEMBRE DE 2016) En cualquiera de los supuestos anteriores, "
        "podrá reclamarse en la vía incidental.\n"
    )
    assert got["fracxv"][1] is True


def test_the_citation_grammar_keeps_a_fraction_suffix() -> None:
    from app.corpus.verify import extract, human_ref, stem

    rs = list(
        extract(
            "Con fundamento en el artículo 47, fracciones II y XIV Bis, de la Ley Federal del Trabajo."
        )
    )
    assert [stem(r) for r in rs] == ["MX-FED-LFT-ART47-FRACII", "MX-FED-LFT-ART47-FRACXIVBIS"]
    assert human_ref(rs[1]) == "art. 47, fracc. XIV Bis, Ley Federal del Trabajo"
