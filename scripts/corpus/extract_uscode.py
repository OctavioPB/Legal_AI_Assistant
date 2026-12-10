"""The official United States Code (USLM XML) -> the California dump format the US grammar reads.

    uv run python -I scripts/corpus/extract_uscode.py <usc.xml> <out.txt> \
        --select /us/usc/t8/ch12 [...]

Source (data/corpus/MANIFEST.md): the Office of the Law Revision Counsel's release points,
uscode.house.gov/download, one zip of USLM XML per title (and per appendix, for the federal rules of
procedure and evidence). `--select` takes identifier prefixes: a chapter, subchapter, part,
subtitle, or a body of court rules (`/us/usc/t28a/courtRules/Civil`).

Output shape (app/ingestion/normalizer_us.py):

    Division - Title 8. Part - Chapter 12. Article -
    § 1101. Definitions
    (a) As used in this chapter—
    (1) The term "administrator" means ...
    Rule 4. Summons                      <- a court rule (the grammar reads "Rule N." too)

Levels the grammar types are written on their own line: subsection (a), paragraph (1),
subparagraph (A), clause (i). Deeper levels (subclause (I), item (aa), ...) and table rows are
indented, so the normalizer joins them to their parent's line: nothing is typed at a wrong depth.
Notes, source credits and editorial notes are not statute text and are dropped, as the California
extraction drops history notes. Standard library only.
"""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "{http://xml.house.gov/schemas/uslm/1.0}"
LEVELS = {"subsection": 0, "paragraph": 1, "subparagraph": 2, "clause": 3}
DEEPER = {"subclause", "item", "subitem", "subsubitem"}
SKIP = {"notes", "note", "sourceCredit", "toc", "meta", "editorialNote"}
INLINE_TEXT = {"chapeau", "content", "continuation", "text", "p"}


def tag(el: ET.Element) -> str:
    return el.tag.replace(NS, "")


def flat(el: ET.Element) -> str:
    """The element's text without notes, on one line."""
    out: list[str] = []

    def walk(e: ET.Element) -> None:
        if tag(e) in SKIP:
            return
        if e.text:
            out.append(e.text)
        for c in e:
            walk(c)
            if c.tail:
                out.append(c.tail)

    walk(el)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def table_rows(t: ET.Element) -> list[str]:
    rows = []
    for tr in t.iter():
        if tag(tr) == "tr":
            cells = [flat(c) for c in tr if tag(c) in ("td", "th")]
            if any(cells):
                rows.append(" | ".join(cells))
    return rows


class Writer:
    def __init__(self, title: str) -> None:
        self.title = title
        self.lines: list[str] = []
        self.chapter: str | None = None

    def heading(self, chapter: str) -> None:
        if chapter != self.chapter:
            self.lines.append("")
            self.lines.append(f"Division - Title {self.title}. Part - Chapter {chapter}. Article -")
            self.chapter = chapter

    def body(self, el: ET.Element) -> None:
        """Text children of a level (chapeau, content, continuation, tables) and its sub-levels."""
        for c in el:
            t = tag(c)
            if t in SKIP or t in ("num", "heading"):
                continue
            if t in LEVELS:
                self.level(c)
            elif t in DEEPER:
                self.level(c, deep=True)
            elif t == "table" or (t == "layout"):
                self.lines += ["    " + r for r in table_rows(c)]
            elif t in INLINE_TEXT or t == "quotedContent":
                txt = flat(c)
                if txt:
                    # indented: the normalizer joins it to the line of the level it belongs to
                    self.lines.append("    " + txt)

    def level(self, el: ET.Element, deep: bool = False) -> None:
        num = el.find(f"{NS}num")
        head = el.find(f"{NS}heading")
        label = (num.text or "").strip() if num is not None else ""
        lead = " ".join(x for x in (label, flat(head) if head is not None else "") if x)
        self.lines.append(("    " if deep else "") + lead)
        self.body(el)

    def section(self, el: ET.Element) -> None:
        num = el.find(f"{NS}num")
        head = el.find(f"{NS}heading")
        # the Code writes "2000e–2" with an en dash; the grammar and US citation style, a hyphen
        raw = ((num.get("value") if num is not None else "") or "").replace("–", "-")
        heading = flat(head) if head is not None else ""
        if tag(el) == "courtRule":
            raw = raw or re.sub(r"[^0-9.]", "", (num.text or ""))
            self.lines.append(f"Rule {raw}. {heading}".rstrip())
        else:
            status = el.get("status")
            if status in ("repealed", "transferred", "omitted") and not heading:
                heading = status.capitalize()
            self.lines.append(f"§ {raw}. {heading}".rstrip())
        self.body(el)


def chapter_of(el: ET.Element, ancestors: list[ET.Element]) -> str:
    for a in reversed(ancestors):
        if tag(a) in ("chapter", "courtRules", "subtitle", "part"):
            n = a.find(f"{NS}num")
            h = a.find(f"{NS}heading")
            v = (n.get("value") if n is not None else None) or flat(h if h is not None else a)
            return re.sub(r"\s+", "_", v.strip())[:20]
    return "-"


def extract(xml_path: Path, selects: list[str], title: str) -> str:
    root = ET.parse(xml_path).getroot()
    w = Writer(title)
    found = 0

    def walk(e: ET.Element, ancestors: list[ET.Element], inside: bool) -> None:
        nonlocal found
        ident = e.get("identifier") or ""
        here = inside or any(ident == s or ident.startswith(s + "/") for s in selects)
        t = tag(e)
        if t in ("section", "courtRule") and here:
            w.heading(chapter_of(e, ancestors))
            w.section(e)
            found += 1
            return
        if t in SKIP:
            return
        for c in e:
            walk(c, [*ancestors, e], here)

    walk(root, [], False)
    if not found:
        raise SystemExit(f"nothing selected by {selects} in {xml_path}")
    sys.stderr.write(f"{xml_path.name}: {found} sections\n")
    return "\n".join(w.lines).strip() + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="extract_uscode")
    ap.add_argument("xml", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--select", action="append", required=True, help="identifier prefix")
    ap.add_argument("--title", required=True, help="title number for the heading line, e.g. 8")
    a = ap.parse_args(argv)
    a.out.write_text(extract(a.xml, a.select, a.title), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
