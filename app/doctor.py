"""`uv run python -m app.doctor`: the project invariants as executable checks (WS0.T09).

Every rule in docs/engineering/ (DEVELOPMENT.md and the rules) that CAN be checked against a running database or the
repo is checked here, so "RLS is forced" or "one embedding generation is live" is a command, not
a belief. Exit code 1 on any FAIL; WARN means "works but is not demo/production ready".
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy import Connection, create_engine, text

from app.orchestration.aliases import AliasRegistry
from app.settings import Settings, get_settings

Status = Literal["PASS", "WARN", "FAIL"]
APP_ROLES = ("legalai_app", "legalai_migrator", "corpus_ingestor", "legalai_provisioner")
EXTENSIONS = ("vector", "ltree", "unaccent", "pgcrypto")
TENANT_COLUMN_EXCEPTIONS = {"tenants"}  # tenants holds the tenant id in `id`


@dataclass(frozen=True)
class Check:
    name: str
    status: Status
    detail: str = ""


def _tenant_tables(conn: Connection) -> list[str]:
    rows = conn.execute(
        text(
            "SELECT DISTINCT table_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND column_name = 'tenant_id'"
        )
    ).scalars()
    return sorted({*rows, *TENANT_COLUMN_EXCEPTIONS})


def check_extensions(conn: Connection) -> list[Check]:
    have = set(conn.execute(text("SELECT extname FROM pg_extension")).scalars())
    out = [Check(f"extension {e}", "PASS" if e in have else "FAIL") for e in EXTENSIONS]
    ver = conn.execute(
        text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
    ).scalar()
    if ver:
        major_minor = tuple(int(p) for p in str(ver).split(".")[:2])
        ok = major_minor >= (0, 8)  # hnsw.iterative_scan (ADR-011)
        out.append(Check("pgvector >= 0.8 (iterative scan)", "PASS" if ok else "FAIL", f"v{ver}"))
    return out


def check_roles(conn: Connection) -> list[Check]:
    out: list[Check] = []
    rows = {
        r.rolname: r
        for r in conn.execute(
            text("SELECT rolname, rolsuper, rolbypassrls, rolcreatedb, rolcreaterole FROM pg_roles")
        )
    }
    for role in APP_ROLES:
        r = rows.get(role)
        if r is None:
            out.append(Check(f"role {role} exists", "FAIL"))
            continue
        bad = [n for n, v in (("SUPERUSER", r.rolsuper), ("BYPASSRLS", r.rolbypassrls),
                              ("CREATEDB", r.rolcreatedb), ("CREATEROLE", r.rolcreaterole)) if v]  # fmt: skip
        out.append(
            Check(
                f"role {role} has no privileged attributes",
                "FAIL" if bad else "PASS",
                ",".join(bad),
            )
        )
    owned = conn.execute(
        text(
            "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tableowner = 'legalai_app'"
        )
    ).scalar_one()
    out.append(
        Check("legalai_app owns no tables (no DDL)", "PASS" if owned == 0 else "FAIL", str(owned))
    )
    can_ddl = conn.execute(
        text("SELECT has_schema_privilege('legalai_app', 'public', 'CREATE')")
    ).scalar_one()
    out.append(Check("legalai_app cannot CREATE in schema public", "FAIL" if can_ddl else "PASS"))
    return out


def check_rls(conn: Connection) -> list[Check]:
    out: list[Check] = []
    for table in _tenant_tables(conn):
        row = conn.execute(
            text(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = to_regclass(:t)"
            ),
            {"t": f"public.{table}"},
        ).one_or_none()
        policies = conn.execute(
            text("SELECT count(*) FROM pg_policies WHERE schemaname = 'public' AND tablename = :t"),
            {"t": table},
        ).scalar_one()
        if row is None:
            out.append(Check(f"RLS on {table}", "FAIL", "table missing"))
            continue
        ok = row.relrowsecurity and row.relforcerowsecurity and policies >= 1
        out.append(
            Check(
                f"RLS ENABLE+FORCE and policies on {table}",
                "PASS" if ok else "FAIL",
                f"enabled={row.relrowsecurity} forced={row.relforcerowsecurity} policies={policies}",
            )
        )
    return out


def check_behaviour(conn: Connection) -> list[Check]:
    """Behaviour, not just catalog flags: act as the app role and try to break the rules."""
    out: list[Check] = []
    conn.execute(text("SET LOCAL ROLE legalai_app"))
    try:
        seen = conn.execute(text("SELECT count(*) FROM tenants")).scalar_one()
        out.append(
            Check(
                "fail-closed: no tenant context sees nothing (not even PUBLIC)",
                "PASS" if seen == 0 else "FAIL",
                f"{seen} rows",
            )
        )
        try:
            with conn.begin_nested():
                conn.execute(text("UPDATE audit_log SET output_text = 'x'"))
            out.append(
                Check("audit_log rejects UPDATE for the app role", "FAIL", "update was allowed")
            )
        except Exception:
            out.append(Check("audit_log rejects UPDATE for the app role", "PASS"))
        try:
            with conn.begin_nested():
                conn.execute(text("CREATE TABLE doctor_probe (x int)"))
            out.append(Check("app role cannot run DDL", "FAIL", "CREATE TABLE succeeded"))
        except Exception:
            out.append(Check("app role cannot run DDL", "PASS"))
    finally:
        conn.execute(text("RESET ROLE"))
    return out


# (config, document word, query word): each pair differs only by accent/case. One word per probe,
# and the query must keep its term: a config that drops the term would otherwise "match" on the rest.
_FOLD_PROBES = (
    ("legal_es", "artículo", "ARTICULO"),
    ("legal_es", "rescisión", "rescision"),
    ("legal_es", "Trabajador", "trabajador"),
    ("legal_en", "Retaliate", "RETALIATE"),
)


def check_search_config(conn: Connection) -> list[Check]:
    out: list[Check] = []
    for cfg, doc, q in _FOLD_PROBES:
        try:
            row = conn.execute(
                text(
                    f"SELECT to_tsvector('{cfg}', :d) @@ websearch_to_tsquery('{cfg}', :q), "
                    f"numnode(websearch_to_tsquery('{cfg}', :q))"
                ),
                {"d": doc, "q": q},
            ).one()
            ok = bool(row[0]) and row[1] > 0
            out.append(
                Check(
                    f"lexical arm folds accents and case ({cfg}: {doc} ~ {q})",
                    "PASS" if ok else "FAIL",
                )
            )
        except Exception as exc:
            out.append(Check(f"text search config {cfg}", "FAIL", str(exc).splitlines()[0]))
    return out


def check_generations(conn: Connection) -> list[Check]:
    from app.ingestion.chunker import CHUNKER_VERSION
    from app.ops.tripwires import collect_metrics

    m = collect_metrics(conn)
    gens = conn.execute(
        text("SELECT id, status, chunker_version FROM index_generations ORDER BY id")
    ).all()
    active = [g for g in gens if g.status == "active"]
    building = [str(g.id) for g in gens if g.status == "building"]
    live_cv = active[0].chunker_version if active else None
    if active and live_cv is None:  # generation 1 as migrated: read it from its chunks
        live_cv = conn.execute(
            text("SELECT min(chunker_version) FROM chunks WHERE generation = :g"),
            {"g": active[0].id},
        ).scalar()
    return [
        Check("exactly one index generation is active (ADR-006)",
              "PASS" if len(active) == 1 else "FAIL",
              f"active {active[0].id}" if active else "none"),
        Check("no index generation left half-built (ADR-006)",
              "PASS" if not building else "WARN",
              "none" if not building else f"building: {', '.join(building)} "
              "(fill + activate, or prune)"),
        Check("the live index was cut by this code's chunker (ADR-006)",
              "PASS" if live_cv in (None, CHUNKER_VERSION) else "WARN",
              f"code v{CHUNKER_VERSION}, live v{live_cv}" + (
                  "" if live_cv in (None, CHUNKER_VERSION)
                  else ": new documents are refused until `app.ingestion.rebuild` builds and "
                  "activates a generation")),
        Check("one embedding/chunker generation is live (invariant 5)",
              "PASS" if m["live_generations"] <= 1 else "FAIL", f"{int(m['live_generations'])} live"),
        Check("no chunk exceeds the embedder window (ADR-012)",
              "PASS" if m["chunks_exceeding_window"] == 0 else "WARN",
              f"{int(m['chunks_exceeding_window'])} would be truncated"),
    ]  # fmt: skip


def check_repo(settings: Settings, registry: AliasRegistry | None = None) -> list[Check]:
    """`registry` defaults to the pins the API loads (config/models.local.yaml): checking a blank
    registry reported "unpinned" for a stack that was in fact pinned."""
    from app.orchestration.aliases import ALL_ALIASES
    from app.orchestration.pins import load_registry
    from app.prompts.composer import ManifestError, verify_manifest

    out: list[Check] = []
    try:
        verify_manifest()
        out.append(Check("prompt versions match their pinned hashes", "PASS"))
    except ManifestError as exc:
        out.append(Check("prompt versions match their pinned hashes", "FAIL", str(exc)))
    reg = registry if registry is not None else load_registry()
    unpinned = [a for a in ALL_ALIASES if not reg.spec(a).pinned]
    out.append(Check("LLM aliases pinned to verified model ids", "WARN" if unpinned else "PASS",
                     f"unpinned: {', '.join(unpinned)}" if unpinned else ""))  # fmt: skip
    out.append(Check("refusal tau calibrated (ADR-007)", "WARN" if settings.refusal_tau is None else "PASS",
                     "tau is None: the gate refuses to run" if settings.refusal_tau is None else f"tau={settings.refusal_tau}"))  # fmt: skip
    out.append(check_ocr(settings))
    out.append(check_model_residency())
    return out


def _windows_env(name: str) -> str | None:
    """A variable from the Windows user, then machine, environment (where the tray Ollama reads it).
    `sys.platform` (not `os.name`) so mypy skips this branch when it checks for Linux, as CI does."""
    if sys.platform == "win32":
        import winreg

        for hive, key in ((winreg.HKEY_CURRENT_USER, "Environment"),
                          (winreg.HKEY_LOCAL_MACHINE,
                           r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):  # fmt: skip
            try:
                with winreg.OpenKey(hive, key) as k:
                    return str(winreg.QueryValueEx(k, name)[0])
            except OSError:
                continue
    return None


def check_model_residency(env: dict[str, str] | None = None) -> Check:
    """ADR-041 (measured 2026-11-26): with Ollama keeping one model at a time, every turn unloads the drafting
    model to embed the query and reloads it to generate (~20 s), then reloads the embedder (~4.5 s): the median
    answer went from 61 s to 28 s on the same cases with OLLAMA_MAX_LOADED_MODELS=3. The running server's
    environment cannot be read, so this checks the variable it is started with (process, then the Windows user
    and machine scopes)."""
    import os

    value = (env if env is not None else os.environ).get("OLLAMA_MAX_LOADED_MODELS")
    if value is None and env is None:
        value = _windows_env("OLLAMA_MAX_LOADED_MODELS")
    name = "Ollama keeps the embedder and the drafting model loaded (ADR-041)"
    if value is None or not value.strip().isdigit() or int(value) < 2:
        return Check(
            name,
            "WARN",
            "OLLAMA_MAX_LOADED_MODELS < 2 or unset: every answer reloads the models (~25 s)",
        )
    return Check(name, "PASS", f"OLLAMA_MAX_LOADED_MODELS={value}")


def check_ocr(settings: Settings) -> Check:
    """ADR-030: without Tesseract a scanned PDF fails with `ocr_unavailable`. A WARN, not a FAIL:
    every other upload and the whole query path work without it."""
    from app.ingestion.ocr import OcrConfig, OcrEngine

    cfg = OcrConfig.from_settings(settings)
    engine = OcrEngine.find(cfg)
    if engine is None:
        return Check("OCR engine for scanned PDFs (ADR-030)", "WARN",
                     "Tesseract not found: scanned uploads will fail")  # fmt: skip
    try:
        version, missing = engine.version(), engine.missing_languages()
    except Exception as exc:
        return Check(
            "OCR engine for scanned PDFs (ADR-030)", "WARN", f"Tesseract does not run: {exc}"
        )
    if missing:
        return Check("OCR engine for scanned PDFs (ADR-030)", "WARN",
                     f"tesseract {version}: no language data for {', '.join(missing)}")  # fmt: skip
    return Check("OCR engine for scanned PDFs (ADR-030)", "PASS",
                 f"tesseract {version}, {engine.languages}")  # fmt: skip


WATCH_STALE_DAYS = 3  # the watcher runs daily; three missed days is worth a warning


def check_reforms(conn: Connection, tau_path: Path | None = None) -> list[Check]:
    """ADR-017: the reform watcher ran recently, no source is blocked, and tau was calibrated on the
    corpus in use (a reform changes the scores tau was measured on)."""
    out: list[Check] = []
    last = conn.execute(
        text(
            "SELECT max(checked_at) AS at, now() - max(checked_at) > make_interval(days => :d) AS old "
            "FROM source_checks"
        ),
        {"d": WATCH_STALE_DAYS},
    ).one()
    if last.at is None:
        out.append(Check("reform watcher has run (ADR-017)", "WARN",
                         "never: python -m app.ingestion.watch (dev-up.ps1 -ScheduleReforms)"))  # fmt: skip
    else:
        out.append(Check("reform watcher has run (ADR-017)", "WARN" if last.old else "PASS",
                         f"last check {last.at:%Y-%m-%d %H:%M}"))  # fmt: skip
    blocked = (
        conn.execute(
            text(
                "SELECT official_id FROM (SELECT DISTINCT ON (official_id) official_id, outcome "
                "FROM source_checks WHERE official_id NOT LIKE 'news:%' "
                "ORDER BY official_id, checked_at DESC) x "
                "WHERE outcome IN ('blocked','failed') ORDER BY official_id"
            )
        )
        .scalars()
        .all()
    )
    out.append(Check("official sources reachable by the watcher", "WARN" if blocked else "PASS",
                     f"blocked/failed: {', '.join(blocked)}" if blocked else ""))  # fmt: skip
    path = tau_path or Path(__file__).resolve().parents[1] / "config" / "retrieval.local.yaml"
    changed = conn.execute(text("SELECT max(detected_at)::date FROM corpus_changes")).scalar()
    if changed is not None and path.exists():
        import yaml

        calibrated = str((yaml.safe_load(path.read_text("utf-8")) or {}).get("calibrated_on", ""))
        stale = calibrated < changed.strftime("%Y%m%d")
        out.append(Check("tau calibrated after the last reform (ADR-007/017)",
                         "WARN" if stale else "PASS",
                         f"tau {calibrated}, corpus changed {changed:%Y%m%d}: "
                         "re-run python -m evals.calibrate_tau" if stale else ""))  # fmt: skip
    return out


def check_dated_repeals(conn: Connection, today: date | None = None) -> list[Check]:
    """ADR-102/105: a Texas section repealed from a FUTURE date ("Repealed by Acts ..., eff.
    April 1, 2027.") stays in force until then, because the grammar reads the date at parse time.
    Once the date passes, the live index still shows it in force until the law is parsed again."""
    from app.ingestion.normalizer_us import repeal_date

    day = today or date.today()
    rows = conn.execute(
        text(
            "SELECT d.official_id, c.text FROM chunks c JOIN documents d ON d.id = c.document_id "
            "WHERE c.generation = (SELECT id FROM index_generations WHERE status = 'active') "
            "AND c.country = 'US' AND c.is_current AND d.valid_to IS NULL "
            "AND c.text ~ 'Repealed by .*eff\\.'"
        )
    ).all()
    due: dict[str, int] = {}
    for r in rows:
        if any(
            (d := repeal_date(ln.strip())) is not None and d <= day for ln in r.text.splitlines()
        ):
            due[r.official_id] = due.get(r.official_id, 0) + 1
    detail = ", ".join(f"{k} {v}" for k, v in sorted(due.items()))
    return [Check("no dated repeal has taken effect since its law was parsed (ADR-102)",
                  "WARN" if due else "PASS",
                  f"{detail}: python -m app.ingestion.rebuild build --tree-fallback, then activate"
                  if due else "")]  # fmt: skip


def check_freshness(conn: Connection, now: datetime | None = None) -> list[Check]:
    """ADR-111/114: every law followed by itself was looked at lately, none is failing, and no
    detect-only law lists a different file than the one held (a person must bring it)."""
    from app.ingestion.discover import watched_sources
    from app.ingestion.freshness import collect

    rows = collect(
        conn, watched_sources(conn), now=now or datetime.now(UTC), stale_days=WATCH_STALE_DAYS
    )
    out: list[Check] = []
    for status, name, hint in (
        ("detected", "no law lists a different file than the one held (ADR-114)",
         "bring the new file through the inbox"),
        ("failing", "no followed law's source is failing (ADR-111)", "see source_checks"),
        ("stale", "every followed law was checked in the last days (ADR-111)",
         "run dev-up.ps1 -WatchReforms"),
        ("never", "every followed law has been visited by the watcher (ADR-111)",
         "run dev-up.ps1 -WatchReforms"),
    ):  # fmt: skip
        hit = sorted(r.key for r in rows if r.status == status)
        shown = ", ".join(hit[:8]) + (f" (+{len(hit) - 8})" if len(hit) > 8 else "")
        out.append(Check(name, "WARN" if hit else "PASS", f"{shown}: {hint}" if hit else ""))
    return out


def check_news(conn: Connection) -> list[Check]:
    """ADR-027: the news feed was refreshed recently (it runs with the daily reform watcher). Press
    sources are not legal sources: one of them failing is reported here, never as a blocked law."""
    last = conn.execute(
        text(
            "SELECT max(refreshed_at) AS at, now() - max(refreshed_at) > make_interval(days => :d) "
            "AS old FROM news_items"
        ),
        {"d": WATCH_STALE_DAYS},
    ).one()
    if last.at is None:
        return [Check("news feed refreshed (ADR-027)", "WARN",
                      "never: python -m app.news.pipeline (runs with dev-up.ps1 -WatchReforms)")]  # fmt: skip
    return [Check("news feed refreshed (ADR-027)", "WARN" if last.old else "PASS",
                  f"last refresh {last.at:%Y-%m-%d %H:%M}")]  # fmt: skip


DB_CHECKS: tuple[Callable[[Connection], list[Check]], ...] = (
    check_extensions, check_roles, check_rls, check_behaviour, check_search_config, check_generations,
    check_reforms, check_dated_repeals, check_freshness, check_news,
)  # fmt: skip


def run_all(
    conn: Connection, settings: Settings, registry: AliasRegistry | None = None
) -> list[Check]:
    results: list[Check] = []
    for fn in DB_CHECKS:
        results.extend(fn(conn))
    results.extend(check_repo(settings, registry))
    return results


def main(argv: list[str] | None = None) -> int:
    import argparse

    from app.main import load_tau  # tau from the calibration record, exactly as the API loads it

    parser = argparse.ArgumentParser(prog="python -m app.doctor")
    parser.add_argument("--database", help="database to check (default: the configured one)")
    args = parser.parse_args(argv)
    settings = load_tau(get_settings())
    engine = create_engine(settings.superuser_url(args.database))
    try:
        with engine.connect() as conn:
            results = run_all(conn, settings)
            conn.rollback()
    except Exception as exc:
        sys.stdout.write(
            f"FAIL  cannot reach the database: {exc}\n  start it: docker compose up -d postgres\n"
        )
        return 1
    finally:
        engine.dispose()
    width = max(len(c.name) for c in results)
    for c in results:
        sys.stdout.write(f"{c.status:4}  {c.name:<{width}}  {c.detail}\n")
    counts = {s: sum(c.status == s for c in results) for s in ("PASS", "WARN", "FAIL")}
    sys.stdout.write(
        f"\n{counts['PASS']} passed, {counts['WARN']} warnings, {counts['FAIL']} failed\n"
    )
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
