# ruff: noqa: E501  (one-off measurement script; long SQL and prompt lines kept whole)
"""ADR-046 step 3: hard negatives for each synthetic question, from this corpus's own confusions.

For a question whose answer is unit P:
- mined: the current embedder's top hits that are not P's article, searched only inside P's own
  session stack (the jurisdiction predicate keeps sibling states out of every real search, so the
  model is never taught to separate texts that never meet);
- same number: units of OTHER laws in the same stack with P's article number (CPEUM 123 vs CPF 123,
  the confusion of ADR-022);
- a candidate scoring >= `--pos-ratio` x P's own score is dropped as a likely false negative (it may
  state the same rule; NV-Retriever's positive-aware filter).
About 10 % of the articles are kept apart as a dev split (a training sanity check, never a reason to
adopt: that is the golden suites' job).

    uv run python -m scripts.embed_adapt.mine data/embed_adapt/queries.jsonl data/embed_adapt/
"""

from __future__ import annotations

import argparse
import json
import random
import re
import urllib.request
from pathlib import Path

from sqlalchemy import create_engine, text

from app.settings import Settings

SEED = 20261129
PUBLIC = "00000000-0000-0000-0000-000000000001"
STACK = {  # cite_id prefix -> the prefixes a session there searches (jurisdictions.md)
    "MX-FED": ("MX-FED",), "MX-MTY": ("MX-FED", "MX-NL", "MX-MTY"),
}  # fmt: skip


def stack(cite_id: str) -> tuple[str, ...]:
    p = "-".join(cite_id.split("-")[:2])
    if p in STACK:
        return STACK[p]
    return ("MX-FED", p) if p.startswith("MX-") else (p,)


def number(stem: str) -> str | None:
    m = re.search(r"-(ART[0-9A-Z]+|SEC[0-9A-Z]+)$", stem)
    return m.group(1) if m else None


def embed(url: str, texts: list[str]) -> list[list[float]]:
    req = urllib.request.Request(f"{url}/api/embed", data=json.dumps({"model": "bge-m3",
                                 "input": texts}).encode(), headers={"Content-Type": "application/json"})  # fmt: skip
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["embeddings"]  # type: ignore[no-any-return]


BASE = """
  FROM chunks ch
  WHERE ch.generation = (SELECT id FROM index_generations WHERE status = 'active')
    AND ch.is_current AND NOT ch.is_navigation AND ch.matter_id IS NULL
    AND ch.tenant_id = :pub AND split_part(ch.cite_id, '-', 1) || '-' || split_part(ch.cite_id, '-', 2) = ANY(:stack)
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("queries", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--mined", type=int, default=3)
    ap.add_argument("--same-number", type=int, default=2)
    ap.add_argument("--pos-ratio", type=float, default=0.95)
    ap.add_argument("--url", default="http://localhost:11434")
    a = ap.parse_args()
    qs = [json.loads(line) for line in a.queries.read_text(encoding="utf-8").splitlines()]
    eng = create_engine(Settings().superuser_url())
    rng = random.Random(SEED)
    stems = sorted({q["stem"] for q in qs})
    dev_stems = set(rng.sample(stems, max(1, len(stems) // 10)))
    train, dev = [], []
    with eng.connect() as c:
        c.execute(text("SET hnsw.iterative_scan = 'relaxed_order'"))
        for i in range(0, len(qs), 32):
            batch = qs[i : i + 32]
            vecs = embed(a.url, [q["query"] for q in batch])
            for q, v in zip(batch, vecs, strict=True):
                st = list(stack(q["cite_id"]))
                vec = "[" + ",".join(f"{x:.6f}" for x in v) + "]"
                pos = c.execute(text("SELECT embedded_text, 1 - (embedding <=> CAST(:v AS vector)) AS s "
                                     "FROM chunks WHERE cite_id = :c AND generation = (SELECT id FROM "
                                     "index_generations WHERE status = 'active')"),
                                {"v": vec, "c": q["cite_id"]}).one()  # fmt: skip
                cands = c.execute(text("SELECT ch.cite_id, ch.embedded_text, 1 - (ch.embedding <=> "
                                       "CAST(:v AS vector)) AS s" + BASE + " ORDER BY ch.embedding <=> "
                                       "CAST(:v AS vector) LIMIT 30"),
                                  {"v": vec, "pub": PUBLIC, "stack": st}).all()  # fmt: skip
                limit = a.pos_ratio * pos.s
                mined = [r for r in cands if not r.cite_id.startswith(q["stem"] + "-")
                         and r.cite_id.rsplit("-v", 1)[0] != q["stem"] and r.s < limit
                         and r.embedded_text != pos.embedded_text][: a.mined]  # fmt: skip
                same: list[object] = []
                n = number(q["stem"])
                if n:
                    rows = c.execute(text("SELECT ch.cite_id, ch.embedded_text, 1 - (ch.embedding <=> "
                                          "CAST(:v AS vector)) AS s" + BASE + " AND ch.cite_id ~ :rx "
                                          "ORDER BY ch.embedding <=> CAST(:v AS vector) LIMIT 10"),
                                     {"v": vec, "pub": PUBLIC, "stack": st,
                                      "rx": f"-{n}(-|$)"}).all()  # fmt: skip
                    law = "-".join(q["stem"].split("-")[:3])
                    same = [r for r in rows if not r.cite_id.startswith(law + "-") and r.s < limit
                            and r.embedded_text != pos.embedded_text][: a.same_number]  # fmt: skip
                negs = list(dict.fromkeys([r.embedded_text for r in [*same, *mined]]))  # type: ignore[attr-defined]
                rec = {"query": q["query"], "lang": q["lang"], "law": q["law"], "cite_id": q["cite_id"],
                       "positive": pos.embedded_text, "pos_score": round(pos.s, 4),
                       "negatives": negs, "n_same_number": len(same)}  # fmt: skip
                (dev if q["stem"] in dev_stems else train).append(rec)
            print(f"{i + len(batch)}/{len(qs)}", flush=True)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows_ in (("train", train), ("dev", dev)):
        with (a.out_dir / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows_:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"train {len(train)}, dev {len(dev)}; with a same-number negative: "
          f"{sum(1 for r in train if r['n_same_number'])}", flush=True)  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
