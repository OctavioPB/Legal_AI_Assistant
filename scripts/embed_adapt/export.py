"""ADR-046 step 1: export a sample of current public units for embedder adaptation.

Held out: every ARTICLE that any golden or probe case names (gold, alternatives, distractors), so
the evaluation never sees a question about a unit the model was trained on. Reads the active index
generation as the superuser (an explicit, read-only step). Writes JSONL to the given path.

    uv run python -m scripts.embed_adapt.export data/embed_adapt/units.jsonl [--per-law 260]
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import defaultdict
from pathlib import Path

from sqlalchemy import create_engine, text

from app.settings import Settings

ROOT = Path(__file__).resolve().parents[2]
ID = re.compile(r"\b(?:MX|US)-[A-Z0-9]+-[A-Z0-9]+-[A-Z0-9-]+?-v[0-9][0-9.r]*")
SEED = 20261129


def article_stem(cite_id: str) -> str:
    """MX-FED-LFT-ART47-FRACII-v2026.11 -> MX-FED-LFT-ART47 (US: the section)."""
    stem = cite_id.rsplit("-v", 1)[0]
    parts = stem.split("-")
    return "-".join(parts[:4])


def held_out() -> set[str]:
    files = [
        *(ROOT / "evals" / "golden").glob("*.jsonl"),
        *(ROOT / "evals" / "probes").glob("*.json"),
    ]
    out: set[str] = set()
    for f in files:
        out |= {article_stem(m) for m in ID.findall(f.read_text(encoding="utf-8"))}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--per-law", type=int, default=260)
    a = ap.parse_args()
    hold = held_out()
    eng = create_engine(Settings().superuser_url())
    with eng.connect() as c:
        rows = c.execute(
            text("""
            SELECT ch.cite_id, ch.embedded_text, ch.token_count, d.official_id, ch.language
            FROM chunks ch JOIN documents d ON d.id = ch.document_id
            WHERE ch.generation = (SELECT id FROM index_generations WHERE status = 'active')
              AND ch.is_current AND NOT ch.is_navigation AND ch.matter_id IS NULL
              AND ch.tenant_id = '00000000-0000-0000-0000-000000000001'
              AND ch.token_count BETWEEN 30 AND 700
            ORDER BY ch.cite_id
        """)
        ).all()
    by_law: dict[str, list[dict[str, object]]] = defaultdict(list)
    for r in rows:
        if article_stem(r.cite_id) in hold:
            continue
        by_law[r.official_id].append({"cite_id": r.cite_id, "stem": article_stem(r.cite_id),
                                      "law": r.official_id, "language": r.language,
                                      "text": r.embedded_text})  # fmt: skip
    rng = random.Random(SEED)
    sample: list[dict[str, object]] = []
    for law in sorted(by_law):
        units = by_law[law]
        rng.shuffle(units)
        seen: set[object] = set()
        for u in units:  # one unit per article, so a law's sample spreads over its articles
            if u["stem"] in seen:
                continue
            seen.add(u["stem"])
            sample.append(u)
            if len(seen) >= a.per_law:
                break
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", encoding="utf-8") as f:
        for u in sample:
            f.write(json.dumps(u, ensure_ascii=False) + "\n")
    counts = {law: sum(1 for u in sample if u["law"] == law) for law in sorted(by_law)}
    print(f"held-out articles: {len(hold)}; exported {len(sample)} units: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
