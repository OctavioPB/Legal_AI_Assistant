"""Read a PDF's own text layer in order, for sources where Docling's reading order mixes
lines (ADR-096: Chiapas' Civil Code and Code of Civil Procedure, where Docling interleaved the
lines of two articles). Declared per source in data/corpus/MANIFEST.md.

    uv run python scripts/corpus/pdf_text_layer.py <in.pdf> <out.txt>

The text layer is hard-wrapped: a line is joined to the one before it unless it opens a
heading (LIBRO, TÍTULO, CAPÍTULO, SECCIÓN, ART./ARTÍCULO, TRANSITORIOS), a fracción ("I.-",
"II."), an inciso ("a)"), a numbered item or a parenthesised reform note. Lines that are only a
page number are dropped. No word is changed; only line breaks inside a paragraph become spaces.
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
_MAX = 3000


def text_layer(pdf: Path) -> str:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf))
    paras: list[str] = []
    for i in range(len(doc)):
        for raw in doc[i].get_textpage().get_text_range().splitlines():
            line = " ".join(raw.split())
            if not line or _PAGE.match(line):
                continue
            # a paragraph is never let grow past _MAX (a coordinates table in Chiapas'
            # Constitution would otherwise be one paragraph over the embedder's window)
            if not paras or _OPENS.match(line) or len(paras[-1]) > _MAX:
                paras.append(line)
            else:
                paras[-1] += " " + line
    return "\n\n".join(paras) + "\n"


def main(argv: list[str] | None = None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    src, out = Path(a[0]), Path(a[1])
    text = text_layer(src)
    out.write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(f"{out.name}: {text.count(chr(10) * 2)} paragraphs, {len(text)} chars\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
