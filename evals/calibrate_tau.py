"""Calibrate the refusal threshold tau from the hand-made probe sets (ADR-007, WS3.T04).

    uv run python -m evals.calibrate_tau [--write]

Runs the REAL retrieval (both arms, RRF, dense rerank) on every wording, with no LLM, and reports
how the best rerank score separates covered topics from absent ones. `--write` stores the chosen
tau in config/retrieval.local.yaml together with the run id, embedder revision and the numbers.
tau is never guessed in code: the gate refuses to run without one.

Honest limits: ~80 covered and ~65 absent wordings (one topic = 3 wordings, not 3 independent
samples), authored by an AI; a lawyer must review the probe sets before this gates a release.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import create_engine, text

from app.db.session import tenant_transaction
from app.ingestion.embedders import OllamaEmbedder
from app.ingestion.tokens import HFTokenCounter
from app.main import load_tau, rerank_label
from app.rag.context import load_session_context
from app.rag.pipeline import retrieve
from app.rag.rerank import DenseReranker
from app.settings import get_settings

ROOT = Path(__file__).resolve().parents[1]
PROBES = (
    Path(__file__).with_name("probes") / "tau_probes_v3.json"
)  # ADR-092: v2 moves three topics now loaded to covered
OUT = ROOT / "config" / "retrieval.local.yaml"
SESSIONS = {
    "fed": ("MX", "federal", None, None, "es"),
    "nl": ("MX", "state", "NL", None, "es"),
    "mty": ("MX", "municipal", "NL", "Monterrey", "es"),
    "ca": ("US", "state", "CA", None, "en"),
}


def best_and_rank(hits: list[Any], gold: list[str]) -> tuple[float | None, int | None, int]:
    best = max((h.score for h in hits), default=None)
    rank = next((i + 1 for i, h in enumerate(hits) if any(g in h.cite_id for g in gold)), None)
    return best, rank, len(hits)


def auc(positive: list[float], negative: list[float]) -> float:
    """P(a covered wording scores above an absent one): 0.5 = no signal, 1.0 = perfect."""
    wins = sum((p > n) + 0.5 * (p == n) for p in positive for n in negative)
    return wins / (len(positive) * len(negative))


def choose_tau(cov: list[float], absn: list[float], min_refused: float = 0.95) -> dict[str, Any]:
    """Smallest tau that refuses >= min_refused of the absent wordings, and what it costs."""
    grid = [round(0.30 + 0.005 * i, 3) for i in range(0, 121)]
    rows = []
    for t in grid:
        rows.append(
            {
                "tau": t,
                "absent_refused": sum(s < t for s in absn) / len(absn),
                "covered_answered": sum(s >= t for s in cov) / len(cov),
            }
        )
    ok = [r for r in rows if r["absent_refused"] >= min_refused]
    pick = min(ok, key=lambda r: r["tau"]) if ok else max(rows, key=lambda r: r["absent_refused"])
    return {"pick": pick, "grid": rows}


def mth_score(scores: list[float], m: int) -> float:
    """The score the gate compares with tau when it needs >= m fragments above it (ADR-007 c):
    the m-th best; a wording with fewer than m hits cannot pass, so it counts as 0."""
    ranked = sorted(scores, reverse=True)
    return ranked[m - 1] if len(ranked) >= m else 0.0


def min_fragments_report(
    cov: list[list[float]], absn: list[list[float]], tau: float | None, ms: tuple[int, ...] = (1, 2, 3),
    min_refused: float = 0.95,
) -> list[dict[str, Any]]:  # fmt: skip
    """For each m: how well the m-th best score separates covered from absent wordings, the tau it
    would need, and what it does at the tau in force."""
    out = []
    for m in ms:
        c = [mth_score(x, m) for x in cov]
        a = [mth_score(x, m) for x in absn]
        row: dict[str, Any] = {
            "m": m,
            "auc": round(auc(c, a), 4),
            "pick": choose_tau(c, a, min_refused)["pick"],
        }
        if tau is not None:
            row["at_current_tau"] = {
                "tau": tau,
                "covered_answered": round(sum(x >= tau for x in c) / len(c), 4),
                "absent_refused": round(sum(x < tau for x in a) / len(a), 4),
            }
        out.append(row)
    return out


def topic_violations(rows: list[dict[str, Any]], tau: float, kind: str) -> tuple[int, int]:
    """ADR-036: (violated topics, topics). The topic, not the wording, is the unit of independence
    (three wordings of one topic are not three samples). An absent topic is violated when ANY of
    its wordings would pass the gate (the conservative reading); a covered one when ANY is refused."""
    by_topic: dict[str, list[float]] = {}
    for r in rows:
        if r["kind"] == kind:
            by_topic.setdefault(r["topic"], []).append(r["best"] or 0.0)
    if kind == "absent":
        bad = sum(any(s >= tau for s in ss) for ss in by_topic.values())
    else:
        bad = sum(any(s < tau for s in ss) for ss in by_topic.values())
    return bad, len(by_topic)


def certified_bounds(rows: list[dict[str, Any]], tau: float, delta: float = 0.1) -> dict[str, Any]:
    """ADR-036: with confidence 1 - delta, upper bounds on the share of absent topics this tau lets
    through and of covered topics it refuses (exact one-sided Clopper-Pearson over topics). Valid
    only if real questions are exchangeable with the probe topics, which AI-drafted sets do not
    ensure: a statement about these probe sets, not a release guarantee."""
    from evals.stats import clopper_pearson

    out: dict[str, Any] = {"tau": tau, "confidence": 1 - delta}
    for kind, name in (("absent", "absent_let_through"), ("covered", "covered_refused")):
        k, n = topic_violations(rows, tau, kind)
        upper = clopper_pearson(k, n, alpha=2 * delta)[1] if n else None
        out[name] = {"topics": n, "violated": k, "upper_bound": upper}
    return out


def conformal_tau(
    rows: list[dict[str, Any]], alpha: float, delta: float = 0.1
) -> dict[str, Any] | None:
    """The smallest tau on the grid whose certified share of absent topics let through is <= alpha
    (None when even refusing everything cannot certify it with this many topics)."""
    for t in [round(0.30 + 0.005 * i, 3) for i in range(0, 141)]:
        b = certified_bounds(rows, t, delta)
        if (
            b["absent_let_through"]["upper_bound"] is not None
            and b["absent_let_through"]["upper_bound"] <= alpha
        ):
            return b
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="evals.calibrate_tau")
    ap.add_argument("--write", action="store_true", help="store the chosen tau in config/")
    ap.add_argument("--min-refused", type=float, default=0.95)
    ap.add_argument(
        "--tau", type=float, help="operating point chosen by a person (recorded as such)"
    )
    ap.add_argument("--reranker", choices=["dense", "cross", "qwen", "m3"], default="dense")
    a = ap.parse_args(argv)

    current_tau = load_tau(get_settings()).refusal_tau  # the tau in force (config record)
    s = get_settings().model_copy(update={"refusal_tau": 0.0})  # report scores, refuse nothing
    probes = json.loads(PROBES.read_text(encoding="utf-8"))
    emb = OllamaEmbedder(s.embedder_model, base_url=s.ollama_url)
    counter = HFTokenCounter()
    if a.reranker == "cross":
        from app.rag.rerank import CrossEncoderReranker

        reranker: Any = CrossEncoderReranker()
    elif a.reranker == "qwen":  # ADR-047
        from app.rag.rerank import QwenReranker

        reranker = QwenReranker()
    elif a.reranker == "m3":  # ADR-037 (A)
        from app.rag.rerank import M3HybridReranker

        reranker = M3HybridReranker()
    else:
        reranker = DenseReranker(emb)
    app = create_engine(s.app_url())
    admin = create_engine(s.superuser_url())
    tenant = uuid.uuid4()  # read-only context: only PUBLIC_CORPUS is visible
    jids: dict[str, int] = {}
    with admin.connect() as c:
        for key, (country, level, st, mu, _) in SESSIONS.items():
            jids[key] = c.execute(
                text(
                    "SELECT id FROM jurisdictions WHERE country=:c AND level=:l "
                    "AND state_code IS NOT DISTINCT FROM :s AND municipality IS NOT DISTINCT FROM :m"
                ),
                {"c": country, "l": level, "s": st, "m": mu},
            ).scalar_one()

    with admin.connect() as c:  # the index generation these scores come from (ADR-006)
        generation = c.execute(
            text("SELECT id FROM index_generations WHERE status = 'active'")
        ).scalar()

    results: list[dict[str, Any]] = []
    t0 = time.monotonic()
    for kind in ("covered", "absent"):
        for topic in probes[kind]:
            lang = SESSIONS[topic["session"]][4]
            for wording in topic["wordings"]:
                with tenant_transaction(app, tenant) as conn:
                    ctx = load_session_context(conn, tenant, jids[topic["session"]], language=lang)  # type: ignore[arg-type]
                    r = retrieve(conn, ctx, wording, embedder=emb, reranker=reranker,
                                 counter=counter, settings=s)  # fmt: skip
                best, rank, n = best_and_rank(list(r.hits), topic.get("gold", []))
                results.append(
                    {
                        "kind": kind,
                        "topic": topic["topic"],
                        "session": topic["session"],
                        "wording": wording,
                        "best": best,
                        "gold_rank": rank,
                        "n_hits": n,
                        "top": [(h.cite_id, round(h.score, 3)) for h in r.hits[:3]],
                        "scores": sorted((round(h.score, 4) for h in r.hits), reverse=True)[:5],
                    }  # fmt: skip
                )
    cov = [x for x in results if x["kind"] == "covered"]
    absn = [x for x in results if x["kind"] == "absent"]
    cs = [x["best"] for x in cov if x["best"] is not None]
    as_ = [x["best"] for x in absn if x["best"] is not None]

    def stats(xs: list[float]) -> str:
        q = statistics.quantiles(xs, n=20)
        return (f"n={len(xs)} min={min(xs):.3f} p10={q[1]:.3f} median={statistics.median(xs):.3f} "
                f"p90={q[17]:.3f} max={max(xs):.3f}")  # fmt: skip

    sys.stdout.write(f"retrieval ran {len(results)} wordings in {time.monotonic() - t0:.0f}s\n")
    sys.stdout.write(f"covered best-score : {stats(cs)}\nabsent  best-score : {stats(as_)}\n")
    found = [x for x in cov if x["gold_rank"] is not None]
    sys.stdout.write(f"gold in top 8 for {len(found)}/{len(cov)} covered wordings; "
                     f"rank 1: {sum(x['gold_rank'] == 1 for x in found)}\n")  # fmt: skip
    for kind, rows in (("covered, gold MISSING", [x for x in cov if x["gold_rank"] is None]),
                       ("absent, highest scores", sorted(absn, key=lambda x: -(x["best"] or 0))[:8]),
                       ("covered, lowest scores", sorted(cov, key=lambda x: x["best"] or 0)[:8])):  # fmt: skip
        sys.stdout.write(f"\n-- {kind}\n")
        for x in rows:
            sys.stdout.write(
                f"  {x['best'] or 0:.3f} [{x['session']}] {x['wording'][:62]:62} {x['top'][0][0].split('-v')[0] if x['top'] else '-'}\n"
            )

    sel = choose_tau(cs, as_, a.min_refused)
    pick = sel["pick"]
    if (
        a.tau is not None
    ):  # a human decision between false refusals and weak evidence reaching the model
        pick = min(sel["grid"], key=lambda r: abs(r["tau"] - a.tau))
    sys.stdout.write(f"\ncandidate tau={pick['tau']}: refuses {pick['absent_refused']:.0%} of absent, "
                     f"answers {pick['covered_answered']:.0%} of covered\n")  # fmt: skip
    for t in (0.45, 0.5, 0.55, 0.6, 0.65, 0.7):
        r = next(x for x in sel["grid"] if abs(x["tau"] - t) < 1e-9)
        sys.stdout.write(
            f"  tau={t:.2f}  absent refused {r['absent_refused']:.0%}  covered answered {r['covered_answered']:.0%}\n"
        )

    mf = min_fragments_report([x["scores"] for x in cov], [x["scores"] for x in absn], current_tau,
                              min_refused=a.min_refused)  # fmt: skip
    sys.stdout.write("\nADR-007 (c): gate on the m-th best score\n")
    for row in mf:
        cur = row.get("at_current_tau")
        now = (f" | at tau {cur['tau']}: answers {cur['covered_answered']:.1%} of covered, "
               f"refuses {cur['absent_refused']:.1%} of absent" if cur else "")  # fmt: skip
        sys.stdout.write(
            f"  m={row['m']}  AUC {row['auc']:.3f}  needs tau {row['pick']['tau']} to refuse "
            f"{row['pick']['absent_refused']:.0%} of absent (answers {row['pick']['covered_answered']:.0%})"
            f"{now}\n"
        )

    # ADR-036: what the tau in force certifies, per TOPIC, at 90 % confidence (a statement about these
    # probe sets: AI-drafted topics are not guaranteed exchangeable with real questions)
    cert = certified_bounds(results, current_tau, 0.1) if current_tau is not None else None
    if cert:
        a_, c_ = cert["absent_let_through"], cert["covered_refused"]
        sys.stdout.write(
            f"\nADR-036: at tau {current_tau}, {a_['violated']} of {a_['topics']} absent topics have a wording "
            f"that passes (<= {a_['upper_bound']:.0%} at 90 %); {c_['violated']} of {c_['topics']} covered "
            f"topics have a wording refused (<= {c_['upper_bound']:.0%})\n"
        )
    run_id = datetime.now(UTC).strftime("tau-%Y%m%dT%H%M%SZ")
    record = {"run_id": run_id, "embedder": {"model": emb.model, "revision": emb.revision},
              "reranker": rerank_label(reranker.name, s), "auc": round(auc(cs, as_), 4), "probes": str(PROBES.name), "probes_authored_by": probes["authored_by"],
              "n_covered": len(cov), "n_absent": len(absn), "pick": pick, "min_fragments": mf, "certified": cert,
              "corpus_generation": generation, "results": results}  # fmt: skip
    runs = ROOT / "evals" / "runs"
    runs.mkdir(exist_ok=True)
    (runs / f"{run_id}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    sys.stdout.write(f"\nrun record: evals/runs/{run_id}.json\n")
    if a.write:
        OUT.parent.mkdir(exist_ok=True)
        OUT.write_text(yaml.safe_dump({"tau": pick["tau"], "calibration_run": run_id, "calibrated_on": run_id[4:12],
                                       "embedder": record["embedder"], "reranker": record["reranker"],
                                       "absent_refused": round(pick["absent_refused"], 3),
                                       "covered_answered": round(pick["covered_answered"], 3),
                                       "n_covered": len(cov), "n_absent": len(absn),
                                       "caveat": "AI-drafted probe sets; lawyer review pending"},
                                      sort_keys=False), encoding="utf-8")  # fmt: skip
        sys.stdout.write(f"wrote {OUT.relative_to(ROOT)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
