"""ADR-124: the canary stops failing every day for hosts that never answer GitHub's addresses, and
Morelos' files are requested with the Referer of the compilation's own site."""

from __future__ import annotations

import dataclasses
import io
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine

from app.ingestion import canary
from app.ingestion.canary import OFFSITE_HOSTS, Canary, Check, offsite, report
from app.ingestion.corpus import BY_KEY, CORPUS
from app.ingestion.net import FetchResult, UrllibFetcher
from app.ingestion.tokens import ApproxCounter
from app.ingestion.watch import Watcher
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

MOR_REF = "https://marcojuridico.morelos.gob.mx/"
HGO = "https://www.congreso-hidalgo.gob.mx/biblioteca_legislativa/x.pdf"


def test_silence_from_an_offsite_host_is_listed_not_a_problem() -> None:
    silent = Check("CC_HGO", "law", HGO, "unreachable", detail="robots.txt did not answer")
    c = offsite(silent)
    assert c.outcome == "offsite"
    text = report([c, Check("LFT", "law", "https://www.diputados.gob.mx/x", "ok", 200)],
                  datetime(2026, 12, 30, tzinfo=UTC))  # fmt: skip
    assert "Ninguna de las 2 fuentes tiene problemas." in text
    assert "1 no responden a los servidores de GitHub" in text


def test_an_http_answer_or_another_host_is_still_a_problem() -> None:
    gone = Check("CC_HGO", "law", HGO, "unreachable", 404, detail="HTTP 404")
    assert offsite(gone) == gone  # the host answered: a missing file is a failure
    other = Check("CC_MOR", "law", "https://marcojuridico.morelos.gob.mx/d", "unreachable")
    assert offsite(other) == other  # not a measured offsite host
    layout = Check("CC_HGO", "law", HGO, "layout", 200, detail="no link matches")
    assert offsite(layout) == layout


def test_offsite_hosts_are_hosts_of_the_registry() -> None:
    hosts = {u.split("/")[2] for d in CORPUS for u in (d.source_url, d.listing_url) if u}
    assert hosts >= OFFSITE_HOSTS
    assert "www.legisver.gob.mx" in OFFSITE_HOSTS


def test_the_canary_turns_a_silent_offsite_host_into_offsite() -> None:
    d = BY_KEY["CC_HGO"]
    robots = "https://www.congreso-hidalgo.gob.mx/robots.txt"
    f = FakeFetcher({robots: FetchResult(0, error="timed out")})
    [c] = Canary(f).run((d,), (), ())
    assert c.outcome == "offsite", c


def test_morelos_files_are_asked_with_the_sites_own_referer() -> None:
    mor = [d for d in CORPUS if d.key.endswith("_MOR")]
    assert len(mor) == 9
    assert {d.referer for d in mor} == {MOR_REF}
    assert all(d.referer is None for d in CORPUS if not d.key.endswith("_MOR"))
    f = FakeFetcher({d.source_url or "": FetchResult(200) for d in mor})
    checks = Canary(f).run(mor, (), ())
    assert {c.outcome for c in checks} == {"ok"}
    assert {f.referers[d.source_url or ""] for d in mor} == {MOR_REF}


def test_the_fetcher_sends_a_referer_only_when_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, str]] = []

    class _Resp:
        status = 200
        headers: dict[str, str] = {}

        def __enter__(self) -> _Resp:
            return self

        def __exit__(self, *a: object) -> None:
            return None

        def read(self, n: int) -> bytes:
            return b"%PDF"

    def urlopen(req: urllib.request.Request, timeout: float) -> Any:
        sent.append(dict(req.header_items()))
        return _Resp()

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    f = UrllibFetcher(canary.USER_AGENT, 5, 1024)
    f.get("https://marcojuridico.morelos.gob.mx/documentos/3/download", referer=MOR_REF)
    f.get("https://www.diputados.gob.mx/LeyesBiblio/pdf/LFT.pdf")
    assert sent[0].get("Referer") == MOR_REF
    assert "Referer" not in sent[1]


def test_the_watcher_downloads_with_the_declared_referer(
    ingestor_engine: Engine, tmp_path: Path
) -> None:
    ingest_law(ingestor_engine, v1())
    lft = dataclasses.replace(BY_KEY["LFT"], referer=MOR_REF)
    url = lft.source_url or ""
    f = FakeFetcher({ROBOTS: FetchResult(404), url: ok(pdf(v2()))})
    w = Watcher(
        settings=WATCH_SETTINGS, engine=ingestor_engine, fetcher=f, parser=FakeParser(),
        embedder=EMB, counter=ApproxCounter(), inbox=tmp_path / "inbox",
        history=tmp_path / "history", out=io.StringIO(),
    )  # fmt: skip
    w.run((lft,))
    assert f.referers[url] == MOR_REF
