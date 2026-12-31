"""ETL canary (`app.ingestion.canary`, `.github/workflows/etl-canary.yml`): reads every source with the
real readers, never writes, honours robots.txt and reports each failure kind. The network is a fake;
the pages are the real ones, saved and trimmed."""

from __future__ import annotations

import dataclasses
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

from app.ingestion import canary
from app.ingestion.canary import Canary, report
from app.ingestion.corpus import BY_KEY, CORPUS, LEGINFO
from app.ingestion.indexes import INDEXES
from app.ingestion.net import FetchResult
from app.news.sources import BY_ID
from app.settings import Settings
from tests.lawtext import FakeFetcher, ok
from tests.news.test_news import JORNADA, NEXOS, SCJN
from tests.reforms.test_corpus_discovery import LISTING, PAGE, ZIP_URL

ROOT = Path(__file__).resolve().parents[2]
DIP = dataclasses.replace(INDEXES["DIP_FED"], min_entries=1)  # the fixture keeps 9 rows
NEWS = tuple(BY_ID[k] for k in ("scjn", "juego_corte", "jornada_politica"))
ROBOTS = {
    "https://www.diputados.gob.mx/robots.txt", "https://www.hcnl.gob.mx/robots.txt",
    "https://www.monterrey.gob.mx/robots.txt", "https://downloads.leginfo.legislature.ca.gov/robots.txt",
    "https://www.scjn.gob.mx/robots.txt", "https://eljuegodelacorte.nexos.com.mx/robots.txt",
    "https://www.jornada.com.mx/robots.txt",
    # corpus expansion 2026-11-28
    "https://www.congresobc.gob.mx/robots.txt", "https://congreso-gto.s3.amazonaws.com/robots.txt",
    "https://congresoweb.congresojal.gob.mx/robots.txt",
    "https://www.congresogto.gob.mx/robots.txt",  # ADR-066: Guanajuato's listing page
    # ADR-095: Aguascalientes, State of Mexico, Querétaro, Zacatecas
    "https://congresoags.gob.mx/robots.txt", "https://legislacion.edomex.gob.mx/robots.txt",
    # ADR-096: Coahuila, Sinaloa (the Gaceta's file server on port 3001), Chiapas
    "https://congresocoahuila.gob.mx/robots.txt", "https://gaceta.congresosinaloa.gob.mx:3001/robots.txt",
    "https://www.congresochiapas.gob.mx/robots.txt",
    "https://site.legislaturaqueretaro.gob.mx/robots.txt", "https://www.congresozac.gob.mx/robots.txt",
    # ADR-097: Campeche and Guerrero publish fixed files
    "https://legislacion.congresocam.gob.mx/robots.txt", "https://congresogro.gob.mx/robots.txt",
    # ADR-098: Hidalgo and Tlaxcala publish fixed files
    "https://www.congreso-hidalgo.gob.mx/robots.txt", "https://congresodetlaxcala.gob.mx/robots.txt",
}  # fmt: skip
GTO = BY_KEY["CC_GTO"]
# ADR-095: Baja California Sur (Word), Yucatán (prepared), Mérida and every new US source are inbox-only
ADR095_INBOX = {
    k for k in BY_KEY
    if BY_KEY[k].inbox_only  # ADR-111: Baja California Sur is now followed (its Word files)
    and (k.endswith(("_BCS", "_YUC", "_MER"))
    or (k.startswith(("US_", "CA_", "TX_", "FL_")) and k not in ("CA_LABOR_CODE", "TX_LABOR_CODE", "FL_LABOR")))
}  # fmt: skip
# ADR-096: Sonora (a new file per version), Tamaulipas (Word), Tijuana and León, the texts prepared by a
# declared rule or read from the PDF's text layer, and every new US source are inbox-only
ADR096_INBOX = {
    k for k in BY_KEY
    if BY_KEY[k].inbox_only  # ADR-111: Tamaulipas is now followed (its Word files)
    and (k.endswith(("_SON", "_TAMPS", "_TIJ", "_LEON"))
         or k.startswith(("WA_", "IL_", "NM_"))
         or (k.startswith("AZ_") and k != "AZ_LABOR"))
} | {"CC_COAH", "CP_COAH", "CP_CHIS", "CF_CHIS", "CC_CHIS", "CPC_CHIS", "CONST_CHIS"}  # fmt: skip
# ADR-097: Durango (prepared), Quintana Roo, Colima and Puebla (a new name per reform, or prepared) and
# the two prepared Guerrero texts are inbox-only
ADR097_INBOX = {k for k in BY_KEY if k.endswith(("_QROO", "_COL", "_PUE"))} | {
    "CP_GRO",
    "CE_GRO",
}
# ADR-098: Tabasco files each reform under its upload month
# (ADR-111: six of the seven are now followed from the official laws page; the Civil Procedure Code is not on it)
ADR098_INBOX = {k for k in BY_KEY if k.endswith("_TAB") and BY_KEY[k].inbox_only}
# ADR-100: Morelos' texts need the declared `morelos` preparation
# (ADR-111: Durango, Nayarit and Morelos now declare their preparation and are watched by URL)
ADR100_INBOX = {k for k in BY_KEY if k.endswith("_CDMX")}
# ADR-110: the new branches of BC, GTO, JAL, MICH and NL, Chihuahua and Veracruz: those without an official URL
ADR110_INBOX = {
    k
    for k, d in BY_KEY.items()
    if d.inbox_only
    and k.endswith(("_NL", "_GTO", "_JAL", "_BC", "_MICH", "_CHIH", "_VER"))
    and k not in {"CC_NL", "CC_BC", "CC_MICH", "CC_GTO", "CC_JAL", "CC_CHIH"}
}
# ADR-112: San Luis Potosí, brought through the inbox (its Congress does not answer)
ADR112_INBOX = {k for k in BY_KEY if k.endswith("_SLP")}
# ADR-121: Oaxaca, brought through the inbox the same way
ADR121_INBOX = {k for k in BY_KEY if k.endswith("_OAX")}
# ADR-114: a detect-only source is read through its listing (outcome ok), not "inbox"
DETECT_ONLY = {k for k, d in BY_KEY.items() if d.detect_only}
# ADR-123: followed since, by fixed URL, by listing or read from the PDF's own text layer
ADR123_FOLLOWED = {
    "CC_COAH", "CP_COAH", "CPC_NL", "CPA_NL", "CPC_CHIH", "CPF_CHIH", "CP_GRO", "CE_GRO",
    "CONST_GTO", "CE_GTO", "CONST_CHIS", "CC_CHIS", "CPC_CHIS", "CF_CHIS", "CP_CHIS",
} | {k for k in BY_KEY if k.endswith("_VER")}  # fmt: skip
# ADR-125: Colima, through the lists of its legislation page (plantilla_datos.php), and Sonora, through
# the Congress' public service (publico/ley)
ADR125_FOLLOWED = {k for k in BY_KEY if k.endswith(("_COL", "_SON"))}
INBOX_ONLY = (
    (
        {"CC_MICH", "TX_LABOR_CODE", "FL_LABOR", "AZ_LABOR"}
        | ADR110_INBOX
        | ADR112_INBOX
        | ADR121_INBOX
        | ADR095_INBOX
        | ADR096_INBOX
        | ADR097_INBOX
        | ADR098_INBOX
        | ADR100_INBOX
    )
    - DETECT_ONLY
    - ADR123_FOLLOWED
    - ADR125_FOLLOWED
)


def healthy_routes() -> dict[str, FetchResult | list[FetchResult]]:
    routes: dict[str, FetchResult | list[FetchResult]] = {r: FetchResult(404) for r in ROBOTS}
    for d in CORPUS:
        if d.fetch == "file" and d.source_url:
            routes[d.source_url] = FetchResult(200, b"", size=1000)
    routes[LEGINFO] = ok(LISTING)
    # ADR-066/069/111: every official listing page links the file each of its laws is held at; the
    # Baja California page shows its codes only after the selector's postback
    from tests.ingestion.test_listing import BC_FORM_PAGE

    pages: dict[str, list[str]] = {}
    forms: set[str] = set()
    for d in CORPUS:
        if d.listing_url and d.source_url:
            pages.setdefault(d.listing_url, []).append(d.source_url)
            if d.listing_form:
                forms.add(d.listing_url)
    apis: dict[str, list[dict[str, object]]] = {}
    for d in CORPUS:  # ADR-125: a JSON list names each law's current file by its uuid
        if d.listing_url and d.listing_api and d.source_url:
            pages.pop(d.listing_url, None)
            law_id, kind = d.listing_api
            uuid = d.source_url.rsplit("=", 1)[1]
            apis.setdefault(d.listing_url, []).append({"idLey": law_id, "archivos": {kind: uuid}})
    for url, records in apis.items():
        page = {"paginacion": {"total": len(records)}, "resultado": records}
        routes[url] = ok(json.dumps(page).encode())
    for url, links in pages.items():
        body = "".join(f'<a href="{u}">vigente</a>' for u in links).encode()
        if url in forms:
            routes[url] = ok(BC_FORM_PAGE)
            routes[f"POST {url}"] = ok(body)
        else:
            routes[url] = ok(body)
    routes[DIP.url] = ok(PAGE)
    routes[BY_ID["scjn"].url or ""] = ok(SCJN)
    routes[BY_ID["juego_corte"].url or ""] = ok(NEXOS)
    routes[BY_ID["jornada_politica"].url or ""] = ok(JORNADA)
    return routes


class Sized(FakeFetcher):
    """HEAD of the archive reports a size without holding 1.2 GB in memory."""

    size = 1_292_263_530

    def get(self, url: str, **kw: object) -> FetchResult:  # type: ignore[override]
        if kw.get("method") == "HEAD" and url == ZIP_URL:
            self.calls.append(("HEAD", url, None, None))
            return FetchResult(200, b"", '"w1"', None, size=self.size)
        return super().get(url, **kw)  # type: ignore[arg-type]


def fetcher(size: int = 1_292_263_530, **over: FetchResult) -> Sized:
    f = Sized({**healthy_routes(), **over})
    f.size = size
    return f


def run(f: FakeFetcher) -> dict[str, canary.Check]:
    return {c.key: c for c in Canary(f).run(CORPUS, (DIP,), NEWS)}


def test_every_source_read_with_the_real_readers_and_nothing_else() -> None:
    f = fetcher()
    checks = run(f)
    assert {c.outcome for c in checks.values()} == {"ok", "inbox"}, {
        k: c.detail for k, c in checks.items()
    }
    # declared inbox-only sources are listed as such, never probed and never a problem
    assert {k for k, c in checks.items() if c.outcome == "inbox"} == INBOX_ONLY
    assert checks["index:DIP_FED"].items == 9
    assert (checks["news:scjn"].items, checks["news:juego_corte"].items) == (4, 2)
    assert "pubinfo_2025.zip" in checks["CA_LABOR_CODE"].detail
    laws = [c for c in f.calls if c[1] in {d.source_url for d in CORPUS if d.fetch == "file"}]
    assert all(c[0] == "HEAD" for c in laws), "a law is never downloaded by the canary"
    assert not any(c[0] == "GET" and c[1] == ZIP_URL for c in f.calls), "never the 1.2 GB archive"
    # one request per source and method; Baja California's page is read once per selector it is
    # asked for (codes, constitution, laws: ADR-114), each a GET plus its form's POST
    bc = BY_KEY["CC_BC"].listing_url
    per_url = [(c[0], c[1]) for c in f.calls if not c[1].endswith("/robots.txt") and c[1] != bc]
    assert len(per_url) == len(set(per_url)), "one request per source"
    forms = {d.listing_form for d in CORPUS if d.listing_url == bc}
    assert [c[0] for c in f.calls if c[1] == bc] == ["GET", "POST"] * len(forms)
    hosts = [c[1] for c in f.calls if c[1].endswith("/robots.txt")]
    assert len(hosts) == len(set(hosts)), "robots.txt once per host"


def test_each_failure_kind_is_named_and_the_others_still_run() -> None:
    lft, scjn = BY_KEY["LFT"].source_url or "", BY_ID["scjn"].url or ""
    f = fetcher(
        size=5_000,  # California's archive suddenly tiny: something changed
        **{
            lft: FetchResult(403, error="HTTP 403"),
            scjn: ok(b"<html><body>en mantenimiento</body></html>"),
            DIP.url: FetchResult(0, error="TimeoutError: timed out"),
            "https://www.jornada.com.mx/robots.txt": FetchResult(
                200, b"User-agent: *\nDisallow: /rss/"
            ),
        },
    )
    c = run(f)
    assert c["LFT"].outcome == "blocked" and c["LFT"].http_status == 403
    assert c["news:scjn"].outcome == "layout"
    assert c["index:DIP_FED"].outcome == "unreachable"
    assert c["news:jornada_politica"].outcome == "robots"
    assert not any(x[1] == BY_ID["jornada_politica"].url for x in f.calls), "robots said no"
    assert c["CA_LABOR_CODE"].outcome == "layout"
    assert c["CPF"].outcome == "ok" and c["news:juego_corte"].outcome == "ok"


def test_a_real_index_with_too_few_rows_is_a_layout_change() -> None:
    real = INDEXES["DIP_FED"]  # min_entries 200; the fixture has 9 rows
    c = {x.key: x for x in Canary(fetcher()).run((), (real,), ())}
    assert c["index:DIP_FED"].outcome == "layout" and "changed shape" in c["index:DIP_FED"].detail


def test_a_crashing_reader_is_reported_not_raised() -> None:
    class Boom(FakeFetcher):
        def get(self, url: str, **kw: object) -> FetchResult:  # type: ignore[override]
            if "robots" in url:
                return FetchResult(404)
            raise RuntimeError("socket closed")

    [c] = Canary(Boom({})).run((BY_KEY["LFT"],), (), ())
    assert c.outcome == "unreachable" and "socket closed" in c.detail


def test_the_report_puts_problems_first_and_counts_them() -> None:
    checks = list(
        run(
            fetcher(**{BY_KEY["CPF"].source_url or "": FetchResult(429, error="HTTP 429")})
        ).values()
    )
    text = report(checks, datetime(2026, 11, 18, 10, 23, tzinfo=UTC))
    assert f"**1 de {len(CORPUS) + 4} fuentes con problemas.**" in text
    rows = [ln for ln in text.splitlines() if ln.startswith("| `")]
    assert rows[0].startswith("| `CPF`") and "bloqueada" in rows[0]
    clean = report(list(run(fetcher()).values()), datetime(2026, 11, 18, tzinfo=UTC))
    assert f"Ninguna de las {len(CORPUS) + 4} fuentes tiene problemas." in clean


def test_the_canary_speaks_with_the_watchers_user_agent() -> None:
    assert Settings.model_fields["reform_watch_user_agent"].default == canary.USER_AGENT


def test_the_canary_needs_only_the_standard_library() -> None:
    """The workflow runs it with `uv run --no-project --isolated`: no dependency may sneak in."""
    code = (
        "import sys, app.ingestion.canary; "
        "heavy = {'pydantic', 'pydantic_settings', 'sqlalchemy', 'docling', 'torch', 'yaml'}; "
        "print(sorted(m for m in sys.modules if m.split('.')[0] in heavy))"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         check=True)  # fmt: skip
    assert out.stdout.strip() == "[]", out.stdout


def test_the_workflow_reads_only_and_holds_no_secret() -> None:
    wf = yaml.safe_load((ROOT / ".github/workflows/etl-canary.yml").read_text("utf-8"))
    on = wf.get("on") or wf.get(True)  # YAML 1.1 reads the key `on` as true
    assert "schedule" in on and "workflow_dispatch" in on
    assert wf["permissions"] == {"contents": "read", "issues": "write"}
    text = (ROOT / ".github/workflows/etl-canary.yml").read_text("utf-8")
    assert not re.search(r"\$\{\{\s*secrets\.", text), "the canary needs no secret"
    steps = wf["jobs"]["canary"]["steps"]
    run_step = next(s for s in steps if s.get("id") == "canary")
    assert (
        "--no-project --isolated" in run_step["run"] and "app.ingestion.canary" in run_step["run"]
    )
    assert not any("uv sync" in str(s.get("run", "")) for s in steps), "nothing is installed"


def test_a_listed_law_is_found_on_its_page_and_a_newer_file_is_reported() -> None:
    """ADR-066: Guanajuato publishes each reform as a new file; the canary reads its listing."""
    assert "newest listed" in run(fetcher())["CC_GTO"].detail
    newer = "https://congreso-gto.s3.amazonaws.com/uploads/reforma/pdf/3700/CCG_REF_01Marzo2026.pdf"
    page = ok(f'<a href="{GTO.source_url}">a</a><a href="{newer}">b</a>'.encode())
    f = fetcher(**{GTO.listing_url or "": page, newer: FetchResult(200, b"", size=1000)})
    c = run(f)["CC_GTO"]
    assert (c.outcome, c.url) == ("ok", newer) and "NEWER" in c.detail
    gone = run(fetcher(**{GTO.listing_url or "": ok(b"<a href='/x'>x</a>")}))["CC_GTO"]
    assert gone.outcome == "layout"
