"""Declared, per-source preparation of a state's official text before the MX grammar (ADR-095).

    uv run python -I scripts/prep_mx_state_text.py bare-articles <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py yucatan <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py repealed-run <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py titled-articles <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py leading-notes <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py decree-notes <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py plural-headings <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py dotted-index <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py page-headers <in.txt> <out.txt>
    uv run python -I scripts/prep_mx_state_text.py ojp-front <in.txt> <out.txt>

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

repealed-run (ADR-096): Coahuila's Civil Code prints its repealed articles one after another on a
  single line ("ARTÍCULO 59. (DEROGADO, ...) ARTÍCULO 60. (DEROGADO, ...)"), and a few without the
  word "ARTÍCULO" ("740. (DEROGADO, ...)"). Such a line is broken after each ")" that a heading
  follows, and the heading word is restored where it is missing; nothing else changes.

titled-articles (ADR-096): Coahuila's Penal Code (2017) heads each article "Artículo 21
  (Modificación de penas después de sentencia)", with no period after the number, so the grammar
  does not see an article. The line is broken after the number (the title becomes the article's
  first line); no character changes.

leading-notes (ADR-096): Chiapas' Penal Code prints an article's reform note on the same line,
  before its heading: "(REFORMA PUBLICADA EN EL P.O. NÚM. 267 ...) Artículo 7.- Cuando ...".
  The line is broken after the note, so the heading opens its own line; no character changes.

decree-notes (ADR-097): Guerrero's Penal Code prints the reform note AND the decree number before
  the heading, on one line: "(REFORMADO, P. O. EDICIÓN No. 21 ...) DECRETO 686 Artículo 189.
  Reparación del daño". A line that opens with a note in parentheses is broken after "DECRETO
  <number>" when a heading follows; no character changes.

plural-headings (ADR-097): Colima's Code of Civil Procedure heads some repealed articles in the
  plural, "Artículos 384.- DEROGADO P.O. ...", one article per line. Where the plural word opens a
  line and a single number with ".-" follows, it becomes "Artículo" (the heading word restored);
  nothing else changes.

dotted-index (ADR-097): Quintana Roo's Constitution opens with an index ("ÍNDICE DE CONTENIDO")
  whose entries carry a dot leader ("TITULO QUINTO ........ 41") or are bare headings and article
  numbers ("Artículo 54.-"); the grammar would read them as real divisions and empty articles.
  Before the first "Artículo 1", the lines from the "ÍNDICE" heading through the last line with a
  dot leader are dropped (front matter); nothing after them changes.

page-headers (ADR-097): Durango's codes repeat "FECHA DE ÚLTIMA REFORMA: ..." (sometimes wrapped
  onto a second line, "87/2026 DEL 28 DE SEPTIEMBRE DE 2026."), Quintana Roo's Constitution "XVIII
  Legislatura del Estado Libre y Soberano de Quintana Roo.", and Guerrero's codes their title in
  fake bold ("C CCÓ ÓÓD DDI") at the top of every page, and (ADR-098) Tabasco's electoral law
  "Ley Electoral y de Partidos Politicos del Estado de Tabasco."; they end in a period, so the
  generic clean-up keeps them. A line of one of those shapes that repeats at least 20 times is kept
  once, its first time (the reform date is read from it), and dropped everywhere else; nothing else
  changes.

ojp-front (ADR-097): every file of the Orden Jurídico Poblano opens with a table of the law's
  reforms ("REFORMAS / Publicación / Extracto del texto", whose extracts quote article numbers) and
  then an index with dot leaders. The lines from "REFORMAS" through the last dot-leader line before
  the first "Artículo 1" that is followed by its own text are dropped; the title lines above the
  table and the code itself are kept. A bare heading followed by its footnote's superscript
  ("Artículo 26 7") loses that number, and so does a heading whose number jumps far past the
  sequence while its leading digits are the next article ("Artículo 3532" after art. 34: art. 35,
  footnote 32); no article text changes.
"""

from __future__ import annotations

import argparse
import itertools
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


_REPEALED_RUN = re.compile(r"(?<=\))\s+(?=ART[IÍ]CULO\s+\d+)")
_BARE_REPEALED = re.compile(r"^\d{1,4}\.\s+\(DEROGAD")


def repealed_run(lines: list[str]) -> tuple[list[str], int]:
    out: list[str] = []
    n = 0
    for line in lines:
        if _BARE_REPEALED.match(line):
            line = "ARTÍCULO " + line
            n += 1
        if re.match(r"^ART[IÍ]CULO\s+\d+", line) and "DEROGAD" in line:
            parts = _REPEALED_RUN.split(line)
            n += len(parts) - 1
            out.extend(parts)
        else:
            out.append(line)
    return out, n


_TITLED = re.compile(r"^(Art[ií]culo\s+\d+(?:\s+(?:Bis|Ter|Quáter))?)\s+(\(.+\))\s*$")


def titled_articles(lines: list[str]) -> tuple[list[str], int]:
    out: list[str] = []
    n = 0
    for line in lines:
        m = _TITLED.match(line)
        if m:
            out += [m[1], m[2]]
            n += 1
        else:
            out.append(line)
    return out, n


_LEADING_NOTE = re.compile(r"^((?:\([^()]*\)\s*)+?)\s*(Art[ií]culo\s+\d+.*)$")


def leading_notes(lines: list[str]) -> tuple[list[str], int]:
    out: list[str] = []
    n = 0
    for line in lines:
        m = _LEADING_NOTE.match(line)
        if m:
            out += [m[1].rstrip(), m[2]]
            n += 1
        else:
            out.append(line)
    return out, n


_DECREE_NOTE = re.compile(r"^(\(.*?\bDECRETO\s+\d+)\s+((?:Art[ií]culo|ART[ÍI]CULO)\s+\d+.*)$")


def decree_notes(lines: list[str]) -> tuple[list[str], int]:
    out: list[str] = []
    n = 0
    for line in lines:
        m = _DECREE_NOTE.match(line)
        if m:
            out += [m[1].rstrip(), m[2]]
            n += 1
        else:
            out.append(line)
    return out, n


_DOTTED = re.compile(r"\.{5,}")
_INDEX = re.compile(r"^\s*[ÍI]NDICE\b", re.I)
_FIRST_ART = re.compile(r"^Art[ií]culo\s+1(?:o|º|°)?\s*\.?-?\s", re.I)


def dotted_index(lines: list[str]) -> tuple[list[str], int]:
    first = next((i for i, line in enumerate(lines) if _FIRST_ART.match(line)), 0)
    start = next((i for i in range(first) if _INDEX.match(lines[i])), None)
    dotted = [i for i in range(first) if _DOTTED.search(lines[i])]
    if start is None or not dotted:
        return lines, 0
    end = dotted[-1]
    return lines[:start] + lines[end + 1 :], end + 1 - start


# page headers of Durango, Quintana Roo, Guerrero and Tabasco that Docling leaves in the text
_PAGE_HEADER = re.compile(
    r"^(?:FECHA DE [ÚU]LTIMA REFORMA\b.*"
    r"|\d+/\d{4} DEL \d{1,2} DE [A-ZÁÉÍÓÚ]+ DE \d{4}\.?"
    r"|XVIII Legislatura del Estado Libre y Soberano de Quintana Roo\."
    r"|Ley Electoral y de Partidos Politicos del Estado de Tabasco\.)$"
)
_HEADER_MIN_REPEATS = 20


def _doubled(line: str) -> bool:
    """Guerrero's titles in fake bold: every letter printed two or three times ("C CCÓ ÓÓD DDI")."""
    s = line.replace(" ", "")
    if len(s) < 20:
        return False
    same = sum(1 for a, b in itertools.pairwise(s) if a == b)
    return same / (len(s) - 1) >= 0.45


def page_headers(lines: list[str]) -> tuple[list[str], int]:
    counts: dict[str, int] = {}
    for line in lines:
        counts[line.strip()] = counts.get(line.strip(), 0) + 1
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        key = line.strip()
        header = counts[key] >= _HEADER_MIN_REPEATS and (_PAGE_HEADER.match(key) or _doubled(key))
        if header and key in seen:
            continue
        seen.add(key)
        out.append(line)
    return out, len(lines) - len(out)


_PLURAL = re.compile(r"^Art[ií]culos(?=\s+\d+(?:\s+(?:Bis|Ter|Quáter))?\.-)")


def plural_headings(lines: list[str]) -> tuple[list[str], int]:
    out: list[str] = []
    n = 0
    for line in lines:
        new = _PLURAL.sub("Artículo", line)
        n += new != line
        out.append(new)
    return out, n


_OJP_REFORMS = re.compile(r"^\s*REFORMAS\s*$")
_ART_ONE = re.compile(r"^\s*Art[ií]culo\s+1(?:o|º|°)?\s*(?:[.\-]+.*)?$", re.I)
_ANY_ART = re.compile(r"^\s*Art[ií]culo\s+\d", re.I)


def ojp_front(lines: list[str]) -> tuple[list[str], int]:
    """Drop the reform table and the dotted index the Orden Jurídico Poblano prints first."""
    start = next((i for i, line in enumerate(lines) if _OJP_REFORMS.match(line)), None)
    if start is None:
        return lines, 0
    body = None
    for i in range(start, len(lines)):
        if not _ART_ONE.match(lines[i]):
            continue
        nxt = next((x for x in lines[i + 1 :] if x.strip()), "")
        if not _DOTTED.search(nxt) and not _ANY_ART.match(nxt) and not _DOTTED.search(lines[i]):
            body = i
            break
    if body is None:
        return lines, 0
    dotted = [i for i in range(start, body) if _DOTTED.search(lines[i])]
    if not dotted:
        return lines, 0
    end = dotted[-1]
    out = lines[:start] + lines[end + 1 :]
    marks = 0
    prev = 0
    for i, line in enumerate(out):
        m = _FOOTNOTE_MARK.match(line)
        if m:
            out[i] = m.group(1)
            marks += 1
            prev = int(re.findall(r"\d+", m.group(1))[0])
            continue
        g = _GLUED_MARK.match(line)
        if g:
            num = g.group(2)
            if int(num) > prev + 20:
                # "Artículo 3532": article 35 and its footnote 32 printed without a space
                cut = next(
                    (k for k in range(len(num) - 1, 0, -1) if prev < int(num[:k]) <= prev + 3), None
                )
                if cut is not None:
                    out[i] = g.group(1) + num[:cut]
                    marks += 1
                    num = num[:cut]
            prev = int(num)
    return out, end + 1 - start + marks


# "Artículo 26 7": the number after a bare heading is the superscript of its footnote
_FOOTNOTE_MARK = re.compile(
    r"^(\s*Art[ií]culo\s+\d+(?:[\s-]+(?:Bis|Ter|Qu[aá]ter|Quinquies|Sexies))?)\s+\d{1,4}\s*$",
    re.IGNORECASE,
)
_GLUED_MARK = re.compile(r"^(\s*Art[ií]culo\s+)(\d+)\s*$", re.IGNORECASE)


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
    ap.add_argument(
        "rule",
        choices=[
            "bare-articles",
            "yucatan",
            "history-items",
            "repealed-run",
            "titled-articles",
            "leading-notes",
            "decree-notes",
            "plural-headings",
            "dotted-index",
            "page-headers",
            "ojp-front",
        ],
    )
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    lines = a.src.read_text(encoding="utf-8-sig").splitlines()
    rule = {
        "bare-articles": bare_articles,
        "yucatan": yucatan,
        "history-items": history_items,
        "repealed-run": repealed_run,
        "titled-articles": titled_articles,
        "leading-notes": leading_notes,
        "decree-notes": decree_notes,
        "plural-headings": plural_headings,
        "dotted-index": dotted_index,
        "page-headers": page_headers,
        "ojp-front": ojp_front,
    }
    out, n = rule[a.rule](lines)
    a.out.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8", newline="\n")
    what = {
        "bare-articles": "headings restored",
        "yucatan": "front-matter lines dropped",
        "history-items": "history items separated",
        "repealed-run": "repealed headings separated or restored",
        "titled-articles": "article titles put on their own line",
        "leading-notes": "reform notes put on their own line",
        "decree-notes": "reform notes with their decree put on their own line",
        "plural-headings": "plural heading words restored",
        "dotted-index": "index lines dropped",
        "page-headers": "repeated page-header lines dropped",
        "ojp-front": "reform-table and index lines dropped or footnote marks removed",
    }[a.rule]
    sys.stderr.write(f"{a.src.name}: {n} {what}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
