"""ADR-094: what lawyers' reviews of real answers say, from the files they hand over.

Each lawyer downloads their own reviews from the page (Ajustes › "Descargar mis calificaciones",
the `GET /reviews/mine` shape) and gives the file to the operator, who never reads a firm's
database (ADR-071). A file is named on the command line with its reviewer: `ana.json=lawyer:ana`.

  uv run python -m evals.reviews summary ana.json=lawyer:ana luis.json=lawyer:luis
  uv run python -m evals.reviews agreement ana.json=lawyer:ana luis.json=lawyer:luis
  uv run python -m evals.reviews candidates ana.json=lawyer:ana --out candidates_lawyer_v1.jsonl

`summary`: per question, how many answers got "yes", with the exact interval of ADR-032.
`agreement`: Cohen's kappa per question over the answers two reviewers both graded (ADR-035 asks
for it before any judge is trusted). `candidates`: an answer a lawyer graded faithful AND
applicable becomes a golden case with the lawyer's own question and the units the answer cited as
gold; it still needs distractors (a person adds them) before it measures isolation, and it is
written apart from the suites, never into them.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from evals.stats import interval

QUESTIONS = ("faithful", "applicable", "complete")
GRADES = ("yes", "partial", "no")


def load(spec: str) -> tuple[str, list[dict[str, Any]]]:
    """`path=reviewer` -> (reviewer, reviews). The reviewer id must look like `lawyer:<id>`."""
    path, _, who = spec.rpartition("=")
    if not path or not who.startswith("lawyer:") or len(who) <= len("lawyer:"):
        raise SystemExit(f"name each file with its reviewer: path=lawyer:<id> (got {spec!r})")
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit(f"{path}: expected the list that 'Descargar mis calificaciones' saves")
    for r in data:
        missing = [k for k in ("request_id", "question", "cited", *QUESTIONS) if k not in r]
        if missing or any(r[q] not in GRADES for q in QUESTIONS):
            raise SystemExit(f"{path}: a review lacks {missing or 'a valid grade'}")
    return who, data


def summary(files: list[tuple[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    rows = [r for _, data in files for r in data]
    out: dict[str, Any] = {"reviews": len(rows), "reviewers": len(files)}
    for q in QUESTIONS:
        counts = Counter(r[q] for r in rows)
        out[q] = {
            "counts": {g: counts.get(g, 0) for g in GRADES},
            "yes": interval(counts.get("yes", 0), len(rows)),
        }
    return out


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    """Cohen's kappa of two raters over the same items (None: no item, or no variation to agree "
    "on)."""
    if len(a) != len(b) or not a:
        return None
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[g] * cb[g] for g in set(a) | set(b)) / (n * n)
    if expected == 1.0:
        return None
    return (observed - expected) / (1 - expected)


def agreement(files: list[tuple[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    if len(files) != 2:
        raise SystemExit("agreement compares exactly two reviewers")
    (wa, ra), (wb, rb) = files
    a = {r["request_id"]: r for r in ra}
    b = {r["request_id"]: r for r in rb}
    both = sorted(set(a) & set(b))
    out: dict[str, Any] = {"reviewers": [wa, wb], "shared_answers": len(both)}
    for q in QUESTIONS:
        k = cohen_kappa([a[i][q] for i in both], [b[i][q] for i in both])
        out[q] = None if k is None else round(k, 3)
    return out


def candidates(files: list[tuple[str, list[dict[str, Any]]]]) -> list[dict[str, Any]]:
    """Faithful and applicable answers as golden cases; one per answer even when two lawyers "
    "agree."""
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for who, data in files:
        for r in data:
            if (
                r["faithful"] != "yes"
                or r["applicable"] != "yes"
                or not r["cited"]
                or r["request_id"] in seen
            ):
                continue
            seen.add(r["request_id"])
            lang = "en-US" if r.get("language") == "en" else "es-MX"
            session = {
                "language": lang,
                "jurisdiction": r["jurisdiction"],
                "persona": r.get("persona", "general"),
                "workflow": "conversar",
                "include_historical": bool(r.get("include_historical")),
            }
            out.append(
                {
                    "id": f"lr1-{len(out) + 1:03d}",
                    "category": "statutory_lookup",
                    "authored_by": who,  # the question is the lawyer's own
                    "reviewed_by": who,
                    "session": session,
                    "query": r["question"],
                    "expected_behavior": "answer",
                    "gold_chunks": list(r["cited"]),
                    "gold_alternatives": [],
                    "distractor_chunks": [],
                    "gold_answer_criteria": [r["note"]] if r.get("note") else [],
                    "notes": f"ADR-094: from a reviewed answer ({r['request_id']}); "
                    f"complete={r['complete']}. Needs distractors before it measures isolation.",
                }
            )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="evals.reviews")
    ap.add_argument("command", choices=["summary", "agreement", "candidates"])
    ap.add_argument("files", nargs="+", help="path=lawyer:<id>, one per reviewer")
    ap.add_argument(
        "--out", type=Path, help="candidates: where to write the JSONL (never a suite file)"
    )
    a = ap.parse_args(argv)
    files = [load(f) for f in a.files]
    if a.command == "summary":
        print(json.dumps(summary(files), ensure_ascii=False, indent=1))
    elif a.command == "agreement":
        print(json.dumps(agreement(files), ensure_ascii=False, indent=1))
    else:
        if a.out is None or a.out.name.startswith("golden_"):
            raise SystemExit("--out is required and must not be a suite file (golden_*.jsonl)")
        rows = candidates(files)
        a.out.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
        )
        print(f"{len(rows)} candidate cases -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
