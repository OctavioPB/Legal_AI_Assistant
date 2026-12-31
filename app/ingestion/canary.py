"""ETL canary (ADR-017/026/027): are the official sources and news feeds still there, and do our
readers still understand them? Reads, never writes: no database, no model, no secrets.

    python -m app.ingestion.canary [--report canary.md] [--json canary.json]

Standard library only (`app.ingestion.net`, `indexes`, `leginfo`, `corpus`, `app.news.sources`), so
a scheduled GitHub workflow runs it without installing the ingestion stack. Same rules as the
watcher: https, robots.txt (RFC 9309) honoured, one request per source, a refusal recorded, never
evaded. What it checks:

* every law of the static registry: a HEAD of its official URL (California: the official listing
  and a HEAD of the newest yearly archive, never the archive itself);
* every official index: one GET, parsed by its real reader; fewer than `min_entries` rows is a
  layout change;
* every network news source: one GET, parsed by its real reader; zero items is a layout change.

Exit code 1 when any source is blocked, unreachable or no longer understood. The loading itself
stays on the machine that holds the database (`dev-up.ps1 -WatchReforms`).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from functools import partial
from typing import Any, Literal

from app.ingestion.corpus import CORPUS, CorpusDoc
from app.ingestion.indexes import INDEXES, IndexLayoutError, IndexSpec, read_index
from app.ingestion.leginfo import latest_archive
from app.ingestion.listing import detection, find_listed, read_listing
from app.ingestion.net import Fetcher, FetchResult, UrllibFetcher, robots_allows
from app.news.sources import SOURCES, FeedError, NewsSource, parse_rss, parse_scjn

USER_AGENT = (
    "LegalAI-ReformWatcher/1.0"  # = Settings.reform_watch_user_agent (a test keeps them equal)
)
TIMEOUT_S = 60.0
MAX_BYTES = 20 * 1024 * 1024  # an index page or a feed; laws are only HEAD-requested
MIN_ARCHIVE_BYTES = 100 * 1024 * 1024  # California's yearly archive is ~1.2 GB

Outcome = Literal["ok", "inbox", "offsite", "blocked", "robots", "unreachable", "layout"]
# "inbox": a source declared without a fixed official file (corpus.CorpusDoc.inbox_only); listed,
# not a problem. "offsite" (ADR-124): a host of OFFSITE_HOSTS gave no answer at all (no
# connection, no robots.txt); listed, not a problem here, because those hosts never answer GitHub's
# addresses and the watcher on the demo machine checks them every day (its failures reach `doctor`,
# ADR-115). An HTTP status (404, 403...) or a changed page from those hosts is still a problem.
# Every other outcome but "ok" is one.
_FINE = ("ok", "inbox", "offsite")
# ADR-124: hosts that have not answered GitHub's runners since 2026-11-30 (robots.txt unanswered on
# every daily run) while the watcher on the demo machine, in Mexico, read the same files each day.
# A closed list, measured; a host is added only with that evidence.
OFFSITE_HOSTS = frozenset({
    "data.consejeria.cdmx.gob.mx",
    "legislacion.edomex.gob.mx",
    "congresodetlaxcala.gob.mx",
    "www.cbcs.gob.mx",
    "www.congreso-hidalgo.gob.mx",
    "www.congresogto.gob.mx",
    "www.legisver.gob.mx",  # silent on its first GitHub run (2026-12-30), read locally that day
})  # fmt: skip
Kind = Literal["law", "index", "news"]
NETWORK_NEWS: tuple[NewsSource, ...] = tuple(s for s in SOURCES if s.reader != "internal")


@dataclass(frozen=True)
class Check:
    key: str
    kind: Kind
    url: str
    outcome: Outcome
    http_status: int | None = None
    items: int | None = None
    detail: str = ""


class Canary:
    def __init__(self, fetcher: Fetcher) -> None:
        self.fetcher = fetcher
        self._robots: dict[str, bool | None] = {}
        self._listings: dict[Any, FetchResult] = {}  # ADR-111: one read per listing page

    def _robots_gate(self, key: str, kind: Kind, url: str) -> Check | None:
        host = urllib.parse.urlsplit(url).netloc
        if host not in self._robots:
            self._robots[host] = robots_allows(self.fetcher, url, USER_AGENT)
        allowed = self._robots[host]
        if allowed is False:
            return Check(key, kind, url, "robots", detail="robots.txt disallows this URL")
        if allowed is None:
            return Check(
                key, kind, url, "unreachable", detail="robots.txt did not answer (5xx/none)"
            )
        return None

    @staticmethod
    def _refused(key: str, kind: Kind, url: str, r: FetchResult) -> Check | None:
        if r.status in (401, 403, 429):
            return Check(key, kind, url, "blocked", r.status, detail=r.error or f"HTTP {r.status}")
        if not (200 <= r.status < 400):
            return Check(key, kind, url, "unreachable", r.status or None, detail=r.error or "")
        return None

    def law(self, d: CorpusDoc) -> Check:
        url = d.source_url or ""
        if d.detect_only and d.listing_url and d.listing_pattern:  # ADR-114: the listing only
            return self._detect(d)
        if not url and d.inbox_only:
            return Check(d.key, "law", url, "inbox", detail="no fixed official file: new versions "
                         "come through data/corpus/inbox/")  # fmt: skip
        if not url:
            return Check(d.key, "law", url, "unreachable", detail="no official URL in the registry")
        gate = self._robots_gate(d.key, "law", url)
        if gate:
            return gate
        if d.fetch == "leginfo":
            listing = self.fetcher.get(url)
            bad = self._refused(d.key, "law", url, listing)
            if bad:
                return bad
            archive = latest_archive(listing.body or b"", url)
            if archive is None:
                return Check(
                    d.key, "law", url, "layout", listing.status, detail="no pubinfo_YYYY.zip listed"
                )
            head = self.fetcher.get(archive, method="HEAD")
            bad = self._refused(d.key, "law", archive, head)
            if bad:
                return bad
            if (head.size or 0) < MIN_ARCHIVE_BYTES:
                small = f"archive smaller than expected ({head.size} bytes)"
                return Check(d.key, "law", archive, "layout", head.status, detail=small)
            name = archive.rsplit("/", 1)[-1]
            info = f"{name}, {head.size} bytes, ETag {head.etag}"
            return Check(d.key, "law", archive, "ok", head.status, detail=info)
        if d.listing_url is not None and d.listing_pattern is not None:  # ADR-066
            gate = self._robots_gate(d.key, "law", d.listing_url)
            if gate:
                return gate
            form = dict(d.listing_form) if d.listing_form else None
            page = read_listing(self.fetcher, d.listing_url, form, self._listings)
            bad = self._refused(d.key, "law", d.listing_url, page)
            if bad:
                return bad
            found = find_listed(page.body or b"", d.listing_url, d.listing_pattern, d.listing_api)
            if found is None:
                return Check(d.key, "law", d.listing_url, "layout", page.status,
                             detail="no link on the listing matches the law's pattern")  # fmt: skip
            if found != url:
                gate = self._robots_gate(d.key, "law", found)
                if gate:
                    return gate
            note = "newest listed file" if found == url else "a NEWER file is listed (a reform)"
            head = self.fetcher.get(found, method="HEAD")
            return self._refused(d.key, "law", found, head) or Check(
                d.key, "law", found, "ok", head.status, detail=note
            )
        head = self.fetcher.get(url, method="HEAD", referer=d.referer)
        return self._refused(d.key, "law", url, head) or Check(d.key, "law", url, "ok", head.status)

    def _detect(self, d: CorpusDoc) -> Check:
        assert d.listing_url and d.listing_pattern
        gate = self._robots_gate(d.key, "law", d.listing_url)
        if gate:
            return gate
        form = dict(d.listing_form) if d.listing_form else None
        page = read_listing(self.fetcher, d.listing_url, form, self._listings)
        bad = self._refused(d.key, "law", d.listing_url, page)
        if bad:
            return bad
        body = page.body or b""
        kind, urls = detection(body, d.listing_url, d.listing_pattern, d.source_url or "")
        if kind == "layout":
            return Check(d.key, "law", d.listing_url, "layout", page.status,
                         detail="no link on the listing matches the law's pattern")  # fmt: skip
        listed = urls[0] if urls else "the held one is gone"
        note = (
            "the held file is the only one listed"
            if kind == "unchanged"
            else f"a DIFFERENT file is listed (a reform?): {listed}"
        )
        return Check(d.key, "law", d.listing_url, "ok", page.status, detail=note)

    def index(self, spec: IndexSpec) -> Check:
        key = f"index:{spec.index_id}"
        gate = self._robots_gate(key, "index", spec.url)
        if gate:
            return gate
        r = self.fetcher.get(spec.url)
        bad = self._refused(key, "index", spec.url, r)
        if bad:
            return bad
        try:
            n = len(read_index(spec, r.body or b""))
        except IndexLayoutError as exc:
            return Check(key, "index", spec.url, "layout", r.status, detail=str(exc))
        return Check(key, "index", spec.url, "ok", r.status, n)

    def news(self, src: NewsSource) -> Check:
        key, url = f"news:{src.source_id}", src.url or ""
        gate = self._robots_gate(key, "news", url)
        if gate:
            return gate
        r = self.fetcher.get(url)
        bad = self._refused(key, "news", url, r)
        if bad:
            return bad
        try:
            items = (parse_scjn(r.body or b"", src.outlet) if src.reader == "scjn"
                     else parse_rss(r.body or b"", src.outlet, 280))  # fmt: skip
        except FeedError as exc:
            return Check(key, "news", url, "layout", r.status, detail=str(exc))
        if not items:
            return Check(
                key, "news", url, "layout", r.status, 0, detail="no items: the page changed shape"
            )
        return Check(key, "news", url, "ok", r.status, len(items))

    def run(
        self,
        laws: Iterable[CorpusDoc] = CORPUS,
        indexes: Iterable[IndexSpec] = INDEXES.values(),
        news: Iterable[NewsSource] = NETWORK_NEWS,
    ) -> list[Check]:
        out: list[Check] = []
        for d in laws:
            out.append(self._safe(d.key, "law", partial(self.law, d)))
        for spec in indexes:
            out.append(self._safe(f"index:{spec.index_id}", "index", partial(self.index, spec)))
        for src in news:
            out.append(self._safe(f"news:{src.source_id}", "news", partial(self.news, src)))
        return out

    @staticmethod
    def _safe(key: str, kind: Kind, fn: Callable[[], Check]) -> Check:
        try:
            return offsite(fn())
        except Exception as exc:  # one source failing never hides the others
            return Check(key, kind, "", "unreachable", detail=f"{type(exc).__name__}: {exc}")


def offsite(c: Check) -> Check:
    """ADR-124: no answer at all from a host of OFFSITE_HOSTS is "offsite", not a failure. Only a
    silent host: any HTTP status it returns (a 404, a 403) is still judged as usual."""
    host = urllib.parse.urlsplit(c.url).netloc
    if c.outcome == "unreachable" and c.http_status is None and host in OFFSITE_HOSTS:
        detail = f"{c.detail}; this host does not answer GitHub, the demo machine checks it"
        return Check(c.key, c.kind, c.url, "offsite", None, c.items, detail)
    return c


_LABEL = {
    "ok": "✅ ok",
    "inbox": "📥 solo bandeja",
    "offsite": "🌎 solo desde México",
    "blocked": "⛔ bloqueada",
    "robots": "🚫 robots.txt",
    "unreachable": "⚠️ sin respuesta",
    "layout": "🧩 cambió de formato",
}


def report(checks: list[Check], when: datetime) -> str:
    bad = [c for c in checks if c.outcome not in _FINE]
    away = sum(c.outcome == "offsite" for c in checks)
    head = (f"**{len(bad)} de {len(checks)} fuentes con problemas.**" if bad
            else f"**Ninguna de las {len(checks)} fuentes tiene problemas.**")  # fmt: skip
    if away:
        head += (f" {away} no responden a los servidores de GitHub; el equipo de la demo las "
                 "revisa cada día (`doctor` avisa si fallan allí).")  # fmt: skip
    lines = [
        f"## Canario ETL · {when:%Y-%m-%d %H:%M} UTC",
        "",
        head,
        "",
        "Lectura sin escritura desde los servidores de GitHub (EE. UU.): una fuente que bloquea "
        "direcciones de centros de datos puede responder bien desde el equipo de la demo. La carga "
        "real corre en ese equipo (`dev-up.ps1 -WatchReforms`).",
        "",
        "| Fuente | Tipo | Resultado | HTTP | Elementos | Detalle |",
        "|---|---|---|---|---|---|",
    ]
    for c in sorted(checks, key=lambda c: (c.outcome in _FINE, c.kind, c.key)):
        detail = c.detail.replace("|", "/")[:160]
        lines.append(f"| `{c.key}` | {c.kind} | {_LABEL[c.outcome]} | {c.http_status or '—'} | "
                     f"{c.items if c.items is not None else '—'} | {detail} |")  # fmt: skip
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="app.ingestion.canary")
    ap.add_argument("--report", help="write the Markdown report here")
    ap.add_argument("--json", help="write the checks as JSON here")
    a = ap.parse_args(argv)
    checks = Canary(UrllibFetcher(USER_AGENT, TIMEOUT_S, MAX_BYTES)).run()
    text = report(checks, datetime.now(UTC))
    sys.stdout.write(text)
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            f.write(text)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump([asdict(c) for c in checks], f, ensure_ascii=False, indent=1)
    return 1 if any(c.outcome not in _FINE for c in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
