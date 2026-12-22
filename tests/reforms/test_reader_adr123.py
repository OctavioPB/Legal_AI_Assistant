"""ADR-123: the watcher reads a source's PDF as its stored text was read (the PDF's own text layer
for Chiapas and Veracruz), and a listing ranks file names that carry a day-month-year date."""

from __future__ import annotations

import dataclasses
import io
from pathlib import Path

import pytest
from sqlalchemy import Engine

from app.ingestion import pdf_text
from app.ingestion.corpus import BY_KEY, CORPUS
from app.ingestion.listing import newest_listed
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

VER = BY_KEY["CP_VER"]
VER_PAGE = (
    b'<a href="leyes/LeyesPDF/CODIGOPENAL27112026.pdf">vigente</a>'
    b'<a href="leyes/LeyesPDF/CODIGOPENAL17122026.pdf">nuevo</a>'
    b'<a href="leyes/LeyesPDF/CODIGOPENAL05012025F.pdf">viejo</a>'
    b'<a href="leyes/LeyesPDF/CODIGOPENALMILITAR31122026.pdf">otro</a>'
    b'<a href="leyes/LeyesPDF/CONSTITUCION17122026.pdf">const</a>'
)


def test_a_day_month_year_name_ranks_by_its_date_not_by_its_digits() -> None:
    assert VER.listing_url and VER.listing_pattern
    # 27112026 > 17122026 as a number; as a date, 17 December comes after 27 November
    got = newest_listed(VER_PAGE, VER.listing_url, VER.listing_pattern)
    assert got == "https://www.legisver.gob.mx/leyes/LeyesPDF/CODIGOPENAL17122026.pdf"


def test_veracruz_held_file_is_the_newest_when_nothing_newer_is_listed() -> None:
    page = VER_PAGE.replace(b"CODIGOPENAL17122026", b"CODIGOPENAL01012020")
    assert newest_listed(page, VER.listing_url or "", VER.listing_pattern or "") == VER.source_url


def test_every_text_layer_source_has_an_official_file_to_read() -> None:
    layered = [d for d in CORPUS if d.reader != "docling"]
    assert {d.key for d in layered} >= {"CONST_CHIS", "CC_CHIS", "CPC_CHIS", "CP_VER"}
    for d in layered:
        assert d.source_url and d.source_url.startswith("https://"), d.key
        assert not d.inbox_only, d.key


class _NoDocling(FakeParser):
    def parse(self, path: Path):  # type: ignore[no-untyped-def]
        raise AssertionError("a text-layer source must not go through Docling")


def test_the_watcher_reads_a_text_layer_source_from_the_pdfs_own_text(
    ingestor_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ingest_law(ingestor_engine, v1())
    seen: list[tuple[str, str]] = []

    def layer(path: Path, source: str = "") -> str:
        seen.append((path.suffix, source))
        return path.read_bytes().decode("utf-8").removeprefix("%PDF-1.7\n")

    monkeypatch.setattr(pdf_text, "text_layer", layer)
    lft = dataclasses.replace(BY_KEY["LFT"], reader="text_layer")
    url = lft.source_url or ""
    f = FakeFetcher({ROBOTS: FetchResult(404), url: ok(pdf(v2()))})
    w = Watcher(
        settings=WATCH_SETTINGS, engine=ingestor_engine, fetcher=f, parser=_NoDocling(),
        embedder=EMB, counter=ApproxCounter(), inbox=tmp_path / "inbox",
        history=tmp_path / "history", out=io.StringIO(),
    )  # fmt: skip
    [o] = w.run((lft,))
    assert o.outcome == "ingested", o.detail
    assert seen == [(".pdf", "")]
