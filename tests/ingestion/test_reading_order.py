"""ADR-063: Docling's reading order repaired from the PDF's text layer, only where article numbers
go backwards. Fixture: the CPF of 2026-11-13, page 7 (art. 13's fracciones VI-VIII read before
art. 13's heading, after art. 12)."""

from __future__ import annotations

from app.ingestion.reading_order import breaks, repair

DOCLING = """CAPITULO II Tentativa

Artículo 12.- Existe tentativa punible, cuando la resolución de cometer un delito se exterioriza realizando en parte los actos.

Párrafo reformado DOF 14-01-1985, 10-01-1994

Fracción reformada DOF 10-01-1994

VI.- Los que dolosamente presten ayuda o auxilien a otro para su comisión;

VII.- Los que con posterioridad a su ejecución auxilien al delincuente, en cumplimiento de una promesa anterior al delito y

Artículo 14.- Si varios delincuentes toman parte en la realización de un delito determinado y alguno de ellos comete otro, todos serán responsables.

CAPITULO III

Personas responsables de los delitos

Artículo 13.- Son autores o partícipes del delito:

I.- Los que acuerden o preparen su realización.

CAPITULO IV Causas de exclusión del delito

Artículo 15.- El delito se excluye cuando se realice la acción o la omisión sin intervención de la voluntad del agente."""

LAYER = """Última Reforma DOF 13-11-2026
CAPITULO II Tentativa
Artículo 12.- Existe tentativa punible, cuando la resolución de cometer un delito se exterioriza
realizando en parte los actos.
Párrafo reformado DOF 14-01-1985, 10-01-1994
CAPITULO III
Personas responsables de los delitos
Artículo 13.- Son autores o partícipes del delito:
I.- Los que acuerden o preparen su realización.
Fracción reformada DOF 10-01-1994
VI.- Los que dolosamente presten ayuda o auxilien a otro para su comisión;
VII.- Los que con posterioridad a su ejecución auxilien al delincuente, en cumplimiento de una
promesa anterior al delito y
Artículo 14.- Si varios delincuentes toman parte en la realización de un delito determinado y
alguno de ellos comete otro, todos serán responsables.
CAPITULO IV Causas de exclusión del delito
Artículo 15.- El delito se excluye cuando se realice la acción o la omisión sin intervención de la
voluntad del agente."""


def test_the_fixture_has_the_break_docling_produced() -> None:
    assert breaks(DOCLING.split("\n"))


def test_the_window_is_put_back_in_the_text_layers_order() -> None:
    text, report = repair(DOCLING, LAYER)
    lines = [x for x in text.split("\n") if x.strip()]
    i13 = next(i for i, x in enumerate(lines) if x.startswith("Artículo 13"))
    i14 = next(i for i, x in enumerate(lines) if x.startswith("Artículo 14"))
    i_vi = next(i for i, x in enumerate(lines) if x.startswith("VI.-"))
    assert i13 < i_vi < i14  # fracción VI is art. 13's again, before art. 14
    assert lines.index("CAPITULO III") < i13
    assert not breaks(text.split("\n"))
    assert len(report) == 1 and "repaired" in report[0]
    # nothing is added or lost: the same lines, only reordered
    assert sorted(text.split("\n")) == sorted(DOCLING.split("\n"))


def test_a_document_in_order_is_returned_byte_for_byte() -> None:
    fine = "Artículo 1.- Uno.\n\nArtículo 2.- Dos.\n\nTRANSITORIOS\n\nArtículo 1.- Entra en vigor."
    assert repair(fine, "cualquier cosa") == (fine, [])


def test_numbering_restarting_in_the_transitorios_is_not_a_break() -> None:
    assert breaks(["Artículo 9.- x", "TRANSITORIOS", "Artículo 1.- y"]) == []


def test_a_break_the_text_layer_cannot_order_is_left_and_reported() -> None:
    text, report = repair(DOCLING, "otra cosa sin estas frases")
    assert text == DOCLING
    assert report and "not repaired" in report[0]


def test_a_quoted_article_far_from_its_neighbours_is_not_a_break() -> None:
    """CCF: a note quoting art. 54 of another law sits between arts. 1777 and 1778."""
    body = ["Artículo 53.- Uno.", "I.- a", "II.- b"]
    body += [f"Artículo {n}.- Texto del artículo {n}." for n in range(1700, 1778)]
    body += ["Nota: El Artículo 14 Transitorio de la Ley del Notariado dice:",
             "Artículo 54.- Las enajenaciones de bienes inmuebles.", "III.- c",
             "Artículo 1778.- Los gastos de la partición."]  # fmt: skip
    body = [x for line in body for x in (line, "")]  # paragraphs, as Docling writes them
    assert breaks(body) == []


def test_a_misnumbered_heading_already_in_the_layers_order_is_never_repaired() -> None:
    """ADR-109: CPC_NL prints "Artículo 326 (sic)" before arts. 315-325; Docling's order is the text
    layer's, so no window can change. It was 'repaired' 200 times in a loop; now each is reported once."""
    lines = ["Artículo 225.- Las pruebas se ofrecen por escrito ante el juez del conocimiento.",
             "Artículo 326 (sic).- Todas las pruebas podrán recibirse con asistencia de las partes.",
             "Artículo 317.- El perito que nombre el juez puede ser recusado dentro de dos días.",
             "Artículo 318.- En caso de ser desechada la recusación se impondrá una multa.",
             "II.- Las demás que el juez estime necesarias para resolver la controversia.",
             "Artículo 319.- El honorario de cada perito será pagado por la parte que lo nombró."]  # fmt: skip
    text = "\n\n".join(lines)
    out, report = repair(text, " ".join(lines))
    assert out == text
    assert report and len(report) <= len(breaks(text.split("\n")))
    assert all("not repaired" in line for line in report)
