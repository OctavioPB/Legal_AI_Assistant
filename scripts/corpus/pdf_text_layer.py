"""Read a PDF's own text layer in order, for sources where Docling's reading order mixes
lines (ADR-096: Chiapas' Civil Code and Code of Civil Procedure, where Docling interleaved the
lines of two articles). Declared per source in data/corpus/MANIFEST.md.

    uv run python scripts/corpus/pdf_text_layer.py <in.pdf> <out.txt>

The text layer is hard-wrapped: a line is joined to the one before it unless it opens a
heading (LIBRO, TÍTULO, CAPÍTULO, SECCIÓN, ART./ARTÍCULO, TRANSITORIOS), a fracción ("I.-",
"II."), an inciso ("a)"), a numbered item or a parenthesised reform note. Lines that are only a
page number are dropped. No word is changed; only line breaks inside a paragraph become spaces.

    uv run python scripts/corpus/pdf_text_layer.py <in.pdf> <out.txt> --source oaxaca

ADR-121, the Congress of Oaxaca: the page header printed at the top of every page ("H. Congreso del
Estado Libre y Soberano de Oaxaca", "LXVI Legislatura Constitucional", "DIRECCIÓN DE INFORMÁTICA Y
GACETA PARLAMENTARIA", "Decreto 2831 Página 2" or "www.congresooaxaca.gob.mx 2") is dropped where
it stands, so it is never glued inside a sentence; an article heading opens a paragraph only when it
is capitalised and numbered (a wrapped "artículo 531." of a cross-reference stays in its sentence);
and a transitorio item ("PRIMERO.-", "ÚNICO."), the editor's note ("N. DE E.") and a decree's date
line ("P.O. 31 DE DICIEMBRE DE 1949.") open a paragraph too. The default reading is unchanged.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_OPENS = re.compile(
    r"^(?:LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N|TRANSITORIOS?\b|ART[ÍI]CULOS?\b|ART\.|"
    r"[IVXLC]+\s*[.\-–—)]|[a-z]\)|\d{1,3}\s*[.\-)]\s|\()",
    re.IGNORECASE,
)
_PAGE = re.compile(r"^\d{1,4}$")
# ADR-121: Oaxaca
_OAX_HEADER = re.compile(
    r"^(?:H\.\s*Congreso del Estado Libre y Soberano de Oaxaca|L[XVI]+ Legislatura Constitucional"
    r"|DIRECCI[ÓO]N DE INFORM[ÁA]TICA Y GACETA PARLAMENTARIA"
    r"|Centro de Informaci[óo]n e Investigaciones Legislativas.*"
    r"|Unidad de Investigaciones Legislativas"
    r"|PODER|LEGISLATIVO|(?:Decreto|DECRETO)\s+(?:No\.\s*)?\d+\s+P[áa]gina\s+\d+"
    r"|www\.congresooaxaca\.gob\.mx(?:\s+\d{1,4})?|\d{1,4})$"
)
# a division written in mixed case ("Sección Primera") opens a paragraph only after a sentence end
# or a short heading line: "... en el capítulo VI siguiente" wrapped at "en el" is a reference
_OAX_MIXED_DIVISION = re.compile(r"^(?:Libro|T[íi]tulo|Cap[íi]tulo|Secci[óo]n)\s", re.IGNORECASE)
_OAX_REPEAL_LINE = re.compile(r"^(?:Derogad[oa]|DEROGAD[OA]|Se deroga|SE DEROGA)\.?$")
_OAX_ORDINAL = (
    r"(?:[ÚU]NICO|PRIMERO|SEGUNDO|TERCERO|CUARTO|QUINTO|SEXTO|S[ÉE]PTIMO|OCTAVO|NOVENO|D[ÉE]CIMO"
    r"|[ÚU]nico|Primero|Segundo|Tercero|Cuarto|Quinto|Sexto|S[ée]ptimo|Octavo|Noveno|D[ée]cimo)"
)
_OAX_OPENS = re.compile(
    r"^(?:(?:LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N)\s|TRANSITORIOS?\b|T R A N S I T O R I O"
    r"|(?:ART[ÍI]CULO|Art[íi]culo|ART\.|Art\.)\s+\d|ART[ÍI]CULOS\s+TRANSITORIOS"
    r"|[IVXLC]+\s*[.\-–—)]|[a-z]\)|\d{1,3}\s*[.\-)]\s|\("
    r"|(?:(?:ART[ÍI]CULO|Art[íi]culo)\s+)?" + _OAX_ORDINAL + r"(?:\s+[A-ZÁÉÍÓÚ]+)?\s*[.:]\s*[-_]?"
    r"|N\.\s?DE\s?E\.|P\.\s?O\.\s+(?:EXTRA\s+)?\d|DECRETO\b|SE\s+TRANSCRIBEN\b)"
)
_MAX = 3000


def text_layer(pdf: Path, source: str = "") -> str:
    import pypdfium2 as pdfium

    oax = source == "oaxaca"
    opens = _OAX_OPENS if oax else _OPENS
    doc = pdfium.PdfDocument(str(pdf))
    paras: list[str] = []
    for i in range(len(doc)):
        top = True  # the page header is only ever the first lines of a page
        for raw in doc[i].get_textpage().get_text_range().splitlines():
            line = " ".join(raw.split())
            if oax and top and (not line or _OAX_HEADER.match(line)):
                continue
            top = False
            if not line or _PAGE.match(line):
                continue
            # a paragraph is never let grow past _MAX (a coordinates table in Chiapas'
            # Constitution would otherwise be one paragraph over the embedder's window)
            mixed = (
                oax
                and bool(paras)
                and _OAX_MIXED_DIVISION.match(line) is not None
                and (paras[-1].rstrip().endswith((".", ":", ";", ")")) or len(paras[-1]) < 80)
            )
            # a repealed paragraph ("Derogado.") and the text after a whole reform note are
            # paragraphs of their own: glued, "... de la Legislatura. Derogado." reads as the
            # article's own repeal (ADR-102)
            alone = (
                oax
                and bool(paras)
                and (
                    _OAX_REPEAL_LINE.match(line) is not None
                    or (paras[-1].startswith("(") and paras[-1].rstrip().endswith(")"))
                )
            )
            if not paras or opens.match(line) or mixed or alone or len(paras[-1]) > _MAX:
                paras.append(line)
            else:
                paras[-1] += " " + line
    return "\n\n".join(paras) + "\n"


def main(argv: list[str] | None = None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    src, out = Path(a[0]), Path(a[1])
    source = a[a.index("--source") + 1] if "--source" in a else ""
    if source not in ("", "oaxaca"):
        raise SystemExit(f"unknown --source {source!r}")
    text = text_layer(src, source)
    out.write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(f"{out.name}: {text.count(chr(10) * 2)} paragraphs, {len(text)} chars\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
