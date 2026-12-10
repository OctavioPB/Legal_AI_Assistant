"""The Florida Constitution (Online Sunshine, one page) -> the US grammar's format (ADR-095).

    uv run python -I scripts/corpus/extract_fl_constitution.py <page.html> <out.txt>

Source (data/corpus/MANIFEST.md): www.leg.state.fl.us/statutes/index.cfm?submenu=3, the whole
Constitution in one page; each section is a <div class="Section"> anchored "A1S02" (Article I,
Section 2). Output: "Art. I, § 2. Basic rights.— All natural persons ...", subsections "(a)" on
their own line. History notes ("History.—") are not text and are dropped. Standard library only.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]


def text(fragment: str) -> str:
    fragment = re.sub(r'<div class="History">.*?</div>', "", fragment, flags=re.S)
    fragment = re.sub(
        r'<(?:div|span) class="(?:Subsection|Paragraph|SubParagraph)"', "\n\\g<0>", fragment
    )
    t = html.unescape(re.sub(r"<[^>]+>", "", fragment))
    lines = [re.sub(r"[ \t\u2003\xa0]+", " ", ln).strip() for ln in t.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="extract_fl_constitution")
    ap.add_argument("page", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    s = a.page.read_text(encoding="utf-8", errors="replace")
    out = ["Division - Title - Part - Chapter - Article -"]
    parts = re.split(r'(?=<div class="Section"><span class="SectionNumber"><a name="A\d+S)', s)
    for p in parts[1:]:
        m = re.match(
            r'<div class="Section"><span class="SectionNumber"><a name="A(\d+)S(\d+[a-z]?)">', p
        )
        if not m:
            continue
        art, sec = ROMAN[int(m[1])], m[2].lstrip("0")
        body = text(
            p.split('<div class="Section">', 2)[1] if p.count('<div class="Section">') > 1 else p
        )
        body = re.sub(r"^SECTION\s+\d+[a-z]?\.\s*", "", body)
        out.append(f"Art. {art}, § {sec}. {body}")
    a.out.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    sys.stderr.write(f"{a.out.name}: {len(out) - 1} sections\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
