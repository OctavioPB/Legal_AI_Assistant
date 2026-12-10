"""The US Constitution (National Archives transcriptions) -> the US grammar's format.

    uv run python -I scripts/corpus/extract_us_constitution.py <dir with the three pages> <out.txt>

Source (data/corpus/MANIFEST.md): archives.gov/founding-docs, three pages: the Constitution's
transcription, the Bill of Rights' transcription (the twelve articles Congress proposed in 1789;
"Article the third" to "Article the twelfth" were ratified as Amendments I to X, "Article the
second" as Amendment XXVII in 1992 and is taken from the amendments page, "Article the first" was
never ratified and is left out) and Amendments XI to XXVII.

Output (app/ingestion/normalizer_us.py, ADR-095):

    Art. I, § 1. All legislative Powers herein granted ...
    Amend. I. Congress shall make no law ...          <- an amendment without sections
    Amend. XIV, § 1. All persons born or naturalized ...

The Archives' editorial notes ("Note: ...") are not constitutional text and are dropped. Standard
library only.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
ORDINAL = {
    "third": 1, "fourth": 2, "fifth": 3, "sixth": 4, "seventh": 5, "eighth": 6, "ninth": 7,
    "tenth": 8, "eleventh": 9, "twelfth": 10,
}  # fmt: skip


def blocks(path: Path) -> list[tuple[str, str]]:
    s = path.read_text(encoding="utf-8")
    s = s[s.find("<h1") :]
    out = []
    for tag, inner in re.findall(r"<(h[1-4]|p)[^>]*>(.*?)</\1>", s, re.S):
        t = html.unescape(re.sub(r"<[^>]+>", "", inner))
        t = re.sub(r"\s+", " ", t).strip()
        if t:
            out.append((tag, t))
    return out


def body(src: Path) -> list[str]:
    lines: list[str] = []
    art = None
    pending: str | None = None
    started: set[str] = set()
    for tag, t in blocks(src / "constitution-transcript.html"):
        if t.startswith("Note:") or tag == "h1":
            continue
        m = re.match(r"Article\.?\s+([IVX]+)\.?$", t)
        if m:
            art, pending = m[1], None
            continue
        m = re.match(r"Section\.?\s+(\d+)\.?$", t)
        if m and art:
            pending = f"Art. {art}, § {m[1]}."
            continue
        if art is None:
            if t.startswith("We the People"):
                lines.append(t)  # the Preamble: loose text before Article I
            continue
        if pending:
            lines.append(f"{pending} {t}")
            pending = None
        elif art in ("V", "VI", "VII") and art not in started:
            lines.append(f"Art. {art}. {t}")  # Articles V-VII have no sections
        elif art == "VII":
            break  # after its one paragraph: the attestation and the signatures, not text
        else:
            lines.append("    " + t)  # another paragraph of the same section
        started.add(art)
    return lines


def bill_of_rights(src: Path) -> list[str]:
    lines = []
    for _tag, t in blocks(src / "bill-of-rights-transcript.html"):
        m = re.match(r"Article the (\w+)\.*\s*(.*)$", t)
        if m and m[1] in ORDINAL:
            lines.append(f"Amend. {ROMAN[ORDINAL[m[1]]]}. {m[2]}")
    return lines


def later_amendments(src: Path) -> list[str]:
    lines: list[str] = []
    amend = None
    pending: str | None = None
    for tag, t in blocks(src / "amendments-11-27.html"):
        if t.startswith("Note:") or tag == "h1":
            continue
        m = re.match(r"AMENDMENT\s+([XVI]+)$", t)
        if m:
            amend, pending = m[1], f"Amend. {m[1]}."
            continue
        m = re.match(r"Section\.?\s+(\d+)\.?$", t)
        if m and amend:
            pending = f"Amend. {amend}, § {m[1]}."
            continue
        if amend is None or tag.startswith("h"):
            continue
        if re.match(r"(Passed by Congress|Originally proposed)", t):
            continue  # the Archives' dates of passage and ratification
        if amend == "XXVII" and not pending:
            break  # the page's footer follows the last amendment
        if pending:
            lines.append(f"{pending} {t}")
            pending = None
        else:
            lines.append("    " + t)
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="extract_us_constitution")
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    head = "Division - Title - Part - Chapter - Article -"
    text = "\n".join([head, *body(a.src), *bill_of_rights(a.src), *later_amendments(a.src)])
    a.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    sys.stderr.write(f"{a.out.name}: {text.count(chr(10)) + 1} lines\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
