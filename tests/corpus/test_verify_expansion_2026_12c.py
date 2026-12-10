"""ADR-097: the citation grammar names the laws of Durango, Quintana Roo, Colima, Campeche, Guerrero
and Puebla, and the watcher reads their reform dates."""

from __future__ import annotations

from datetime import date

from app.corpus.verify import extract
from app.ingestion.corpus import BY_KEY
from app.ingestion.watch import published_on

_NEW = ("DGO", "QROO", "COL", "CAMP", "GRO", "PUE")


def _ids(text: str) -> list[str | None]:
    return [r.official_id for r in extract(text)]


def test_every_new_state_law_is_named_by_its_own_title() -> None:
    keys = [k for k in BY_KEY if k.rpartition("_")[2] in _NEW]
    assert len(keys) >= 34
    for key in keys:
        assert _ids("artículo 10 del " + BY_KEY[key].title) == [key], key


def test_short_and_numbered_names() -> None:
    assert _ids("artículo 2288 del Código Civil para el Estado de Colima") == ["CC_COL"]
    assert _ids("artículo 130 del Código Penal del Estado de Guerrero") == ["CP_GRO"]
    assert _ids(
        "artículo 5 del Código de Procedimientos y de Justicia Administrativa del Estado de "
        "Quintana Roo"
    ) == ["CPA_QROO"]
    assert _ids(
        "artículo 3 de la Ley Número 483 de Instituciones y Procedimientos Electorales del "
        "Estado de Guerrero"
    ) == ["CE_GRO"]


def test_reform_dates_of_the_new_headers_are_read() -> None:
    assert published_on(
        "FECHA DE ÚLTIMA REFORMA: DEC. 426 P.O. 44 BIS DEL 31 DE MAYO DE 2026.\nCONSTITUCIÓN"
    ) == date(2026, 5, 31)
    assert published_on(
        "FECHA DE ULTIMA REFORMA: DECRETO 375 P.O. 43 DE FECHA 31 DE MAYO DE 2018\n"
    ) == date(2018, 5, 31)
    assert published_on(
        "ÚLTIMA REFORMA DECRETO 89, P.O. NÚM. 48, SUPL. 5, 17 MAYO 2025.\n"
    ) == date(2025, 5, 17)
    assert published_on(
        "ÚLTIMA REFORMA DECRETO 157. P.O. NÚM. 94, SUPL. 1 DEL 27 DE SEPTIEMBRE DE 2025.\n"
    ) == date(2025, 9, 27)
    assert published_on(
        "ÚLTIMA MODIFICACIÓN PUBLICADA EN EL PERIÓDICO OFICIAL DEL GOBIERNO DEL ESTADO P.O. EDICIÓN No"
        " 28 ALCANCE I, DE FECHA MARTES 07 DE ABRIL DE 2026.\n"
    ) == date(2026, 4, 7)
    assert published_on("Ultima reforma publicada POE 22-06-2026\n") == date(2026, 6, 22)
    # a date on a later line is never taken
    assert published_on("FECHA DE ÚLTIMA REFORMA:\nDEL 31 DE MAYO DE 2026") is None
