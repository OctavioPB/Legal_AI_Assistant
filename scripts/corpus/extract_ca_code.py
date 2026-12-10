"""Extract one California code from the official leginfo bulk dump (data/corpus/MANIFEST.md).

    uv run python scripts/corpus/extract_ca_code.py LAB data/corpus/raw/CA_LABOR_CODE.txt
    uv run python scripts/corpus/extract_ca_code.py LAB out.txt --zip path/to/pubinfo_2025.zip

The extraction itself lives in `app/ingestion/leginfo.py` (shared with the reform watcher, ADR-026),
so the seed and every later check build the text the same way. Remote: HTTP range requests only
(the central directory, LAW_SECTION_TBL.dat and the needed .lob files), never the whole archive.
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from datetime import date
from typing import Any

from app.ingestion.corpus import LEGINFO
from app.ingestion.leginfo import RangeFile, extract_code, latest_archive
from app.ingestion.watch import UrllibFetcher
from app.settings import get_settings

NL = chr(10)
BLANK = NL + NL


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("code")
    ap.add_argument("out")
    ap.add_argument("--zip", help="local zip instead of the remote one")
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument(
        "--sections",
        help="keep only these section ranges, e.g. 6001-7176,17001-18181 (ADR-095: the parts of a "
        "large code that answer one branch of law)",
    )
    a = ap.parse_args()

    if a.zip:
        z = zipfile.ZipFile(a.zip)
    else:
        s = get_settings()
        f = UrllibFetcher(
            s.reform_watch_user_agent, s.reform_watch_timeout_s, s.reform_watch_max_bytes
        )
        listing = f.get(LEGINFO)
        url = latest_archive(listing.body or b"", LEGINFO)
        head = f.get(url, method="HEAD") if url else None
        if url is None or head is None or not head.size:
            sys.stderr.write(f"no archive found at {LEGINFO} ({listing.status})\n")
            return 1
        rf: Any = RangeFile(f, url, head.size, s.leginfo_max_requests)
        z = zipfile.ZipFile(rf)
    ex = extract_code(z, a.code, date.fromisoformat(a.today))
    text, kept = ex.text, ex.sections
    if a.sections:
        text, kept = keep_ranges(text, a.sections)
    with open(a.out, "w", encoding="utf-8", newline=NL) as fh:
        fh.write(text)
    sys.stdout.write(f"{a.code}: {kept} sections written to {a.out}{NL}")
    for s_ in ex.skipped:
        sys.stdout.write(f"  skipped {s_}\n")
    return 0


def keep_ranges(text: str, spec: str) -> tuple[str, int]:
    """The sections whose leading number is inside one of the ranges, with the heading line that
    precedes each kept run; everything else (and a heading with nothing kept under it) is
    dropped."""
    ranges = [tuple(float(x) for x in r.split("-")) for r in spec.split(",")]
    out: list[str] = []
    heading: str | None = None
    kept = 0
    for block in text.split(BLANK):
        if block.startswith("Division "):
            heading = block
            continue
        m = re.match(r"§ (\d+(?:\.\d+)?)", block)
        if m and any(lo <= float(m[1]) <= hi for lo, hi in ranges):
            if heading is not None:
                out.append(heading)
                heading = None
            out.append(block)
            kept += 1
    return BLANK.join(out) + NL, kept


if __name__ == "__main__":
    raise SystemExit(main())
