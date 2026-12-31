"""ADR-125: Colima's seven laws are followed through the lists its legislation page builds from
plantilla_datos.php (a listing ranks file names whose month is written in Spanish), and Sonora's
eight through the JSON service its Congress' laws page is built from."""

from __future__ import annotations

import dataclasses
import io
import json
import re
from pathlib import Path

import pytest
from sqlalchemy import Engine

from app.ingestion.corpus import BY_KEY
from app.ingestion.listing import api_listed, find_listed, newest_listed
from app.ingestion.net import FetchResult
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

COL = [k for k in BY_KEY if k.endswith("_COL")]
UP = "https://congresocol.gob.mx/web/Sistema/uploads/LegislacionEstatal/"
# link names as the official lists of 2026-12-31 print them (relative to the service's folder)
CODES_PAGE = (
    b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/codigo_civil_17mayo2025.docx">w</a>'
    b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/codigo_civil_17mayo2025.pdf">p</a>'
    b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/codigo_penal_10octubre2026.pdf">p</a>'
    b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/'
    b'codigo_procedimiento_civiles_17JUL2021.pdf">p</a>'
    b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/'
    b'codigo_fiscal_estatal_12JULIO2025_.pdf">p</a>'
    b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/COD_FISC_22nov2016.pdf">mun</a>'
    b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/'
    b'codigo_electoral_del_estado_27junio2026.pdf">p</a>'
)


def test_every_colima_law_is_followed_through_its_official_list() -> None:
    assert len(COL) == 7
    for k in COL:
        d = BY_KEY[k]
        assert not d.inbox_only, k
        assert d.source_url and d.source_url.startswith(UP), k
        assert d.listing_url and "plantilla_datos.php?" in d.listing_url, k
        assert d.listing_pattern and re.search(d.listing_pattern, d.source_url, re.I), k


@pytest.mark.parametrize("key", ["CC_COL", "CP_COL", "CPC_COL", "CF_COL", "CE_COL"])
def test_the_held_file_is_the_newest_on_todays_codes_list(key: str) -> None:
    d = BY_KEY[key]
    assert newest_listed(CODES_PAGE, d.listing_url or "", d.listing_pattern or "") == d.source_url


def test_a_spanish_month_ranks_by_date_not_by_name() -> None:
    d = BY_KEY["CP_COL"]
    # "abril" < "octubre" alphabetically, and 3 < 10 as a day, but April 2027 is later
    page = CODES_PAGE + (
        b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/codigo_penal_3ABRIL2027.pdf">n</a>'
        b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/codigo_penal_30dic2025.pdf">v</a>'
    )
    got = newest_listed(page, d.listing_url or "", d.listing_pattern or "")
    assert got == UP + "Codigos/codigo_penal_3ABRIL2027.pdf"


def test_setiembre_and_septiembre_are_the_same_month() -> None:
    d = BY_KEY["CPA_COL"]
    page = (
        b'<a href="../../Sistema/uploads/LegislacionEstatal/LeyesEstatales/'
        b'Procedimiento_Administrativo_27septiembre2025_.pdf">a</a>'
        b'<a href="../../Sistema/uploads/LegislacionEstatal/LeyesEstatales/'
        b'Procedimiento_Administrativo_2setiembre2026.pdf">b</a>'
    )
    got = newest_listed(page, d.listing_url or "", d.listing_pattern or "")
    assert got == UP + "LeyesEstatales/Procedimiento_Administrativo_2setiembre2026.pdf"


def test_a_name_that_is_no_month_is_never_ranked() -> None:
    d = BY_KEY["CC_COL"]
    page = CODES_PAGE + (
        b'<a href="../../Sistema/uploads/LegislacionEstatal/Codigos/codigo_civil_01xyz2030.pdf">?</a>'
    )
    # an unreadable date is not guessed: the held file stays the newest readable one
    assert newest_listed(page, d.listing_url or "", d.listing_pattern or "") == d.source_url


def test_the_municipal_fiscal_code_is_not_the_states() -> None:
    d = BY_KEY["CF_COL"]
    assert not re.search(d.listing_pattern or "", UP + "Codigos/COD_FISC_22nov2016.pdf", re.I)


# ---- Sonora: the Congress' JSON service ----------------------------------------------------------

SON = [k for k in BY_KEY if k.endswith("_SON")]
SON_LIST = BY_KEY["CC_SON"].listing_url or ""


def _son_page(records: list[dict[str, object]], total: int | None = None) -> bytes:
    n = len(records) if total is None else total
    return json.dumps({"paginacion": {"total": n}, "resultado": records}).encode()


def _held_records() -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for k in SON:
        d = BY_KEY[k]
        assert d.listing_api and d.source_url
        law_id, kind = d.listing_api
        other = "pdf" if kind == "doc" else "doc"
        out.append({
            "idLey": law_id, "abrogado": None,
            "archivos": {kind: d.source_url.rsplit("=", 1)[1], other: "0" * 8 + "-0000-0000-0000-" + "0" * 12},
        })  # fmt: skip
    return out


def test_every_sonora_law_is_followed_through_the_congress_service() -> None:
    assert len(SON) == 8
    for k in SON:
        d = BY_KEY[k]
        assert not d.inbox_only and d.listing_api, k
        assert d.listing_url == SON_LIST and "expand=archivos" in SON_LIST, k
        assert (
            find_listed(
                _son_page(_held_records()), SON_LIST, d.listing_pattern or "", d.listing_api
            )
            == d.source_url
        )


def test_a_new_uuid_for_the_law_is_its_new_file() -> None:
    d = BY_KEY["CP_SON"]
    records = _held_records()
    new = "11111111-2222-3333-4444-555555555555"
    for r in records:
        if r["idLey"] == 246:
            r["archivos"] = {"doc": new, "pdf": None}
    got = find_listed(_son_page(records), SON_LIST, d.listing_pattern or "", d.listing_api)
    assert got == "https://gestion.api.congresoson.gob.mx/publico/descarga?uuid=" + new


@pytest.mark.parametrize(
    "change",
    ["missing", "twice", "repealed", "not-a-uuid", "cut-short", "html"],
)
def test_an_unexpected_answer_is_a_layout_failure_never_a_guess(change: str) -> None:
    d = BY_KEY["CC_SON"]
    records = _held_records()
    mine = next(r for r in records if r["idLey"] == 1)
    page: bytes
    if change == "missing":
        records.remove(mine)
    elif change == "twice":
        records.append(dict(mine))
    elif change == "repealed":
        mine["abrogado"] = "2026-12-31"
    elif change == "not-a-uuid":
        mine["archivos"] = {"pdf": "../../etc/passwd"}
    page = _son_page(records, total=len(records) + 1 if change == "cut-short" else None)
    if change == "html":
        page = b"<html><body>Mantenimiento</body></html>"
    assert find_listed(page, SON_LIST, d.listing_pattern or "", d.listing_api) is None


def test_a_link_not_matching_the_pattern_is_refused() -> None:
    assert api_listed(_son_page(_held_records()), "https://example.org/publico/ley", 1, "pdf")
    assert find_listed(_son_page(_held_records()), "https://example.org/publico/ley",
                       BY_KEY["CC_SON"].listing_pattern or "", (1, "pdf")) is None  # fmt: skip


def test_the_watcher_follows_a_json_list_to_the_laws_new_file(
    ingestor_engine: Engine, tmp_path: Path
) -> None:
    ingest_law(ingestor_engine, v1())
    host = "https://www.diputados.gob.mx"  # the fake's robots.txt host
    old, new = "0" * 8 + "-1111-2222-3333-" + "4" * 12, "a" * 8 + "-1111-2222-3333-" + "4" * 12
    lft = dataclasses.replace(
        BY_KEY["LFT"],
        source_url=f"{host}/publico/descarga?uuid={old}",
        listing_url=f"{host}/publico/ley?limite=1000&expand=archivos",
        listing_pattern=r"^https://www\.diputados\.gob\.mx/publico/descarga\?uuid=[0-9a-f-]{36}$",
        listing_api=(7, "pdf"),
    )
    page = _son_page([{"idLey": 7, "abrogado": None, "archivos": {"pdf": new, "doc": None}}])
    newer = f"{host}/publico/descarga?uuid={new}"
    f = FakeFetcher(
        {ROBOTS: FetchResult(404), lft.listing_url or "": ok(page), newer: ok(pdf(v2()))}
    )
    w = Watcher(
        settings=WATCH_SETTINGS, engine=ingestor_engine, fetcher=f, parser=FakeParser(),
        embedder=EMB, counter=ApproxCounter(), inbox=tmp_path / "inbox",
        history=tmp_path / "history", out=io.StringIO(),
    )  # fmt: skip
    [o] = w.run((lft,))
    assert newer in f.referers and lft.source_url not in f.referers
    assert o.outcome not in ("failed", "blocked", "skipped"), o.detail
