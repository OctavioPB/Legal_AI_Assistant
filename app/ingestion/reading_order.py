"""Reading-order repair for Docling's output (ADR-063).

Docling's layout model sometimes reads a page's blocks out of order. Measured on the CPF of
2026-11-13 (diputados.gob.mx PDF, page 7): art. 13's fracciones VI-VIII came right after art. 12's
text, then art. 14, then "CAPITULO III ... Artículo 13 ... I-V", so the grammar stored VI-VIII
under art. 12. The PDF's own text layer has the right order on that page.

The repair keeps Docling's paragraphs and clean-up and only REORDERS them, and only where the
article numbers of the body go backwards (a heading lower than one already seen, before the
transitorios). Inside that window each paragraph is placed by where its text appears in the text
layer; short lines (reform notes, labels) travel with the paragraph before them. The repaired
window is kept only if its article numbers are then in order; otherwise the text is left as Docling
gave it and the break is reported. A document without breaks is returned unchanged, byte for byte.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from collections.abc import Sequence

# A heading starts with a CAPITAL "Artículo" (a wrapped reference "artículo 539, ..." is not one)
HEADING = re.compile(r"^\s*(?:[-•]\s*)?(?:Art[íi]culo|ART[ÍI]CULO)\s+(\d+)\s*(?:o\b\.?|°|º)?")
FRACCION = re.compile(r"^\s*(?:[-•]\s*)?([IVXLC]+)\s*\.\s*-")
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
TRANSITORIOS = re.compile(r"^\s*(?:ART[ÍI]CULOS?\s+)?TRANSITORIOS?\b")
MIN_KEY = 30  # a line shorter than this is placed with the line before it
# A misread page spans tens of lines (CPF art. 12-14: about 40). A wider "window" is a quoted
# article inside a note or a decree list after the body, never a reading-order break.
MAX_WINDOW = 120
KEY_CHARS = 60


def _fold(t: str) -> str:
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"[­​]", "", t)
    return re.sub(r"[^\w]+", " ", t).strip()


def headings(lines: Sequence[str]) -> list[tuple[int, int]]:
    """(line index, article number) of the body's article headings, up to the first transitorios."""
    out: list[tuple[int, int]] = []
    for i, line in enumerate(lines):
        if TRANSITORIOS.match(line):
            break
        m = HEADING.match(line)
        if m:
            out.append((i, int(m.group(1))))
    return out


def _roman(s: str) -> int:
    total = 0
    for a, b in zip(s, [*s[1:], ""], strict=True):
        v = _ROMAN[a]
        total += -v if b and _ROMAN[b] > v else v
    return total


def orphan_fracciones(lines: Sequence[str], start: int, end: int) -> bool:
    """True if an article in lines[start:end] has fracciones that do not run I, II, III...: the
    signature of text read under the wrong heading (art. 12 holding VI-VIII and no I)."""
    hs = [i for i, _ in headings(lines) if start <= i < end]
    for a, b in zip(hs, [*hs[1:], end], strict=True):
        nums = [_roman(m.group(1)) for x in lines[a + 1 : b] if (m := FRACCION.match(x))]
        if nums and (nums[0] != 1 or any(y != x + 1 for x, y in itertools.pairwise(nums))):
            return True
    return False


def breaks(lines: Sequence[str]) -> list[int]:
    """Positions (in `headings`) whose number is lower than one already seen AND whose window holds
    an article with orphan fracciones. A heading merely out of order (a repealed one-liner, a whole
    article placed late) leaves every line under its own heading and is not a break."""
    hs = headings(lines)
    seen = 0
    out: list[int] = []
    for k, (_, n) in enumerate(hs):
        if n < seen:
            s, e = _window(hs, k, len(lines))
            if e - s <= MAX_WINDOW and orphan_fracciones(lines, s, e):
                out.append(k)
        seen = max(seen, n)
    return out


def _window(hs: list[tuple[int, int]], k: int, n_lines: int) -> tuple[int, int]:
    """Lines from the last heading before the break with a lower number, to the first heading after
    it with a number above everything seen before it (exclusive)."""
    low = hs[k][1]
    top = max(n for _, n in hs[:k])
    start = next((hs[j][0] for j in range(k - 1, -1, -1) if hs[j][1] < low), hs[0][0])
    end = next((hs[j][0] for j in range(k + 1, len(hs)) if hs[j][1] > top), n_lines)
    return start, end


def _place(lines: list[str], layer: str) -> list[str] | None:
    """The window's lines sorted by their position in the text layer (None: too few anchors)."""
    keys = [_fold(x)[:KEY_CHARS] for x in lines]
    first = next((k for k in keys if len(k) >= MIN_KEY), None)
    if first is None:
        return None
    base = layer.find(first)
    if base < 0:
        return None
    used: set[int] = set()
    found: list[int] = []
    for key in keys:  # pass 1: long lines, in order of the layer from the window's first anchor
        p = -1
        if len(key) >= MIN_KEY:
            p = layer.find(key, base)
            while p in used and p >= 0:
                p = layer.find(key, p + 1)
        if p >= 0:
            used.add(p)
        found.append(p)
    anchors = [p for p in found if p >= 0]
    if len(anchors) < 2:
        return None
    lo, hi = min(anchors), max(anchors) + KEY_CHARS
    span = layer[lo:hi]
    for i, key in enumerate(
        keys
    ):  # pass 2: a short line (a heading) found ONCE in the window's span
        if found[i] < 0 and key and len(key) < MIN_KEY and span.count(key) == 1:
            found[i] = lo + span.find(key)
    pos: list[float] = []
    for i, p in enumerate(found):
        # an unplaced line travels with the line before it
        pos.append(float(p) if p >= 0 else (pos[-1] if pos else float(base)) + 1e-3 * (i + 1))
    order = sorted(range(len(lines)), key=lambda i: (pos[i], i))
    return [lines[i] for i in order]


def repair(text: str, layer_text: str) -> tuple[str, list[str]]:
    """Returns the text (unchanged when there is no break) and one report line per break."""
    lines = text.split("\n")
    report: list[str] = []
    if not breaks(lines):
        return text, report
    layer = _fold(layer_text)
    skipped: set[str] = set()  # the heading lines of breaks left as they were
    for _ in range(200):  # one window per pass; a repaired window can uncover the next break
        hs = headings(lines)
        todo = [k for k in breaks(lines) if lines[hs[k][0]] not in skipped]
        if not todo:
            break
        k = todo[0]
        s, e = _window(hs, k, len(lines))
        placed = _place(lines[s:e], layer)
        label = f"art. {hs[k][1]} after art. {max(n for _, n in hs[:k])}"
        if placed is None or breaks(placed) or placed == lines[s:e]:
            # ADR-109: a window already in the text layer's order is not a reading-order break (a
            # misnumbered heading printed so in the source, "Artículo 326 (sic)"); repairing it
            # again looped 200 times with no change.
            report.append(f"reading order: {label} not repaired (the text layer gave no order)")
            skipped.add(lines[hs[k][0]])
            continue
        lines[s:e] = placed
        report.append(f"reading order: {label} repaired from the text layer ({e - s} lines)")
    return "\n".join(lines), report
