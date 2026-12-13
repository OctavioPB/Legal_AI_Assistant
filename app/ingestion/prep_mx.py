"""Declared, per-source preparation of a state's official text before the MX grammar (ADR-095).

    uv run python -I scripts/corpus/prep_mx_state_text.py bare-articles <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py yucatan <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py repealed-run <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py titled-articles <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py leading-notes <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py decree-notes <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py plural-headings <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py dotted-index <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py page-headers <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py ojp-front <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py morelos <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py nayarit <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py cdmx <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py veracruz <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py glued-articles <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py michoacan <in.txt> <out.txt>
    uv run python -I scripts/corpus/prep_mx_state_text.py oaxaca <in.txt> <out.txt>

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

morelos (ADR-100): the Consejería Jurídica of Morelos prints its name and office on every page
  (dropped), marks a reformed article with an asterisk in its heading ("ARTÍCULO *4.-": removed,
  the heading restored, with its ".-" when it was printed without one, "ARTÍCULO *1365
  PRESCRIPCIÓN"; so is a misspelled "ARTÍULO", and a colon after the number, "Artículo *506:",
  becomes ".-"), opens each code with its observations, reform history and exposición de motivos
  (front matter, dropped up to the headings of the first "Artículo 1" with text, as for Yucatán),
  and follows a reformed article with a "NOTAS:" block of editorial notes that quote the wording it
  replaced ("Antes decía: ..."). That superseded wording is not law in force and would be read as
  part of the article (a quotation of it would pass the verbatim check), so each block is dropped
  from "NOTAS:" (or a "REFORMA VIGENTE.-" / "REFORMA SIN VIGENCIA.-" line, when the header is
  missing; a note glued to the end of an article's line is put on its own line first) up to the
  next article or division heading (a heading with the number of the article the note belongs to
  opens the wording it quotes, and stays in the note); the article's own text, which always comes
  before its notes, is untouched.

nayarit (ADR-100): the Congress of Nayarit prints "Poder Legislativo del Estado de Nayarit" and
  "Secretaría General" at the top of pages (dropped), ends each file with an index with dot leaders
  (dropped from its heading to the end of the file; refused if an article follows it), prints its
  transitorios heading letter-spaced or as "ARTÍCULOS TRANSITORIOS:" (read as "TRANSITORIOS"), and,
  after a "NOTA DE EDITOR: A CONTINUACIÓN SE TRANSCRIBEN LOS ARTÍCULOS TRANSITORIOS DE LOS DECRETOS
  ...", transcribes each reform decree's transitorios under its date ("P.O. 30 DE MARZO DE 1919."):
  a "TRANSITORIOS" heading is put before each such date, so every decree's transitorios are a block
  of their own instead of running into the previous article (a decree's "ARTICULO 10.-" otherwise
  opened an article that swallowed every later decree). No text of an article changes.

cdmx (ADR-101): the Consejería Jurídica of Mexico City prints its name on every page (dropped,
  also as a line's prefix) and a code's own title again on its table pages (the Código Fiscal 38
  times, inside sentences of its tariffs: dropped after the first). Its headings often lack ".-"
  ("ARTÍCULO 4 PRINCIPIOS DE INTERPRETACIÓN", "ARTICULO 80" / text on the next line) and arrive
  glued to a division, to a reform note or to the previous article's last sentence: each is put on
  its own line. "ARTÍCULOS TRANSITORIOS" is read as "TRANSITORIOS", and after the editor's note
  ("N. DE E. A CONTINUACIÓN SE TRANSCRIBEN LOS ARTÍCULOS TRANSITORIOS ...") every decree's date
  line or "TRANSITORIOS DEL DECRETO ..." heading opens a block of its own. No text changes.

veracruz (ADR-110): read from the PDF's own text layer (scripts/corpus/pdf_text_layer.py), because
  Docling glued whole runs of articles into one list item. That layer carries the page header
  ("<the law's title> H. CONGRESO DEL ESTADO DE VERACRUZ Secretaría General Coordinación de
  Investigaciones Legislativas Última Actualización <date>") inside the paragraph it interrupts:
  it is kept once, as the file's first line (the watcher reads the date from it), and dropped
  everywhere else. A heading without ".-" ("ARTICULO 32 Son personas morales:", "ARTICULO 7° En
  las ...") and a "TRANSITORIOS" heading glued to its first article ("TRANSITORIOS PRIMERO.- ...")
  are put on their own line (the period or colon after "TRANSITORIOS" is dropped, so the grammar
  reads the heading: 4 headings in the seven texts). No word of the law changes; checked word by
  word.
"""

from __future__ import annotations

import argparse
import itertools
import re
import sys
import unicodedata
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
    # letters only (ADR-106): an index entry's dotted leader ("CAPITULO II .........") is not bold
    s = "".join(ch for ch in line if ch.isalpha())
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


# ADR-100: the Consejería Jurídica of Morelos (marcojuridico.morelos.gob.mx)
_MOR_FURNITURE = {
    "Consejería Jurídica del Poder Ejecutivo del Estado de Morelos.",
    "Dirección General de Normatividad.",
    "Subdirección de Jurismática.",
    "Dirección General de Normatividad. Subdirección de Jurismática.",
}
# the same footer glued to a line that a page break cut
_MOR_GLUED_FURNITURE = re.compile(
    r"[ \t]*Consejería Jurídica del Poder Ejecutivo del Estado de Morelos\."
    r"(?:[ \t]*Dirección General de Normatividad\.)?(?:[ \t]*Subdirección de Jurismática\.)?"
    r"|[ \t]*Dirección General de Normatividad\.(?:[ \t]*Subdirección de Jurismática\.)?[ \t]*$"
)
_MOR_STAR = re.compile(r"^(\s*(?:ART[ÍI]CULO|Art[íi]culo))\s*\*\s*(?=\d)")
# "ARTÍCULO *1365 PRESCRIPCIÓN ...": the asterisk marks a heading printed without its ".-"
_MOR_STAR_BARE = re.compile(
    r"^(\s*(?:ART[ÍI]CULO|Art[íi]culo)\s*\*\s*\d+(?:\s+(?:Bis|Ter|Quáter))?)\s+(?=[A-ZÁÉÍÓÚÑ]{2})"
)
_MOR_TYPO = re.compile(r"^(\s*)ART[ÍI]ULO(?=\s)")
_MOR_COLON = re.compile(r"^(\s*(?:ART[ÍI]CULO|Art[íi]culo)\s+\d+(?:\s+(?:Bis|Ter))?)\s*:\s")
_MOR_ART1 = re.compile(r"^(?:ART[ÍI]CULO|Art[íi]culo)\s+1(?:o|º|°)?\s*\.?-?\s+(?P<rest>.*)$")
_NOTE_OPEN = r"(?:NOTAS?:|REFORMA (?:SIN )?VIGEN(?:TE|CIA)\s*[.:]-?)"
_MOR_NOTE = re.compile(r"^\s*" + _NOTE_OPEN)
_MOR_GLUED_NOTE = re.compile(r"(?<=\S)[ \t]+(?=" + _NOTE_OPEN + r"(?:\s|$))")
_MOR_NUM = re.compile(r"^\s*(?:ART[ÍI]CULO|Art[íi]culo)\s+(\d+(?:\s+(?:Bis|Ter|Quáter))?)\b")
_MOR_STOP = re.compile(
    r"^\s*(?:(?:ART[ÍI]CULO|Art[íi]culo)\s+\d"
    r"|(?:LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N|DISPOSICI[ÓO]N(?:ES)?|TRANSITORI[AO]S?)\b)"
)


def morelos(lines: list[str]) -> tuple[list[str], int]:
    """Page furniture, heading asterisks, front matter and NOTAS blocks of Morelos' texts."""
    body: list[str] = []
    for ln in lines:
        if ln.strip() in _MOR_FURNITURE:
            continue
        ln = _MOR_GLUED_FURNITURE.sub("", ln)
        ln = _MOR_STAR_BARE.sub(r"\1.- ", _MOR_TYPO.sub(r"\1ARTÍCULO", ln))
        ln = _MOR_COLON.sub(r"\1.- ", _MOR_STAR.sub(r"\1 ", ln))
        body += _MOR_GLUED_NOTE.sub("\n", ln).split("\n")
    first = next(
        (
            i
            for i, ln in enumerate(body)
            if (m := _MOR_ART1.match(ln.strip())) and len(m["rest"]) > 40
        ),
        None,
    )
    if first is None:
        raise SystemExit("no 'Artículo 1' with text found")
    start = first
    while start > 0:  # the headings right above it travel with it
        prev = body[start - 1].strip()
        if not prev or _HEAD.match(prev) or (len(prev) < 60 and not prev.endswith((".", ":", ";"))):
            start -= 1
            continue
        break
    out: list[str] = []
    in_notes = False
    current = None  # the article the notes belong to
    for ln in body[start:]:
        if _MOR_NOTE.match(ln):
            in_notes = True
            continue
        num = _MOR_NUM.match(ln)
        # the wording a note quotes may open with the same heading: still the note
        if in_notes and _MOR_STOP.match(ln) and (num is None or num[1] != current):
            in_notes = False
        if not in_notes:
            if num:
                current = num[1]
            out.append(ln)
    return out, len(lines) - len(out)


# ADR-100: the Congress of Nayarit
_NAY_PAGE = {
    "Poder Legislativo del Estado de Nayarit",
    "Secretaría General",
    "Poder Legislativo del Estado de Nayarit Secretaría General",
}
_NAY_TRANS = re.compile(r"^\s*(?:T R A N S I T O R I O S|ART[ÍI]CULOS TRANSITORIOS:?)\s*$")
_NAY_EDITOR = re.compile(
    r"^NOTA DE EDITOR: A CONTINUACI[ÓO]N,? SE TRANSCRIBEN LOS ART[ÍI]CULOS TRANSITORIOS"
)
_NAY_DECREE_DATE = re.compile(
    r"^P\.\s?O\.\s+\d{1,2}\s+(?:DE\s+)?[A-ZÁÉÍÓÚ]+\s+DE(?:L)?\s+\d{4}\.?\s*$"
)
_NAY_INDEX_HEAD = re.compile(r"^\s*(?:[ÍI]NDICE|[ÍI]ndice|Contenido)\s*$")
_NAY_ARTICLE = re.compile(r"^\s*ART[ÍI]CULO\s+\d", re.I)
# the page header glued inside a sentence ("los habitantes del Poder Legislativo del Estado de
# Nayarit Secretaría General mismo, sean domiciliados")
_NAY_GLUED_PAGE = re.compile(r"\s*Poder Legislativo del Estado de Nayarit\s+Secretaría General\s*")


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.strip().lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def nayarit(lines: list[str]) -> tuple[list[str], int]:
    """Page headers, transitorios headings, the transcribed decrees' transitorios and the index."""
    body = [ln for ln in lines if ln.strip() not in _NAY_PAGE]
    glued = sum(1 for ln in body if _NAY_GLUED_PAGE.search(ln))
    body = [
        _NAY_GLUED_PAGE.sub(" ", ln).strip() if _NAY_GLUED_PAGE.search(ln) else ln for ln in body
    ]
    dotted = [i for i, ln in enumerate(body) if _DOTTED.search(ln)]
    if dotted:
        start = dotted[0]
        if any(_NAY_ARTICLE.match(ln) for ln in body[start:]):
            raise SystemExit("an article after the index: not the trailing index")
        title = _fold(next((ln for ln in body if ln.strip()), ""))
        while start > 0:  # its heading ("INDICE"), the law's title above it and blank lines
            prev = body[start - 1].strip()
            if not prev or _NAY_INDEX_HEAD.match(prev) or _fold(prev) == title:
                start -= 1
                continue
            break
        body = body[:start]
    changed = len(lines) - len(body) + glued
    out: list[str] = []
    editor = False
    for ln in body:
        if _NAY_TRANS.match(ln):
            out.append("TRANSITORIOS")
            changed += 1
            continue
        if _NAY_EDITOR.match(ln.strip()):
            editor = True
        elif editor and _NAY_DECREE_DATE.match(ln.strip()):
            out += ["TRANSITORIOS", ""]
            changed += 2
        out.append(ln)
    return out, changed


_CDMX_DIVISION_ART = re.compile(
    r"^(?P<pre>(?:LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N|DISPOSICIONES|DE)\b[^a-záéíóúñ]*?\S)"
    r"\s+(?P<art>ART[ÍI]CULO\s+\d+(?:\s+[^a-záéíóúñ.\-]*)?)$"
)
# a reform note with the NEXT article's heading glued after it: "... (REFORMADO, G.O. 10 DE
# SEPTIEMBRE DE 2009) ARTICULO 81"
_CDMX_NOTE_ART = re.compile(
    r"^(?P<pre>.*\))\s+(?P<art>ART[ÍI]CULO\s+\d+(?:-?[A-Z]{1,7}|\s+[A-ZÁ]{3,7})?(?:\s+\(.+\))?)$"
)
# a word ending in ".-" or "." after the number is the heading's own suffix ("Octavus.-", "G.-")
_CDMX_SUFFIX = r"(?![^\s.]{1,12}\.\s*-?)"
_CDMX_TITLED = re.compile(
    r"^(ART[ÍI]CULO\s+\d+)\s+(?!(?:BIS|TER|QU[ÁA]TER|QUINTUS|SEXTUS|[A-Z])(?:\s|$))"
    + _CDMX_SUFFIX
    + r"([A-ZÁÉÍÓÚÑ][^a-záéíóúñ]*)$"
)
_CDMX_NOTED = re.compile(r"^(ART[ÍI]CULO\s+\d+(?:\s+(?:BIS|TER|QU[ÁA]TER))?)\s+(\(.+\))\s*$")
# an article heading run into the previous one or into a note, after a sentence end or ")":
# "... ambos efectos. ARTICULO 436 (DEROGADO, ...) ARTICULO 437 (DEROGADO, ...)"
_CDMX_RUN = re.compile(r"(?<=[.)])\s+(?=ART[ÍI]CULO\s+\d+(?![\d.])(?!\s*[o°º]?\.\s*-))")
_CDMX_RUN_DIVISION = re.compile(
    r"(?<=[.)])\s+(?=(?:LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N)\s+[IVXLC]+(?:\s|$))"
)
_CDMX_DIVISION_START = re.compile(r"^(?:LIBRO|T[ÍI]TULO|CAP[ÍI]TULO|SECCI[ÓO]N)(?=\s|$)")
_CDMX_AFTER_DIVISION = re.compile(r"(?<=\S)\s+(?=ART[ÍI]CULO\s+\d+(?![\d.])(?!\s*[o°º]?\.\s*-))")
_CDMX_TEXTED = re.compile(
    r"^(ART[ÍI]CULO\s+\d+(?:\s+(?:BIS|TER|QU[ÁA]TER))?)\s+"
    r"(?!(?i:bis|ter|qu[áa]ter|quintus|sextus|sexties)(?![a-z]))"
    + _CDMX_SUFFIX
    + r"([A-ZÁÉÍÓÚ¿][a-záéíóúñ].*)$"
)
_CDMX_PAGE = "CONSEJERÍA JURÍDICA Y DE SERVICIOS LEGALES"
_CDMX_TITLE = re.compile(
    r"^C[ÓO]DIGO [A-ZÁÉÍÓÚÑ ]+ (?:DE LA CIUDAD DE M[ÉE]XICO|PARA EL DISTRITO FEDERAL)$"
)
_CDMX_TRANS_HEAD = re.compile(r"^ART[ÍI]CULOS\s+TRANSITORIOS:?$")
_CDMX_EDITOR = re.compile(
    r"^N\.\s?DE\s?E\.\s+A\s+CONTINUACI[ÓO]N,?\s+SE\s+TRANSCRIBEN\s+LOS\s+ART[ÍI]CULOS\s+TRANSITORIOS"
)
_CDMX_DECREE_DATE = re.compile(
    r"^(?:D\.\s?O\.\s?F\.|G\.\s?O\.(?:\s?D\.\s?F\.|\s?C\.?\s?D\.?\s?M\.?\s?X\.?)?)\s+"
    r"\d{1,2}(?:o\.)?\s+DE\s+[A-ZÁÉÍÓÚ]+\s+DE(?:L)?\s+\d{4}\.?$"
)
_CDMX_TRANS_TITLED = re.compile(r"^TRANSITORIOS?\s+(?:DEL|DE\s+LA|DE\s+LOS)\b")
_CDMX_TRANS_GLUED = re.compile(r"^(.*\.)\s+(TRANSITORIOS?\s+DEL\s+DECRETO\b.*)$")


def cdmx(lines: list[str]) -> tuple[list[str], int]:
    """Headings without ".-", and every decree's transitorios as a block of their own."""
    out: list[str] = []
    changed = 0
    trans = editor = False

    def opened() -> bool:  # a "TRANSITORIOS" heading already opens this decree's block
        prev = [x.strip() for x in out if x.strip()][-2:]
        if not prev:
            return False
        if prev[-1] == "TRANSITORIOS":
            return True
        dated = len(prev) == 2 and bool(_CDMX_DECREE_DATE.match(prev[1]))
        return dated and prev[0] == "TRANSITORIOS"

    title: str | None = None
    for ln in lines:
        s = ln.strip()
        if s == _CDMX_PAGE:  # the Consejería's page header
            changed += 1
            continue
        # the code's own title, printed again on its table pages (Código Fiscal: 38 times, inside
        # sentences of the predial and water tariffs): only its first line is kept
        if title is None and _CDMX_TITLE.match(s):
            title = s
        elif title is not None and s == title:
            changed += 1
            continue
        if s.startswith(_CDMX_PAGE + " "):
            s = ln = s[len(_CDMX_PAGE) + 1 :]
            changed += 1
        marker = (
            s == "TRANSITORIOS"
            or _CDMX_TRANS_HEAD.match(s)
            or _CDMX_EDITOR.match(s)
            or _CDMX_TRANS_TITLED.match(s)
        )
        if not trans and not marker:
            pieces = [p for x in _CDMX_RUN.split(s) for p in _CDMX_RUN_DIVISION.split(x)]
            pieces = [
                p
                for x in pieces
                for p in (_CDMX_AFTER_DIVISION.split(x) if _CDMX_DIVISION_START.match(x) else [x])
            ]
            if len(pieces) > 1:
                changed += len(pieces) - 1
            for i, piece in enumerate(pieces):
                m = _CDMX_DIVISION_ART.match(piece) or _CDMX_NOTE_ART.match(piece)
                if m:
                    out += [m["pre"], ""]
                    piece = m["art"]
                    changed += 1
                m = (
                    _CDMX_TITLED.match(piece)
                    or _CDMX_NOTED.match(piece)
                    or _CDMX_TEXTED.match(piece)
                )
                if m:
                    out += [m[1], "", m[2]]
                    changed += 1
                elif len(pieces) > 1 or piece != s:
                    out.append(piece)
                else:
                    out.append(ln)
                if i < len(pieces) - 1:
                    out.append("")
            continue
        if _CDMX_TRANS_HEAD.match(s):
            out.append("TRANSITORIOS")
            trans = True
            changed += 1
            continue
        if s == "TRANSITORIOS":
            trans = True
        elif _CDMX_EDITOR.match(s):
            trans = editor = True
        elif _CDMX_TRANS_TITLED.match(s):
            if not opened():
                out += ["TRANSITORIOS", ""]
                changed += 1
            trans = True
        elif trans and (m := _CDMX_TRANS_GLUED.match(s)):
            out += [m[1], "", "TRANSITORIOS", "", m[2]]
            changed += 1
            continue
        elif editor and _CDMX_DECREE_DATE.match(s) and not opened():
            out += ["TRANSITORIOS", ""]
            changed += 1
        out.append(ln)
    return out, changed


_GLUED_CAND = re.compile(
    r"[ \t]+(?=(?:Art(?:ículo|iculo|\.)|ART[IÍ]CULO)[ \t]*\d+(?:[ \t]*[oº°])?"
    r"(?:[ \t-]*(?:Bis|Ter|Qu[aá]ter|[A-Z]))?"
    r"\b[ \t]*\.(?:[ \t]*-)?[ \t]*(?:[A-ZÁÉÍÓÚÑ(\"“]|$))"
)
# the word before a cross-reference ("conforme al Artículo 75.", "la fracción V del Artículo 203.")
_REF_WORD = re.compile(
    r"(?:^|\s)(?:el|al|del|en|y|o|e|u|los|las|la|lo|que|por|a|de|conforme|este|esta|dicho|dicha|"
    r"citado|citada|presente|mismo|misma|su|sus|con|según|segun|refiere|previsto|prevista|"
    r"establecido|señalado|indicado|mencionado|fracción|fracciones|párrafo|inciso|reforma|"
    r"reforman|adiciona|adicionan|deroga|derogan|tercero|segundo|cuarto|primero|último)$",
    re.IGNORECASE,
)


def glued_articles(lines: list[str]) -> tuple[list[str], int]:
    """A mixed-case "Artículo N." heading glued after a division name, a reform note or a repealed
    article is put on its own line; never after a word that introduces a cross-reference."""
    out: list[str] = []
    n = 0
    for line in lines:
        cut = [0]
        for m in _GLUED_CAND.finditer(line):
            before = line[cut[-1] : m.start()]
            if not before.strip() or _REF_WORD.search(before):
                continue
            # a note on the heading's own line is the grammar's to read
            if re.fullmatch(r"\s*\([^()]*\)\s*", before):
                continue
            cut.append(m.start())
        parts = [line[a:b].strip() for a, b in itertools.pairwise([*cut, len(line)])]
        n += len(parts) - 1
        out.extend(parts if len(parts) > 1 else [line])
    return out, n


_VER_HEADER = re.compile(
    r"H\. CONGRESO DEL ESTADO DE VERACRUZ Secretaría General Coordinación de Investigaciones "
    r"Legislativas Última Actualización[^0-9]{0,30}\d{1,2} DE [A-ZÁÉÍÓÚ]+ DE \d{4}"
)
_VER_HEADING = re.compile(
    r"^(ART[IÍ]CULO\s+\d+(?:\s*[°º])?(?:\s+(?:BIS|TER|QU[AÁ]TER|Bis|Ter|Qu[aá]ter))?)"
    r"\s+(?=[A-ZÁÉÍÓÚÑ(\"“])"
)
_VER_TRANS = re.compile(r"^((?:ART[IÍ]CULOS\s+)?TRANSITORIOS?)[.:]?\s+(?=\S)")


def veracruz(lines: list[str]) -> tuple[list[str], int]:
    """Page headers dropped (the first kept as line 1), headings put on their own line."""
    first = _VER_HEADER.search(lines[0]) if lines else None
    if first is None:
        raise SystemExit("veracruz: the first line holds no Congress header")
    title = lines[0][: first.start()].strip()
    header = re.compile(rf"[ \t]*{re.escape(title)}[ \t]+{_VER_HEADER.pattern}[ \t]*")
    out: list[str] = [lines[0][: first.end()].strip()]
    rest = [lines[0][first.end() :].strip(), *lines[1:]]
    n = 0
    for line in rest:
        line, k = header.subn(" ", line)
        n += k
        line = line.strip()
        for rule in (_VER_TRANS, _VER_HEADING):
            m = rule.match(line)
            if m:
                out.append(m.group(1))
                line = line[m.end() :]
                n += 1
        out.append(line)
    return out, n


_SLP_FIXES = (
    # a heading word with its accent lost by the PDF's encoding ("ARTCULO 188")
    (re.compile(r"^ARTCULO(?=\s)"), "ARTÍCULO"),
    # "ART 40.- (DEROGADO ...)": the abbreviation without its period
    (re.compile(r"^ART\s+(?=\d+\s*\.-)"), "ART. "),
    # "ART.- 567.- (DEROGADO ...)": a stray ".-" after the word
    (re.compile(r"^ART\.-\s*(?=\d+\s*\.-)"), "ART. "),
    # "ART.2502·.-Las asociaciones": a middle dot before the period, no space after
    (re.compile(r"^ART\.\s*(\d+)\s*·\s*\.-\s*"), r"ART. \1.- "),
)


def slp(lines: list[str]) -> tuple[list[str], int]:
    """San Luis Potosí's Congress files: the text layer writes accents as base letter + combining
    mark (an "ARTÍCULO" with a decomposed Í is not a heading for the grammar), and a few headings
    lose a letter or a period. Composed form first; then only those headings change."""
    out: list[str] = []
    n = 0
    for line in lines:
        fixed = unicodedata.normalize("NFC", line)
        n += fixed != line
        for pattern, repl in _SLP_FIXES:
            fixed, k = pattern.subn(repl, fixed, count=1)
            n += k
        out.append(fixed)
    return out, n


# michoacan (2026-12-10): the Congress of Michoacán prints the code's own transitorios under a
# letter-spaced "T R A N S I T O R I O S", then an editor's note ("[N. DE E. A CONTINUACIÓN SE
# TRANSCRIBEN LOS ARTÍCULOS TRANSITORIOS ...]") and each later decree's transitorios after a bare
# "P.O. 8 DE ABRIL DE 2016." line, with no heading of their own: without one, every decree's
# "ÚNICO." / "PRIMERO." stays text of the code's last article. Once, a heading is printed in the
# plural ("Artículos 956. Queda prohibido ..."). Only those lines change (Código Familiar).
_MICH_TRANS = re.compile(r"^\s*T R A N S I T O R I O S\s*$")
_MICH_EDITOR = re.compile(
    r"^\[N\. DE E\. A CONTINUACI[ÓO]N,? SE TRANSCRIBEN LOS ART[ÍI]CULOS TRANSITORIOS"
)
_MICH_PLURAL = re.compile(r"^Art[ií]culos(?=\s+\d+\.\s+[A-ZÁÉÍÓÚ])")


def michoacan(lines: list[str]) -> tuple[list[str], int]:
    """Transitorios headings of the code and of each transcribed decree; a plural heading."""
    out: list[str] = []
    changed = 0
    editor = False
    for ln in lines:
        if _MICH_TRANS.match(ln):
            out.append("TRANSITORIOS")
            changed += 1
            continue
        if _MICH_EDITOR.match(ln.strip()):
            editor = True
        elif editor and _NAY_DECREE_DATE.match(ln.strip()):
            out += ["TRANSITORIOS", ""]
            changed += 2
        new = _MICH_PLURAL.sub("Artículo", ln)
        changed += new != ln
        out.append(new)
    return out, changed


# oaxaca (ADR-121): the Congress of Oaxaca, read from the PDF's text layer in its own mode
# (scripts/corpus/pdf_text_layer.py --source oaxaca, which drops the page header). Transitorios
# headings come as "ARTICULOS TRANSITORIOS", "TRANSITORIOS:" or "T R A N S I T O R I O S"; after the
# editor's note ("N. DE E. A CONTINUACION SE TRANSCRIBEN LOS ARTICULOS TRANSITORIOS ...") each
# decree starts at its "P.O. 31 DE DICIEMBRE DE 1949." line and only some print a heading of their
# own, after that line: the block opens at the date line and the decree's own heading, when it
# follows before any item, is not repeated. A few repealed headings lose their period ("Artículo
# 280 Se deroga.", "Artículo 270 Derogado.") and one numeral is printed as a letter
# ("Artículo l°.-").
_OAX_TRANS = re.compile(
    r"^\s*(?:ART[ÍI]CULOS\s+TRANSITORIOS|TRANSITORIOS?|T R A N S I T O R I O(?: S)?)\s*:?\s*$"
)
_OAX_EDITOR = re.compile(
    r"^N\.\s?DE\s?E\.\s+A\s+CONTINUACI[ÓO]N,?\s+SE\s+TRANSCRIBEN\s+(?:[ÚU]NICAMENTE\s+)?LOS\s+"
    r"ART[ÍI]CULOS\s+TRANSITORIOS",
    re.IGNORECASE,
)
_OAX_DECREE_DATE = re.compile(
    r"^P\.\s?O\.\s+(?:EXTRA\s+)?(?:DEL?\s+)?\d{1,2}\s+(?:DE\s+)?[A-ZÁÉÍÓÚ]+\s+DE(?:L)?\s+\d{4}\.?\s*$",
    re.IGNORECASE,
)
_OAX_ITEM = re.compile(
    r"^(?:(?:ART[ÍI]CULO|Art[íi]culo)\s+)?(?:[ÚU]NICO|PRIMERO|[ÚU]nico|Primero|\d)", re.IGNORECASE
)
_OAX_REPEALED = re.compile(r"^(Art[íi]culo \d+)(?= (?:Se deroga|Derogado)\.?\s*$)")
# "CAPITULO I De las acciones Artículo l°.- El ejercicio ...": its own line, with a numeral
_OAX_LETTER_ONE = re.compile(r"^(?:(?P<pre>.*\S)\s+)?Art[íi]culo l°\.-")


def oaxaca(lines: list[str]) -> tuple[list[str], int]:
    """Transitorios headings, one block per transcribed decree, two kinds of broken heading."""
    out: list[str] = []
    changed = 0
    editor = False
    fresh = False  # a block opened at a decree's date line, with no item yet
    for ln in lines:
        s = ln.strip()
        if _OAX_TRANS.match(s):
            if editor and fresh:  # the decree's own heading after its date line
                changed += 1
                continue
            changed += s != "TRANSITORIOS"
            out.append("TRANSITORIOS")
            fresh = editor
            continue
        if _OAX_EDITOR.match(s):
            editor = True
        elif editor and _OAX_DECREE_DATE.match(s):
            out += ["TRANSITORIOS", ""]
            changed += 1
            fresh = True
        elif fresh and _OAX_ITEM.match(s):
            fresh = False
        new = _OAX_REPEALED.sub(r"\1.-", ln)
        m = _OAX_LETTER_ONE.match(new)
        if m:
            if m["pre"]:
                out += [m["pre"], ""]
            new = "Artículo 1°.-" + new[m.end() :]
        changed += new != ln
        out.append(new)
    return out, changed


RULES = {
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
    "morelos": morelos,
    "nayarit": nayarit,
    "cdmx": cdmx,
    "veracruz": veracruz,
    "glued-articles": glued_articles,
    "slp": slp,
    "michoacan": michoacan,
    "oaxaca": oaxaca,
}


def apply(rules: tuple[str, ...], text: str) -> str:
    """ADR-111: the declared rules of a source, in order, over a text (what the watcher runs after
    parsing; the same functions the command line applies when a person prepares a file)."""
    lines = text.lstrip("\ufeff").splitlines()  # the command line reads files as utf-8-sig
    for name in rules:
        lines, _ = RULES[name](lines)
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="prep_mx_state_text")
    ap.add_argument(
        "rule",
        choices=sorted(RULES),
    )
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    lines = a.src.read_text(encoding="utf-8-sig").splitlines()
    rule = RULES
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
        "morelos": "page-furniture, front-matter and note lines dropped",
        "nayarit": "lines dropped or added (page headers, index, transitorios headings)",
        "cdmx": "headings split or transitorios headings added",
        "veracruz": "page headers dropped or headings split",
        "glued-articles": "glued article headings put on their own line",
        "slp": "accents composed and broken headings restored",
        "michoacan": "transitorios headings added or a plural heading restored",
        "oaxaca": "transitorios headings added, dropped or restored, or broken headings fixed",
    }[a.rule]
    sys.stderr.write(f"{a.src.name}: {n} {what}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
