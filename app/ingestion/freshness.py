"""Freshness report (ADR-111): for every law the corpus holds, is it kept up to date by the
reform watcher, or only when a person brings the new file?

    python -m app.ingestion.freshness [--out report.md] [--country MX] [--stale-days 3]
        [--manual-days 180] [--json report.json]

Read-only: it reads the registry (`corpus.py` plus approved sources), the live version of each
law (`documents`) and the watcher's own log (`source_checks`). It checks nothing on the network
and writes nothing but the report file. Exit code 1 when an automatic source is failing or has
not been checked recently (a person has to look), 0 otherwise; manual sources never fail the run,
they are listed with the age of the version in use.

Modes (how a reform reaches the corpus):

* ``url``      official file at a fixed URL, checked daily (conditional GET);
* ``listing``  an official listing page is read and the newest matching file followed (ADR-066/069);
* ``leginfo``  California's official bulk archive (ADR-026);
* ``approved`` approved by an operator from an official index (ADR-026), then like ``url``;
* ``detect``   the official listing is read and a different file is reported, never fetched
               (ADR-114);
* ``manual``   no fixed official file (`inbox_only`): a reform is seen only when a person drops
               the new file in ``data/corpus/inbox/``.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy import Connection, create_engine, text

from app.db.session import PUBLIC_CORPUS_TENANT_ID, tenant_transaction
from app.ingestion.corpus import CorpusDoc
from app.ingestion.discover import watched_sources
from app.settings import get_settings

Mode = Literal["url", "listing", "leginfo", "approved", "detect", "manual"]
Status = Literal["ok", "stale", "failing", "never", "manual", "detected", "not_loaded"]

_GOOD = ("unchanged", "ingested", "indexed")


@dataclass(frozen=True)
class Row:
    key: str
    title: str
    country: str
    place: str  # state code, municipality or FED
    mode: Mode
    status: Status
    version: str | None
    valid_from: date | None
    loaded_days: int | None  # days since the version in use entered the corpus
    checked_days: int | None  # days since the watcher last looked (automatic modes)
    last_outcome: str | None
    detail: str


def mode_of(d: CorpusDoc) -> Mode:
    """How a reform of this law reaches the corpus."""
    if d.approved:
        return "approved"
    if d.fetch == "leginfo":
        return "leginfo"
    if d.detect_only and d.listing_url:  # ADR-114: sees the reform, a person brings the file
        return "detect"
    if d.listing_url:
        return "listing"
    if d.inbox_only or not d.source_url:
        return "manual"
    return "url"


def place_of(d: CorpusDoc) -> str:
    _, _, state, municipality = d.jurisdiction
    return municipality or state or "FED"


def classify(
    mode: Mode,
    *,
    loaded: bool,
    checked_days: int | None,
    last_outcome: str | None,
    stale_days: int,
) -> Status:
    """Pure rule: automatic sources must have been looked at lately and not be failing."""
    if not loaded:
        return "not_loaded"
    if mode == "manual":
        return "manual"
    if checked_days is None:
        return "never"
    if last_outcome in ("failed", "blocked"):
        return "failing"
    if last_outcome == "detected":  # ADR-114: a different file is listed; a person must act
        return "detected"
    if checked_days > stale_days:
        return "stale"
    return "ok"


def _days(then: datetime | None, now: datetime) -> int | None:
    return None if then is None else max(0, (now - then).days)


def collect(
    conn: Connection, docs: tuple[CorpusDoc, ...], *, now: datetime, stale_days: int
) -> list[Row]:
    current = {
        r.official_id: r
        for r in conn.execute(
            text(
                "SELECT DISTINCT ON (official_id) official_id, version_label, valid_from, "
                "ingested_at FROM documents WHERE tenant_id = public_corpus_id() "
                "AND valid_to IS NULL ORDER BY official_id, ingested_at DESC"
            )
        )
    }
    latest = {
        r.official_id: r
        for r in conn.execute(
            text(
                "SELECT DISTINCT ON (official_id) official_id, checked_at, outcome, detail "
                "FROM source_checks WHERE tenant_id = public_corpus_id() "
                "ORDER BY official_id, checked_at DESC"
            )
        )
    }
    rows: list[Row] = []
    for d in docs:
        cur = current.get(d.key)
        chk = latest.get(d.key)
        mode = mode_of(d)
        checked = _days(chk.checked_at, now) if chk else None
        status = classify(
            mode,
            loaded=cur is not None,
            checked_days=checked,
            last_outcome=chk.outcome if chk else None,
            stale_days=stale_days,
        )
        rows.append(
            Row(
                key=d.key,
                title=d.title,
                country=d.country,
                place=place_of(d),
                mode=mode,
                status=status,
                version=cur.version_label if cur else None,
                valid_from=cur.valid_from if cur else None,
                loaded_days=_days(cur.ingested_at, now) if cur else None,
                checked_days=checked,
                last_outcome=chk.outcome if chk else None,
                detail=(chk.detail or "")[:160] if chk else "",
            )
        )
    return rows


def summarize(rows: list[Row]) -> dict[str, dict[str, int]]:
    """Counts per place: how many laws, how many followed automatically."""
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        c = out.setdefault(f"{r.country}-{r.place}", {"laws": 0, "auto": 0, "manual": 0})
        c["laws"] += 1
        c["manual" if r.mode in ("manual", "detect") else "auto"] += 1
    return out


def render(rows: list[Row], *, now: datetime, manual_days: int) -> str:
    total = len(rows)
    auto = [r for r in rows if r.mode not in ("manual", "detect")]
    manual = [r for r in rows if r.mode in ("manual", "detect")]
    watching = sum(1 for r in manual if r.mode == "detect")
    by_status = {
        s: sum(1 for r in rows if r.status == s)
        for s in ("ok", "stale", "failing", "never", "manual", "detected", "not_loaded")
    }
    lines = [
        f"# Informe de actualización del corpus ({now:%Y-%m-%d})",
        "",
        f"{total} leyes en el registro: **{len(auto)} se siguen solas** (el vigilante las revisa "
        f"cada día), **{len(manual)} solo cuando una persona deja el archivo nuevo** en "
        "`data/corpus/inbox/`"
        + (
            f" (de ellas, **{watching} se vigilan**: el vigilante lee la lista oficial y avisa "
            "cuando aparece un archivo distinto, ADR-114)."
            if watching
            else "."
        ),
        "",
        "| Estado | Leyes |",
        "|---|---|",
        f"| al día (revisadas hace poco) | {by_status['ok']} |",
        f"| revisión atrasada | {by_status['stale']} |",
        f"| fallando o bloqueadas | {by_status['failing']} |",
        f"| nunca revisadas | {by_status['never']} |",
        f"| manuales | {by_status['manual']} |",
        f"| reforma detectada (falta traer el archivo) | {by_status['detected']} |",
        f"| sin versión cargada | {by_status['not_loaded']} |",
        "",
        "## Por jurisdicción",
        "",
        "| Jurisdicción | Leyes | Solas | Manuales |",
        "|---|---|---|---|",
    ]
    for place, c in sorted(summarize(rows).items()):
        lines.append(f"| {place} | {c['laws']} | {c['auto']} | {c['manual']} |")
    attention = [r for r in rows if r.status in ("failing", "stale", "never", "detected")]
    lines += ["", "## Requieren atención (automáticas y vigiladas)", ""]
    if attention:
        lines += [
            "| Ley | Estado | Último resultado | Días sin revisar | Detalle |",
            "|---|---|---|---|---|",
        ]
        for r in attention:
            lines.append(
                f"| {r.key} | {r.status} | {r.last_outcome or '-'} | "
                f"{'-' if r.checked_days is None else r.checked_days} | {r.detail or '-'} |"
            )
    else:
        lines.append("Ninguna.")
    old = sorted(
        (r for r in manual if r.loaded_days is not None and r.loaded_days >= manual_days),
        key=lambda r: -(r.loaded_days or 0),
    )
    lines += ["", f"## Manuales con la versión cargada hace {manual_days} días o más", ""]
    if old:
        lines += ["| Ley | Versión | Vigencia desde | Días cargada |", "|---|---|---|---|"]
        for r in old:
            lines.append(
                f"| {r.key} | {r.version} | {r.valid_from or 'desconocida'} | {r.loaded_days} |"
            )
    else:
        lines.append("Ninguna.")
    unknown = [r for r in rows if r.valid_from is None and r.status != "not_loaded"]
    lines += [
        "",
        f"Leyes cuya fecha de vigencia se desconoce: {len(unknown)} de {total} "
        "(una consulta «a la fecha D» las rechaza, ADR-050).",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="app.ingestion.freshness")
    ap.add_argument("--out", type=Path, help="write the Markdown report here")
    ap.add_argument("--json", type=Path, help="write the rows as JSON here")
    ap.add_argument("--country", choices=("MX", "US"), help="only this country")
    ap.add_argument(
        "--stale-days",
        type=int,
        default=3,
        help="an automatic source unchecked for longer is stale",
    )
    ap.add_argument("--manual-days", type=int, default=180)
    ap.add_argument("--database", help="database name (default: legalai)")
    a = ap.parse_args(argv)
    s = get_settings()
    engine = create_engine(s.ingestor_url(a.database))
    now = datetime.now(UTC)
    try:
        with tenant_transaction(engine, PUBLIC_CORPUS_TENANT_ID, allow_public=True) as conn:
            docs = tuple(
                d for d in watched_sources(conn) if not a.country or d.country == a.country
            )
            rows = collect(conn, docs, now=now, stale_days=a.stale_days)
    finally:
        engine.dispose()
    report = render(rows, now=now, manual_days=a.manual_days)
    if a.out:
        a.out.write_text(report, encoding="utf-8")
    else:
        sys.stdout.write(report)
    if a.json:
        a.json.write_text(
            json.dumps([asdict(r) for r in rows], default=str, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
    return 1 if any(r.status in ("failing", "stale", "never", "detected") for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
