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

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.ingestion.pdf_text import text_layer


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
