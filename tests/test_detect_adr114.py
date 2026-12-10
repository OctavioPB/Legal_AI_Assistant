"""ADR-114 (ADR-111 phase 4): a source whose files may not be read is watched through its listing."""

from __future__ import annotations

import dataclasses
import io
import re
from pathlib import Path

from sqlalchemy import Engine

from app.ingestion.canary import Canary
from app.ingestion.corpus import BY_KEY, CORPUS
from app.ingestion.freshness import classify, mode_of
from app.ingestion.listing import detection
from app.ingestion.tokens import ApproxCounter
from app.ingestion.watch import FetchResult, Watcher
from tests.lawtext import (
    EMB,
    ROBOTS,
    WATCH_SETTINGS,
    FakeFetcher,
    FakeParser,
    ingest_law,
    ok,
    v1,
)

PAGE_URL = "https://data.example.gob.mx/leyes/codigos"
HELD = "https://data.example.gob.mx/images/CODIGO_CIVIL_15.4.pdf"
PATTERN = r"CODIGO_CIVIL_[\d.]+\.pdf$"


def test_detection_never_ranks_versions_it_only_compares_with_the_held_file() -> None:
    page = b'<a href="/images/CODIGO_CIVIL_15.4.pdf">a</a><a href="/images/CODIGO_CIVIL_15.4.docx">b</a>'
    assert detection(page, PAGE_URL, PATTERN, HELD) == ("unchanged", [HELD])
    new = b'<a href="/images/CODIGO_CIVIL_15.5.pdf">a</a>'
    kind, urls = detection(new, PAGE_URL, PATTERN, HELD)
    assert kind == "detected" and urls == [
        "https://data.example.gob.mx/images/CODIGO_CIVIL_15.5.pdf"
    ]
    assert detection(b'<a href="/otra.pdf">x</a>', PAGE_URL, PATTERN, HELD) == ("layout", [])


def test_a_pinned_source_is_detected_when_its_held_file_disappears() -> None:
    pinned = re.escape(HELD)
    assert detection(b'<a href="/x.pdf">x</a>', PAGE_URL, pinned, HELD) == ("detected", [])
    assert (
        detection(b"<p>no links</p>", PAGE_URL, pinned, HELD)[0] == "layout"
    )  # an empty page is not a reform
    assert (
        detection(b'<a href="/images/CODIGO_CIVIL_15.4.pdf">x</a>', PAGE_URL, pinned, HELD)[0]
        == "unchanged"
    )


def detecting() -> object:
    return dataclasses.replace(
        BY_KEY["LFT"], source_url=HELD, listing_url=PAGE_URL, listing_pattern=PATTERN,
        detect_only=True, inbox_only=True,
    )  # fmt: skip


def watcher(engine: Engine, fetcher: FakeFetcher, tmp: Path) -> Watcher:
    return Watcher(
        settings=WATCH_SETTINGS, engine=engine, fetcher=fetcher, parser=FakeParser(),
        embedder=EMB, counter=ApproxCounter(), inbox=tmp / "inbox", history=tmp / "history",
        out=io.StringIO(),
    )  # fmt: skip


def test_the_watcher_records_a_different_file_and_requests_no_file(
    ingestor_engine: Engine, tmp_path: Path
) -> None:
    ingest_law(ingestor_engine, v1())
    f = FakeFetcher({
        ROBOTS: FetchResult(404),
        PAGE_URL: ok(b'<a href="/images/CODIGO_CIVIL_15.5.pdf">new</a>'),
    })  # fmt: skip
    [o] = watcher(ingestor_engine, f, tmp_path).run((detecting(),))  # type: ignore[arg-type]
    assert o.outcome == "detected" and "15.5" in o.detail, o.detail
    assert [c[1] for c in f.calls if c[1].endswith(".pdf")] == []  # only the listing was read


def test_the_held_file_alone_is_unchanged_and_a_block_is_never_evaded(
    ingestor_engine: Engine, tmp_path: Path
) -> None:
    ingest_law(ingestor_engine, v1())
    same = FakeFetcher(
        {ROBOTS: FetchResult(404), PAGE_URL: ok(b'<a href="/images/CODIGO_CIVIL_15.4.pdf">x</a>')}
    )
    [o] = watcher(ingestor_engine, same, tmp_path).run((detecting(),))  # type: ignore[arg-type]
    assert o.outcome == "unchanged"
    blocked = FakeFetcher({ROBOTS: FetchResult(404), PAGE_URL: FetchResult(403, error="forbidden")})
    [o] = watcher(ingestor_engine, blocked, tmp_path).run((detecting(),))  # type: ignore[arg-type]
    assert o.outcome == "blocked"


def test_the_canary_reads_the_listing_and_heads_no_file() -> None:
    f = FakeFetcher(
        {ROBOTS: FetchResult(404), PAGE_URL: ok(b'<a href="/images/CODIGO_CIVIL_15.5.pdf">n</a>')}
    )
    c = Canary(f).law(detecting())  # type: ignore[arg-type]
    assert c.outcome == "ok" and "DIFFERENT" in c.detail
    assert all(call[0] != "HEAD" for call in f.calls)


def test_freshness_flags_detected_reforms_and_counts_the_mode() -> None:
    assert mode_of(detecting()) == "detect"  # type: ignore[arg-type]
    args = {"loaded": True, "checked_days": 0, "stale_days": 3}
    assert classify("detect", last_outcome="detected", **args) == "detected"  # type: ignore[arg-type]
    assert classify("detect", last_outcome="unchanged", **args) == "ok"  # type: ignore[arg-type]


def test_every_detect_only_law_is_declared_completely() -> None:
    for d in CORPUS:
        if d.detect_only:
            assert d.listing_url and d.listing_pattern and d.source_url, d.key
            assert d.listing_url.startswith("https://") and d.source_url.startswith("https://")
            assert re.search(d.listing_pattern, d.source_url, re.I), d.key  # the held file matches
