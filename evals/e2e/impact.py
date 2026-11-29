# ruff: noqa: E501  (measurement script; request bodies kept on one line)
"""ADR-059: measure reform-impact notes on a real reform through the real API, scored by code.

    uv run python -m evals.e2e.impact --credentials .demo-credentials [--reps 3] [--units ...]

Creates a measurement matter in the demo firm, saves the given OLD units (cited before the reform)
as its sources, asks for one note per unit `--reps` times, and records for each note its status,
refusal reason, cited ids, and each attempt's verdict from the trace (why it was regenerated or
refused). The matter (and its notes, by cascade) is deleted at the end unless `--keep`. The
credentials file is read, never printed. Nothing here judges the note's legal quality: that is a
lawyer's review (the run file holds the notes in full for it).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evals.e2e.run_case import RUNS, Api, _git, _trace

# the five units the CPF reform of 2026-11-13 changed in substance (ADR-059's live notes)
UNITS = (
    "MX-FED-CPF-ART424-v2026.11", "MX-FED-CPF-ART425-v2026.11", "MX-FED-CPF-ART426-v2026.11",
    "MX-FED-CPF-ART427TER-v2026.11", "MX-FED-CPF-ART162-v2026.11",
)  # fmt: skip


def request_id(note_id: str | None) -> str | None:
    """The note's request id (its trace key): stored with the note, not returned by the API. Read
    as the superuser, an explicit read-only eval step."""
    if not note_id:
        return None
    from sqlalchemy import create_engine, text

    from app.settings import Settings

    with create_engine(Settings().superuser_url()).connect() as c:
        rid = c.execute(text("SELECT request_id FROM matter_impact_notes WHERE id = :n"),
                        {"n": note_id}).scalar_one_or_none()  # fmt: skip
    return str(rid) if rid else None


def failure_kinds(trace: dict[str, Any] | None) -> list[str]:
    """Which checks each attempt failed, from its stored verdict (keys only, no text)."""
    out: list[str] = []
    for a in (trace or {}).get("attempts", []):
        v = a.get("verdict") or {}
        kinds = [k for k in ("invalid", "placeholders", "bad_quotes", "uncovered", "gaps", "prose_refusal",
                             "decree_mismatches", "record_problems") if v.get(k)]  # fmt: skip
        out.append("+".join(kinds) if kinds else ("grounded" if v.get("grounded") else "other"))
    return out


def run(api: Api, units: tuple[str, ...], reps: int, keep: bool, tag: str, out: Any) -> Path:
    matter = api.call("POST", "/matters", {"title": f"Medición ADR-059 {tag}",
                                           "description": "Matter de medición; se borra al terminar."})  # fmt: skip
    mid = matter["id"]
    notes: list[dict[str, Any]] = []
    try:
        for u in units:
            api.call("POST", f"/matters/{mid}/sources", {"cite_id": u})
        for rep in range(reps):
            for u in units:
                t0 = time.time()
                events = api.call("POST", f"/matters/{mid}/impact/stream",
                                  {"cite_id": u, "language": "es"}, stream=True)  # fmt: skip
                res = next((d for e, d in events if e == "result"), None)
                err = next((d for e, d in events if e == "error"), None)
                trace = _trace(api, request_id((res or {}).get("id")))
                note = {"unit": u, "rep": rep, "seconds": round(time.time() - t0, 1),
                        "status": (res or {}).get("status", "error"), "error": err,
                        "refusal_reason": (res or {}).get("refusal_reason"),
                        "cited": [c["cite_id"] for c in (res or {}).get("citations", [])],
                        "attempts": failure_kinds(trace), "content": (res or {}).get("content"),
                        "trace": trace}  # fmt: skip
                notes.append(note)
                out.write(f"{u} rep {rep}: {note['status']} {note['refusal_reason'] or ''} "
                          f"attempts={note['attempts']} {note['seconds']} s\n")  # fmt: skip
                out.flush()
    finally:
        if not keep:
            api.call("DELETE", f"/matters/{mid}")
    by_unit = {u: Counter(n["status"] for n in notes if n["unit"] == u) for u in units}
    summary = {"answered": sum(n["status"] == "answered" for n in notes), "notes": len(notes),
               "by_unit": {u: dict(c) for u, c in by_unit.items()},
               "attempt_failures": dict(Counter(k for n in notes for a in n["attempts"]
                                                for k in a.split("+") if k != "grounded")),
               "median_seconds": sorted(n["seconds"] for n in notes)[len(notes) // 2] if notes else None}  # fmt: skip
    RUNS.mkdir(parents=True, exist_ok=True)
    path = RUNS / f"impact-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{tag}.json"
    path.write_text(json.dumps({"tag": tag, "units": units, "reps": reps, "git": _git(),
                                "summary": summary, "notes": notes}, ensure_ascii=False, indent=1),
                    encoding="utf-8")  # fmt: skip
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--credentials", required=True)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--units", nargs="*", default=list(UNITS))
    ap.add_argument("--tag", default="baseline")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    lines = Path(a.credentials).read_text("utf-8").splitlines()
    creds = {k.strip(): v.strip() for k, v in (ln.split(":", 1) for ln in lines if ":" in ln)}
    api = Api(a.api)
    api.token = api.call("POST", "/auth/login", {"tenant": creds["firm"], "email": creds["email"],
                                                 "password": creds["password"]})["access_token"]  # fmt: skip
    path = run(api, tuple(a.units), a.reps, a.keep, a.tag, sys.stdout)
    summary = json.loads(path.read_text("utf-8"))["summary"]
    sys.stdout.write(
        json.dumps(summary, ensure_ascii=False, indent=1) + f"\nrun written to {path}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
