"""ADR-103: a new version in which many articles carry another article's previous text is held,
not ingested. ADR-099 found the case: a stale cache handed 648 of 2 636 California Labor Code
sections another section's text, the watcher ingested it, and nothing else noticed."""

from __future__ import annotations

import io
from pathlib import Path

from sqlalchemy import Engine, text

from app.db.session import PUBLIC_CORPUS_TENANT_ID, tenant_transaction
from app.ingestion.corpus import BY_KEY
from app.ingestion.reform import Unit, moved
from app.ingestion.tokens import ApproxCounter
from app.ingestion.watch import FetchResult, Watcher
from tests.lawtext import (
    ART47_CAPUT,
    ART48,
    ART49,
    ART50_V1,
    EMB,
    FRAC_I,
    FRAC_II_V1,
    HEAD,
    LFT_URL,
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

LFT = (BY_KEY["LFT"],)
SETTINGS = WATCH_SETTINGS.model_copy(update={"reform_moved_max": 2})


def body(text_: str) -> str:
    return text_.split(".-", 1)[1]


def shuffled() -> str:
    """Arts. 48, 49 and 50 keep their headings but carry each other's previous text."""
    return HEAD.format(date="01-10-2026") + "\n\n".join(
        [
            ART47_CAPUT,
            FRAC_I,
            FRAC_II_V1,
            "Artículo 48.-" + body(ART49),
            "Artículo 49.-" + body(ART50_V1),
            "Artículo 50.-" + body(ART48),
        ]
    )


def watcher(engine: Engine, fetcher: FakeFetcher, tmp: Path, **kw: object) -> Watcher:
    return Watcher(
        settings=SETTINGS, engine=engine, fetcher=fetcher, parser=FakeParser(), embedder=EMB,
        counter=ApproxCounter(), inbox=tmp / "inbox", history=tmp / "history", out=io.StringIO(),
        **kw,  # type: ignore[arg-type]
    )  # fmt: skip


def versions(engine: Engine) -> list[str]:
    with tenant_transaction(engine, PUBLIC_CORPUS_TENANT_ID, allow_public=True) as c:
        rows = c.execute(
            text("SELECT version_label FROM documents WHERE official_id = 'LFT' ORDER BY 1")
        ).all()
    return [r.version_label for r in rows]


def test_moved_compares_articles_without_their_heading_or_subdivision_marks() -> None:
    long = " ".join(["texto"] * 20)
    old = [
        Unit("US-CA-LAB-SEC226-SUBA-v1", f"(a) An employer shall furnish {long}", ""),
        Unit("US-CA-LAB-SEC510-SUBA-v1", f"(a) Eight hours of labor {long}", ""),
        Unit("US-CA-LAB-SEC511-v1", "Repealed.", ""),
        Unit("US-CA-LAB-SEC512-v1", "Repealed.", ""),
    ]
    new = [  # 226 now holds 510's text, with its own heading and no subsection split
        Unit("US-CA-LAB-SEC226-v2", f"§ 226. (a)Eight hours of labor {long}", ""),
        Unit("US-CA-LAB-SEC510-SUBA-v2", f"(a) Eight hours of labor {long}", ""),
        Unit("US-CA-LAB-SEC511-v2", "Repealed.", ""),
        Unit("US-CA-LAB-SEC512-v2", "Repealed.", ""),  # short texts repeat: never counted
    ]
    pairs, shared = moved(old, new)
    assert pairs == [("US-CA-LAB-SEC226", "US-CA-LAB-SEC510")]
    assert shared == 4


def test_a_version_whose_articles_swapped_texts_is_held(
    ingestor_engine: Engine, tmp_path: Path
) -> None:

    ingest_law(ingestor_engine, v1())
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "LFT.txt").write_text(shuffled(), encoding="utf-8")
    f = FakeFetcher({ROBOTS: FetchResult(404), LFT_URL: FetchResult(404)})
    [o] = watcher(ingestor_engine, f, tmp_path).run(LFT)
    assert o.outcome == "failed", o.detail
    assert "held: 3 of 4 articles" in o.detail and "--accept-moved LFT" in o.detail
    assert versions(ingestor_engine) == ["2026.05.14"], "nothing was ingested"
    assert (inbox / "LFT.txt").exists(), "the file stays for a person to look at"
    # a person checked that the reform really renumbers them
    [o] = watcher(ingestor_engine, f, tmp_path, accept_moved=frozenset({"LFT"})).run(LFT)
    assert o.outcome == "ingested", o.detail
    assert len(versions(ingestor_engine)) == 2


def test_a_real_reform_is_not_held(ingestor_engine: Engine, tmp_path: Path) -> None:

    ingest_law(ingestor_engine, v1())
    f = FakeFetcher({ROBOTS: FetchResult(404), LFT_URL: ok(pdf(v2()))})
    [o] = watcher(ingestor_engine, f, tmp_path).run(LFT)
    assert o.outcome == "ingested", o.detail
