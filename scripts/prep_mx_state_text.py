"""Declared, per-source preparation of a state's official text before the MX grammar (ADR-095).

    uv run python -I scripts/prep_mx_state_text.py bare-articles <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py yucatan <in.txt> <out.txt>

Each rule is specific to how one official source prints its text, is listed in
data/corpus/MANIFEST.md next to the file it applies to, and only ever removes front matter or
restores a heading word; it never edits the text of an article.

bare-articles: Baja California Sur's Constitution (the Congress' Word file) prints its articles as
  "1o.- El Estado ...", without the word "Artículo" (the converted PDF shows the same). A line that
  opens with an article number, an optional ordinal mark or "Bis"/"Ter", ".-" and text gets
  "Artículo " in front, so the grammar sees the article it is. Numbers followed by an ellipsis
  (quotations inside notes) are left alone.

yucatan: the Congress of Yucatán prints, before the code's text in force, the decree that issued it
  with its exposición de motivos and, in some files, an index of article titles. That is not law and
  confuses the grammar (the decree heading opens a transitorio that swallows the whole code). The
  header lines up to "Última reforma" are kept (the reform date is read from them), then everything
  is dropped up to the headings that introduce the first "Artículo 1" with text of its own that is
  not a quotation of the federal Constitution.

history-items: Querétaro prints, after its transitorios, the history of reforms as consecutive lines
  "- Ley que reforma ...: publicada el ... (P. O. No. ...)" with no blank line between them, so the
  chunker sees one paragraph of thousands of tokens it cannot split. A blank line is put before
  each such item; no character of the text changes.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_BARE = re.compile(r"^(\d{1,3})(?:o|°|º)?(?:\s+(?:Bis|Ter|Quáter))?\.-\s+(?!…)\S")
_ART1 = re.compile(r"^(?:Art[ií]culo|ARTÍCULO|ARTICULO)\s+1(?:o|°|º)?\s*\.?-?\s+(?P<rest>.*)$")
_HEAD = re.compile(
    r"^(?:LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N|DISPOSICIONES|PARTE)\b|^[A-ZÁÉÍÓÚÑ ,.-]{3,80}$"
)


_HISTORY_ITEM = re.compile(r"^- (?:Ley|Decreto|C[óo]digo|Fe de erratas|Acuerdo)\b")


def history_items(lines: list[str]) -> tuple[list[str], int]:
    out: list[str] = []
    n = 0
    for line in lines:
        if _HISTORY_ITEM.match(line) and out and out[-1].strip():
            out.append("")
            n += 1
        out.append(line)
    return out, n


def bare_articles(lines: list[str]) -> tuple[list[str], int]:
    n = 0
    out = []
    for line in lines:
        if _BARE.match(line):
            out.append("Artículo " + line)
            n += 1
        else:
            out.append(line)
    return out, n


def yucatan(lines: list[str]) -> tuple[list[str], int]:
    header_end = next(
        (i for i, ln in enumerate(lines[:40]) if re.search(r"[ÚU]ltima\s+reforma", ln, re.I)), None
    )
    body = None
    for i, ln in enumerate(lines):
        m = _ART1.match(ln.strip())
        if (
            m
            and len(m["rest"]) > 40
            and not m["rest"].startswith("En los Estados Unidos Mexicanos")
        ):
            body = i
            break
    if body is None:
        raise SystemExit("no 'Artículo 1' with text found")
    start = body
    while start > 0:  # the headings (and an article title line) right above it travel with it
        prev = lines[start - 1].strip()
        if not prev or _HEAD.match(prev) or (len(prev) < 60 and not prev.endswith((".", ":", ";"))):
            start -= 1
            continue
        break
    keep = lines[: header_end + 1] if header_end is not None and header_end < start else []
    dropped = start - len(keep)
    return [*keep, "", *lines[start:]], dropped


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="prep_mx_state_text")
    ap.add_argument("rule", choices=["bare-articles", "yucatan", "history-items"])
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    lines = a.src.read_text(encoding="utf-8-sig").splitlines()
    rule = {"bare-articles": bare_articles, "yucatan": yucatan, "history-items": history_items}
    out, n = rule[a.rule](lines)
    a.out.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8", newline="\n")
    what = {
        "bare-articles": "headings restored",
        "yucatan": "front-matter lines dropped",
        "history-items": "history items separated",
    }[a.rule]
    sys.stderr.write(f"{a.src.name}: {n} {what}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
