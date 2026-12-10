"""The California Constitution from the official leginfo bulk dump -> the US grammar's format.

    PYTHONPATH=. uv run python scripts/corpus/extract_ca_constitution.py \
        <pubinfo_YYYY.zip> <out.txt>

`app/ingestion/leginfo.extract_code` keys sections by their number, which is right for a code and
wrong for a constitution: every article restarts at "SEC. 1.". Here a section is keyed by
(article, section), the version in force on `--today` is chosen the same way, and each section is
written with its article (ADR-095):

    Art. I, § 1. All people are by nature free and independent ...
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from datetime import date

from app.ingestion.leginfo import _clean, _natural, _paragraphs

ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def roman(s: str) -> int:
    total, prev = 0, 0
    for ch in reversed(s.upper()):
        v = ROMAN.get(ch, 0)
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="extract_ca_constitution")
    ap.add_argument("zip")
    ap.add_argument("out")
    ap.add_argument("--today", default=date.today().isoformat())
    a = ap.parse_args(argv)
    z = zipfile.ZipFile(a.zip)
    rows: dict[tuple[str, str], list[list[str]]] = {}
    for raw in z.read("LAW_SECTION_TBL.dat").split(b"\n"):
        c = raw.decode("utf-8", errors="replace").split("\t")
        if len(c) >= 16 and _clean(c[1]) == "CONS" and _clean(c[15]) == "Y":
            art = (_clean(c[12]) or "").strip()
            rows.setdefault((art, _clean(c[2]) or ""), []).append(c)
    chosen = []
    for key, versions in rows.items():
        ok = [v for v in versions if (_clean(v[6]) or "0000-00-00")[:10] <= a.today]
        if ok:
            ok.sort(key=lambda v: (_clean(v[6]) or "0000-00-00")[:10])
            chosen.append((key, ok[-1]))

    def order(item: tuple[tuple[str, str], list[str]]) -> tuple[object, ...]:
        (art, sec), _ = item
        m = re.match(r"([IVXLC]+)\s*([A-Z]?)", art)
        return (
            roman(m[1]) if m else 999,
            m[2] if m else art,
            _natural(re.sub(r"^(?:SECTION|SEC\.?)\s*", "", sec.strip(), flags=re.IGNORECASE)),
        )

    chosen.sort(key=order)
    out = ["Division - Title - Part - Chapter - Article -"]
    for (art, sec), c in chosen:
        num = re.sub(r"^(?:SECTION|SEC\.?)\s*", "", sec.strip(), flags=re.IGNORECASE).rstrip(".")
        paras = [p for p in _paragraphs(z.read(c[14]).decode("utf-8", errors="replace")) if p]
        if not art or not num or not paras:
            continue
        out.append(f"Art. {art.replace(' ', '')}, § {num}. " + "\n".join(paras))
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n\n".join(out) + "\n")
    sys.stderr.write(f"{a.out}: {len(out) - 1} sections\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
