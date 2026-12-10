"""PDF -> plain text (WS2.T02). Docling owns layout and reading order (ADR-004); the legal
semantics live in the normalizer. This module only converts and cleans Docling's typography.

`PdfParser` is a Protocol so tests and the worker never import Docling concretely; the Docling
import is lazy (it pulls torch and downloads layout models on first use).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class ParsedDocument(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    raw_text: str = ""  # Docling's export before cleanup: cleanup rules iterate on this
    page_count: int
    warnings: tuple[str, ...] = ()
    parser: str


class PdfParser(Protocol):
    name: str

    def parse(self, path: Path) -> ParsedDocument: ...


# Docling renders list items as markdown bullets ("- I. Texto", "- a) Texto"). In a statute those
# are fracciones/incisos, not bullets: drop the marker so the grammar sees the legal numbering.
_BULLET = re.compile(r"^[ \t]*[-*•][ \t]+(?=(?:[IVXLC]+[.)\-–—]|[a-zA-Z][.)]))", re.MULTILINE)
_PAGE_NUMBER = re.compile(r"^\s*(?:P[aá]gina\s+)?\d{1,4}\s*(?:de\s+\d{1,4})?\s*$", re.I | re.M)
# Some state PDFs (Baja California's Civil Code: 1 143 times) come out of Docling with several
# articles in one paragraph ("... orden común. ARTICULO 2.- La capacidad ..."), and the grammar
# opens an article only at the start of a line. An upper-case article heading with its ".-" never
# starts in mid-line in statute text (a cross-reference is "artículo 2", without ".-"), so the line
# is broken before it. Measured on the loaded texts: none but Nuevo León's (one line, art. 461 after
# its reform note) has such a heading in mid-line; the stored Nuevo León text is NOT re-cleaned
# (that would change live chunks: ADR-006), so the fix reaches it with its next version.
_GLUED_HEADING = re.compile(
    r"(?<=\S)[ \t]+(?=ART[IÍ]CULO[ \t]+\d+[ \t]*(?:[oº°][ \t]*)?"
    r"(?:(?:BIS|Bis|TER|Ter|QUATER|Quater|[A-Z])[ \t]*)?\.[ \t]*-)"
)
# Guanajuato's Civil Code ("Art. 24. Son personas ..."): Docling renders most articles as list items
# ("- Art. 1. ...", "8. Art. 25. ...", the 8 being Docling's own counter), sometimes after a reform
# note ("- (REFORMADO, P.O. ...) Art. 457. ..."), and glues others after the previous sentence. The
# list marker is dropped and a heading that follows a sentence end starts its own line; the grammar
# already strips a leading reform note. Mixed-case "Art. 5." mid-sentence ("en el Art. 5.") is a
# cross-reference and is left alone: a break needs ".", ";" or ":" before it. Measured on the
# loaded texts: only the Federal Civil Code has such list markers (3: arts. 236, 2679 and 2952 are
# glued to the previous article in the stored text); it is not re-cleaned (live chunks, ADR-006).
_NOTE = r"\((?:REFORMAD|ADICIONAD|DEROGAD|F\.\s*DE\s*E)[^)]*\)[ \t]*"
_ART_HEAD = r"Art(?:[ií]culo|\.)[ \t]*\d+(?:[ \t]*[oº°])?(?:[ \t-]*(?:Bis|Ter|Qu[aá]ter|[A-Z]))?\b"
_LIST_BEFORE_ARTICLE = re.compile(
    rf"^[ \t]*(?:[-*•]|\d{{1,4}}\.)[ \t]+(?=(?:{_NOTE})?{_ART_HEAD})", re.M
)
# ADR-097: Colima's Civil Code writes its headings in capitals ("ART. 136.-") and Docling renders
# some of them as list items ("- ART. 136.- ...") or opens them with the quotation mark of a reform
# decree ('"ART. 35.- ...'). The marker or the quotation mark is dropped before a CAPITAL heading
# that carries its ".-"; anything else is left alone. Measured on every stored Docling output.
_ART_HEAD_UP = r"ART(?:[IÍ]CULO|\.)[ \t]*\d+(?:[ \t]*[oº°])?(?:[ \t-]*(?:BIS|TER|QU[AÁ]TER|[A-Z]))?"
_MARK_BEFORE_ART_UP = re.compile(
    rf"^[ \t]*(?:[-*•][ \t]*|[\"“])(?=(?:{_NOTE})?{_ART_HEAD_UP}[ \t]*\.[ \t]*-)", re.M
)
# ADR-098: Hidalgo's Civil Code prints a "¬" glyph around its repealed headings ("- ¬Artículo
# 3040.-¬ (DEROGADO, ...)") and some divisions ("¬CAPITULO I¬"); it is a mark, never text (no other
# loaded text has the character), so it is dropped before the list marker is read. And a stray
# period after the word "Artículo" at the start of a line ("Artículo.- 103.-", "Artículo.-120.-",
# "Artículo. 179.", Hidalgo, Tabasco, Tlaxcala; also once or twice in five codes already loaded,
# which get it with their next version) hides the heading from the grammar: it is removed.
_NOT_SIGN = re.compile("¬")
_STRAY_DOT = re.compile(r"^([ \t]*(?:Art[íi]culo|ART[ÍI]CULO))[ \t]*\.[ \t]*-?[ \t]*(?=\d)", re.M)
# not after ")": "(REFORMADO, P.O. ...) Art. 2o.-" is a note on its own heading line (the grammar's)
_GLUED_ART = re.compile(
    rf"(?<=[.;:])[ \t]+(?=(?:{_NOTE})?{_ART_HEAD}[ \t]*\.[ \t]*-?[ \t]*[A-ZÁÉÍÓÚÑ(])"
)
# ADR-076: the Código de Comercio's repealed articles come out of Docling as one paragraph, each
# heading right after the previous article's reform note: "Artículo 340.- (Se deroga). Artículo
# derogado DOF 27-08-1932 Artículo 341.- (Se deroga). ..." (109 times). A heading with its ".-"
# right after a DOF date starts its own line. Measured: no other loaded text has this form.
_GLUED_AFTER_DATE = re.compile(rf"(?<=\d{{2}}-\d{{2}}-\d{{4}})[ \t]+(?={_ART_HEAD}[ \t]*\.[ \t]*-)")
# ADR-078: and once with no date or period: "Artículo 1192.- Se deroga Artículo 1193.- Se deroga".
# A heading with its ".-" right after "Se deroga" starts its own line. Measured: that one line, in
# every loaded text.
_GLUED_AFTER_REPEAL = re.compile(rf"(?<=Se deroga)[ \t]+(?={_ART_HEAD}[ \t]*\.[ \t]*-)", re.I)
# ADR-087: Nuevo León's Civil Code also comes out of Docling with a division and its first article
# on one line ("CAPITULO XVI DEL ESTADO DE INTERDICCION Art. 635.- Son nulos ..."), a title and a
# chapter glued after an article's last sentence ("... lo eran. TITULO DECIMO DE LA EMANCIPACIÓN ...
# CAPITULO I DE LA EMANCIPACION Art. 641.- ...") and an article glued after the previous one's notes
# ("Art. 642.- (DEROGADO, ...) (REFORMADO, ...) Art. 643.- El emancipado ..."). Three narrow rules,
# all on UPPER-CASE divisions with their numeral (a cross-reference in prose is mixed case) and on
# headings with their ".-" (a cross-reference has none):
_DIVISION = (
    r"(?:LIBRO|T[IÍ]TULO|CAP[IÍ]TULO|SECCI[OÓ]N)[ \t]+(?:[IVXLCDM]+|PRIMER[OA]?|SEGUND[OA]|"
    r"TERCER[OA]?|CUART[OA]|QUINT[OA]|SEXT[OA]|S[EÉ]PTIM[OA]|OCTAV[OA]|NOVEN[OA]|D[EÉ]CIM[OA]|"
    r"UND[EÉ]CIM[OA]|DUOD[EÉ]CIM[OA]|[UÚ]NIC[OA])\b"
)
_ANY_ART = rf"(?:{_ART_HEAD}|ART[IÍ]CULO[ \t]*\d+\w*)[ \t]*\.[ \t]*-"
# (1) a division after a sentence end starts its own line
_GLUED_DIVISION = re.compile(rf"(?<=[.;:])[ \t]+(?={_DIVISION})")
# (2) on a division's line, a later division or an article heading starts its own line
_DIVISION_LINE = re.compile(rf"^{_DIVISION}")
_INSIDE_DIVISION = re.compile(rf"(?<=[A-ZÁÉÍÓÚÑ])[ \t]+(?={_DIVISION}|{_ANY_ART})")
# (3) on an article's line, an article heading after a closing parenthesis starts its own line
# (a line that OPENS with a note, "(REFORMADO, ...) Art. 2o.-", is a note on its own heading)
_ARTICLE_LINE = re.compile(rf"^{_ANY_ART}")
_AFTER_NOTE = re.compile(rf"(?<=\))[ \t]+(?={_ANY_ART})")


def split_glued_divisions(text: str) -> str:
    """ADR-087's three rules; a no-op on a text without those forms."""
    text = _GLUED_DIVISION.sub("\n", text)
    out: list[str] = []
    for line in text.split("\n"):
        if _DIVISION_LINE.match(line):
            line = _INSIDE_DIVISION.sub("\n", line)
        out.extend(
            _AFTER_NOTE.sub("\n", part) if _ARTICLE_LINE.match(part) else part
            for part in line.split("\n")
        )
    return "\n".join(out)


_SEPARATOR_ROW = re.compile(r"^\|?[\s:|-]+\|?$")
_BARE_MARKER = re.compile(r"^(?:[IVXLC]+\.|[a-z]\))$")
_STRUCTURE = re.compile(
    r"^(?:Art[ií]culo|LIBRO|T[IÍ]TULO|CAP[IÍ]TULO|SECCI[OÓ]N|TRANSITORIOS?|[IVXLC]+[.)]|[a-z]\))",
    re.IGNORECASE,
)
MIN_HEADER_LEN = 25  # shorter repeated lines ("Se deroga.", "TRANSITORIOS") are legal text
# Repeated lines that are CONTENT, not page furniture: reform/vigencia annotations and list items.
# "Última Reforma DOF ..." is the exception: it is the running header of the diputados PDFs.
_CONTENT_LINE = re.compile(
    r"^(?!.*Última\s+Reforma)(?:[-*•]\s|.*(?:DOF|P\.\s?O\.|reformad|adicionad|derogad|"
    r"fe\s+de\s+erratas))",
    re.IGNORECASE,
)


def _table_to_lines(line: str) -> list[str]:
    """Docling renders runs of short rows (typically derogated articles with side notes) as
    markdown tables. Statute text is not tabular: emit one line per distinct cell, joining a bare
    fracción marker with its text ("I." + "Se deroga." -> "I. Se deroga.")."""
    if _SEPARATOR_ROW.match(line):
        return []
    cells: list[str] = []
    for cell in (c.strip() for c in line.strip().strip("|").split("|")):
        if cell and (not cells or cell != cells[-1]):
            cells.append(cell)
    if len(cells) >= 2 and _BARE_MARKER.match(cells[0]):
        cells = [f"{cells[0]} {cells[1]}", *cells[2:]]
    return cells


def strip_running_headers(text: str, *, pages: int | None = None) -> tuple[str, list[str]]:
    """Drop lines that repeat on (almost) every page: running headers/footers. Returns the text
    and the distinct lines removed so the caller can log them (never silent)."""
    lines = text.split("\n")
    counts: dict[str, int] = {}
    for ln in lines:
        key = ln.strip()
        if (
            len(key) >= MIN_HEADER_LEN
            and not _STRUCTURE.match(key)
            and not _CONTENT_LINE.match(key)
            and not key.endswith((".", ":", ";", ","))  # sentences are content, furniture is not
        ):
            counts[key] = counts.get(key, 0) + 1
    threshold = max(10, (pages or 0) // 10)
    noise = {k for k, v in counts.items() if v >= threshold}
    kept = [ln for ln in lines if ln.strip() not in noise]
    return "\n".join(kept), sorted(noise)


def clean_docling_text(raw: str, *, pages: int | None = None) -> str:
    return clean_docling_text_with_report(raw, pages=pages)[0]


def clean_docling_text_with_report(raw: str, *, pages: int | None = None) -> tuple[str, list[str]]:
    out: list[str] = []
    for line in raw.split("\n"):
        if line.lstrip().startswith("|"):
            out.extend(_table_to_lines(line))
        else:
            out.append(line)
    text = _BULLET.sub("", "\n".join(out))
    text = _PAGE_NUMBER.sub("", text)  # isolated page numbers would become loose "párrafos"
    text = _NOT_SIGN.sub("", text)
    text = _STRAY_DOT.sub(r"\1 ", text)
    text = _GLUED_HEADING.sub("\n", text)
    text = _LIST_BEFORE_ARTICLE.sub("", text)
    text = _MARK_BEFORE_ART_UP.sub("", text)
    text = _GLUED_ART.sub("\n", text)
    text = _GLUED_AFTER_DATE.sub("\n", text)
    text = _GLUED_AFTER_REPEAL.sub("\n", text)
    text = split_glued_divisions(text)
    return strip_running_headers(text, pages=pages)


class DoclingParser:
    name = "docling"

    def __init__(self, *, ocr: bool = False) -> None:
        self._ocr = ocr  # official PDFs have a text layer; OCR only for scans
        self._converter: object | None = None

    def _get(self) -> object:
        if self._converter is None:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption

            opts = PdfPipelineOptions(do_ocr=self._ocr, do_table_structure=True)
            self._converter = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
            )
        return self._converter

    def parse(
        self,
        path: Path,
        *,
        page_range: tuple[int, int] | None = None,
        repair_reading_order: bool = True,
    ) -> ParsedDocument:
        conv = self._get()
        kwargs = {"page_range": page_range} if page_range else {}
        result = conv.convert(path, **kwargs)  # type: ignore[attr-defined]
        doc = result.document
        pages = len(doc.pages)
        raw = doc.export_to_text()
        text, noise = clean_docling_text_with_report(raw, pages=pages)
        warnings: list[str] = []
        # ADR-063: where article numbers go backwards, Docling read the page out of order; put that
        # window back in the order of the PDF's own text layer (a no-op for a document in order)
        from app.ingestion.reading_order import breaks, repair

        # `repair_reading_order=False` only reproduces a version stored before ADR-063 (ADR-068)
        if repair_reading_order and breaks(text.split("\n")):
            text, repairs = repair(text, _text_layer(path, page_range))
            warnings.extend(repairs)
        if noise:
            warnings.append(f"removed {len(noise)} running header/footer line(s): {noise[:3]}")
        blank = [n for n, p in doc.pages.items() if not _page_has_text(doc, n)]
        if blank:
            warnings.append(f"pages without text layer (OCR needed?): {sorted(blank)[:20]}")
        if len(text.strip()) < 50 * max(pages, 1):
            warnings.append("very little text extracted for the page count")
        return ParsedDocument(
            text=text,
            raw_text=raw,
            page_count=pages,
            warnings=tuple(warnings),
            parser=self.name,
        )


def _text_layer(path: Path, page_range: tuple[int, int] | None) -> str:
    """The PDF's own text, in its content-stream order (pypdfium2, a Docling dependency)."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(path))
    try:
        first, last = page_range or (1, len(pdf))
        return "\n".join(
            pdf[i].get_textpage().get_text_range() for i in range(first - 1, min(last, len(pdf)))
        )
    finally:
        pdf.close()


def _page_has_text(doc: object, page_no: int) -> bool:
    return any(
        any(p.page_no == page_no for p in item.prov)
        for item in doc.texts  # type: ignore[attr-defined]
    )
