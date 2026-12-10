"""ADR-058 measurement: automatic debate sessions on an E2E case, scored by code.

    uv run python -m evals.e2e.debate laboral_01 --credentials .demo-credentials [--rounds 3]

For each argument of the case (`case.rounds[*].text` and `case.debate_arguments`), it creates a case
conversation with the case's facts, runs one debate of `--rounds` rounds through the real API and
model, and records every step with its validator verdicts. Nothing is graded for legal quality here
(that is the lawyer's job, docs/evaluation/EVALUACION-E2E.md); the summary reports only what code
can count:

- steps answered / refused / not run, rounds completed, why each debate stopped, seconds;
- citations: invalid ids caught and regenerated, and invalid ids in a DELIVERED answer (must be 0);
- repetition: difflib ratio and same-sources flag between consecutive strengthened arguments;
- new sources per round (cited units no earlier step cited);
- on-case share per round: cited units inside the articles the case's script expects (an `ai-draft`
  reference, not a gold standard). A share that falls round after round is the drift ADR-058 fears.
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evals.e2e.run_case import ROOT, RUNS, Api, _git, _trace

# The articles E2E-LAB-01's script expects anywhere in the case (guion.json, ai-draft), as cite-id
# stems. A unit is on-case if its id starts with one of these followed by "-".
ON_CASE: dict[str, tuple[str, ...]] = {
    "laboral_01": tuple(
        [
            f"MX-FED-LFT-ART{n}"
            for n in (47, 48, 50, 61, 66, 67, 68, 76, 79, 80, 87, 133, 162, 170, 518, 784)
        ]
        + [
            "MX-FED-LFT-ART685TER",
            *(f"MX-FED-LFT-ART684{x}" for x in "ABCDE"),
            "MX-FED-CPEUM-ART123-APARTADOA-FRACV",
            "MX-FED-CPEUM-ART123-APARTADOA-FRACXXII",
        ]
    ),
}


def on_case(cite_id: str, stems: tuple[str, ...]) -> bool:
    return any(cite_id.startswith(s + "-") for s in stems)


def _invalid(trace: dict[str, Any] | None) -> tuple[int, int, int]:
    """(invalid ids in the delivered attempt, attempts with invalid ids caught, regenerations)."""
    attempts = (trace or {}).get("attempts") or []
    if not attempts:
        return 0, 0, 0
    last = attempts[-1]["verdict"] or {}
    caught = sum(bool((a["verdict"] or {}).get("invalid")) for a in attempts[:-1])
    delivered = len(last.get("invalid") or ()) if not last.get("refused") else 0
    return delivered, caught, len(attempts) - 1


def score_session(session: dict[str, Any], stems: tuple[str, ...]) -> dict[str, Any]:
    """Pure: the code-countable facts of one debate session."""
    steps = session["steps"]
    rounds = session["rounds"]
    by = {(m["debate_round"], m["action"]): m for m in session["messages"] if m.get("debate_round")}
    completed = sum(
        all(by.get((r, a), {}).get("status") == "answered" for a in ("attack", "strengthen"))
        for r in range(1, rounds + 1)
    )
    seen: set[str] = set()
    per_round: list[dict[str, Any]] = []
    prev: dict[str, Any] | None = None
    invalid_delivered = caught = regens = 0
    for r in range(1, rounds + 1):
        cited_r: list[str] = []
        for a in ("attack", "strengthen"):
            m = by.get((r, a))
            if not m:
                continue
            d, c, g = _invalid(session["traces"].get(str(m["seq"])))
            # a step the system refused delivered nothing: its attempts' ids never reached the user
            d = d if m["status"] == "answered" else 0
            invalid_delivered, caught, regens = invalid_delivered + d, caught + c, regens + g
            if m["status"] == "answered":
                cited_r.extend(x["cite_id"] for x in m["citations"])
        uniq = list(dict.fromkeys(cited_r))
        new = [c for c in uniq if c not in seen]
        seen.update(uniq)
        strong = by.get((r, "strengthen"))
        rep = None
        if strong and strong["status"] == "answered" and prev is not None:
            rep = {
                "ratio": round(
                    difflib.SequenceMatcher(None, prev["content"], strong["content"]).ratio(), 3
                ),
                "same_sources": {x["cite_id"] for x in prev["citations"]}
                == {x["cite_id"] for x in strong["citations"]},
            }
        if strong and strong["status"] == "answered":
            prev = strong
        per_round.append(
            {
                "round": r,
                "cited": len(uniq),
                "new_sources": len(new),
                "on_case": sum(on_case(c, stems) for c in uniq),
                "on_case_share": round(sum(on_case(c, stems) for c in uniq) / len(uniq), 3)
                if uniq
                else None,
                "repetition_vs_previous": rep,
            }
        )
    return {
        "argument_id": session["argument_id"],
        "rounds": rounds,
        "rounds_completed": completed,
        "stop_reason": session.get("stop_reason"),
        "status": session.get("status"),
        "seconds": session.get("seconds"),
        "steps": {
            s: sum(x["status"] == s for x in steps)
            for s in ("answered", "refused", "not_run", "error")
        },
        "invalid_delivered": invalid_delivered,
        "invalid_caught": caught,
        "regenerations": regens,
        "per_round": per_round,
    }


def summarize(scored: list[dict[str, Any]]) -> dict[str, Any]:
    """Pure: totals over the sessions (counts with their denominators, never bare rates)."""
    steps = {
        k: sum(s["steps"][k] for s in scored) for k in ("answered", "refused", "not_run", "error")
    }
    reps = [
        r["repetition_vs_previous"]
        for s in scored
        for r in s["per_round"]
        if r["repetition_vs_previous"]
    ]
    max_r = max((s["rounds"] for s in scored), default=0)
    share = {}
    for k in range(1, max_r + 1):
        rows = [r for s in scored for r in s["per_round"] if r["round"] == k and r["cited"]]
        share[k] = {
            "on_case": sum(r["on_case"] for r in rows),
            "cited": sum(r["cited"] for r in rows),
            "new_sources": sum(r["new_sources"] for r in rows),
            "sessions": len(rows),
        }
    return {
        "sessions": len(scored),
        "steps": steps,
        "rounds_completed": (
            f"{sum(s['rounds_completed'] for s in scored)}/{sum(s['rounds'] for s in scored)}"
        ),
        "stop_reasons": {
            r: sum(str(s["stop_reason"]) == r for s in scored)
            for r in sorted({str(s["stop_reason"]) for s in scored})
        },
        "invalid_delivered": sum(s["invalid_delivered"] for s in scored),
        "invalid_caught": sum(s["invalid_caught"] for s in scored),
        "regenerations": sum(s["regenerations"] for s in scored),
        "repetition": {
            "pairs": len(reps),
            "same_sources": sum(r["same_sources"] for r in reps),
            "ratio_max": max((r["ratio"] for r in reps), default=None),
            "ratio_median": sorted(r["ratio"] for r in reps)[len(reps) // 2] if reps else None,
        },
        "by_round": share,
        "seconds_median": sorted(s["seconds"] for s in scored)[len(scored) // 2]
        if scored
        else None,
    }


def _arguments(g: dict[str, Any]) -> list[tuple[str, str]]:
    c = g["case"]
    out = [(r["id"], r["text"]) for r in c.get("rounds", [])]
    out += [(a["id"], a["text"]) for a in c.get("debate_arguments", [])]
    return list({t: (i, t) for i, t in out}.values())  # one session per distinct text


def run(case: str, api: Api, rounds: int, only: list[str] | None, keep: bool, log: Any) -> Path:
    g = json.loads((ROOT / case / "guion.json").read_text("utf-8"))
    rows = api.call("GET", "/catalog/jurisdictions")
    fed = next(r["id"] for r in rows if r["country"] == "MX" and r["level"] == "federal")
    c = g["case"]
    record: dict[str, Any] = {
        "id": g["id"],
        "kind": "debate",
        "rounds": rounds,
        "git": _git(),
        "started_at": datetime.now(UTC).isoformat(),
        "sessions": [],
    }
    try:
        for arg_id, text in _arguments(g):
            if only and arg_id not in only:
                continue
            conv = api.call(
                "POST",
                "/conversations",
                {
                    "kind": "case",
                    "title": f"{c['title']} · debate {arg_id}",
                    "jurisdiction_id": fed,
                    "persona": "labor",
                    "language": "es",
                    "case": {"side": c["side"], "facts": c["facts"], "claim": c["claim"]},
                },
            )
            t0 = time.monotonic()
            api.call(
                "POST", f"/conversations/{conv['id']}/debate", {"text": text, "rounds": rounds}
            )
            while (run_ := api.call("GET", f"/conversations/{conv['id']}/debate"))["status"] in (
                "queued",
                "running",
            ):
                time.sleep(3)
            seconds = round(time.monotonic() - t0, 1)
            msgs = api.call("GET", f"/conversations/{conv['id']}")["messages"]
            traces = {
                str(m["seq"]): _trace(api, m["request_id"])
                for m in msgs
                if m["role"] == "assistant"
            }
            session = {
                "argument_id": arg_id,
                "argument": text,
                "rounds": rounds,
                "seconds": seconds,
                "status": run_["status"],
                "stop_reason": run_["stop_reason"],
                "steps": run_["cells"],
                "messages": msgs,
                "traces": traces,
                "conversation_id": conv["id"],
            }
            record["sessions"].append(session)
            log.write(
                f"{arg_id}: {run_['status']} stop={run_['stop_reason']} {seconds}s "
                f"{[s['status'] for s in run_['cells']]}\n"
            )
            log.flush()
            if not keep:
                api.call("DELETE", f"/conversations/{conv['id']}")
    finally:
        stems = ON_CASE.get(case, ())
        scored = [score_session(s, stems) for s in record["sessions"]]
        record["scored"], record["summary"] = scored, summarize(scored)
        record["finished_at"] = datetime.now(UTC).isoformat()
        RUNS.mkdir(parents=True, exist_ok=True)
        out = RUNS / f"{g['id']}-debate-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
        out.write_text(json.dumps(record, ensure_ascii=False, indent=1), "utf-8")
    return out


def rescore(path: Path, case: str) -> dict[str, Any]:
    """Re-scores a stored run with the current scorer (the sessions are kept whole)."""
    record = json.loads(path.read_text("utf-8"))
    stems = ON_CASE.get(case, ())
    record["scored"] = [score_session(s, stems) for s in record["sessions"]]
    record["summary"] = summarize(record["scored"])
    record["rescored_at"] = datetime.now(UTC).isoformat()
    path.write_text(json.dumps(record, ensure_ascii=False, indent=1), "utf-8")
    return record["summary"]  # type: ignore[no-any-return]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="evals.e2e.debate")
    ap.add_argument("case")
    ap.add_argument("--rescore", type=Path, help="re-score a stored run file, no API call")
    ap.add_argument("--credentials")
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--only", action="append", help="argument id (repeatable)")
    ap.add_argument("--keep", action="store_true", help="leave the conversations in the app")
    a = ap.parse_args(argv)
    if a.rescore:
        summary = rescore(a.rescore, a.case)
        sys.stdout.write(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
        return 0
    if not a.credentials:
        ap.error("--credentials is required to run sessions")
    lines = Path(a.credentials).read_text("utf-8").splitlines()
    creds = {k.strip(): v.strip() for k, v in (ln.split(":", 1) for ln in lines if ":" in ln)}
    api = Api(a.api)
    api.token = api.call(
        "POST",
        "/auth/login",
        {"tenant": creds["firm"], "email": creds["email"], "password": creds["password"]},
    )["access_token"]
    out = run(a.case, api, a.rounds, a.only, a.keep, sys.stdout)
    sys.stdout.write(
        json.dumps(json.loads(out.read_text("utf-8"))["summary"], ensure_ascii=False, indent=1)
        + f"\nrun written to {out}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
