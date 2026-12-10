"""ADR-066: the watcher follows a law published under a new file name per reform from its listing."""

from __future__ import annotations

import dataclasses
import io
from pathlib import Path

from sqlalchemy import Engine

from app.ingestion.corpus import BY_KEY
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
    pdf,
    v1,
    v2,
)


def watcher(engine: Engine, fetcher: FakeFetcher, tmp: Path) -> Watcher:
    return Watcher(
        settings=WATCH_SETTINGS, engine=engine, fetcher=fetcher, parser=FakeParser(),
        embedder=EMB, counter=ApproxCounter(), inbox=tmp / "inbox", history=tmp / "history",
        out=io.StringIO(),
    )  # fmt: skip


def lft_listed() -> object:
    """The LFT fixture law, declared as published through a listing page."""
    return dataclasses.replace(
        BY_KEY["LFT"],
        listing_url="https://www.diputados.gob.mx/LeyesBiblio/index.htm",
        listing_pattern=r"/LeyesBiblio/pdf/(?P<order>\d+)_LFT\.pdf$",
    )


def test_a_reform_under_a_new_file_name_is_found_and_ingested(
    ingestor_engine: Engine, tmp_path: Path
) -> None:
    ingest_law(ingestor_engine, v1())
    page = (b'<a href="pdf/20260514_LFT.pdf">old</a>'
            b'<a href="pdf/20261001_LFT.pdf">new</a>')  # fmt: skip
    new = "https://www.diputados.gob.mx/LeyesBiblio/pdf/20261001_LFT.pdf"
    f = FakeFetcher({
        ROBOTS: FetchResult(404),
        "https://www.diputados.gob.mx/LeyesBiblio/index.htm": ok(page),
        new: ok(pdf(v2())),
    })  # fmt: skip
    [o] = watcher(ingestor_engine, f, tmp_path).run((lft_listed(),))  # type: ignore[arg-type]
    assert o.outcome == "ingested", o.detail
    assert new in [c[1] for c in f.calls]  # the newest listed file, not the registry's fixed URL


def test_a_listing_without_the_laws_link_is_a_layout_failure_not_a_guess(
    ingestor_engine: Engine, tmp_path: Path
) -> None:
    ingest_law(ingestor_engine, v1())
    f = FakeFetcher({
        ROBOTS: FetchResult(404),
        "https://www.diputados.gob.mx/LeyesBiblio/index.htm": ok(b"<a href='/otra'>x</a>"),
    })  # fmt: skip
    [o] = watcher(ingestor_engine, f, tmp_path).run((lft_listed(),))  # type: ignore[arg-type]
    assert o.outcome == "failed" and "listing" in (o.detail or "")
    assert all(
        "_LFT.pdf" not in c[1] and c[1] != BY_KEY["LFT"].source_url for c in f.calls
    )  # the old file is not fetched instead


def test_a_blocked_listing_is_recorded_never_evaded(
    ingestor_engine: Engine, tmp_path: Path
) -> None:
    ingest_law(ingestor_engine, v1())
    f = FakeFetcher({
        ROBOTS: FetchResult(404),
        "https://www.diputados.gob.mx/LeyesBiblio/index.htm": FetchResult(403, error="forbidden"),
    })  # fmt: skip
    [o] = watcher(ingestor_engine, f, tmp_path).run((lft_listed(),))  # type: ignore[arg-type]
    assert o.outcome == "blocked"
