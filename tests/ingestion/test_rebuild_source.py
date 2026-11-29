"""ADR-068: a law loaded from a PDF before the reading-order repair (ADR-063) is rebuilt from the
parse without the repair, and only when that text hashes to the stored checksum."""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.ingestion import parser as parser_mod
from app.ingestion import rebuild
from app.ingestion.normalizer_mx import normalize_text

OLD = "Artículo 12.- Texto leído fuera de orden.\n"
NEW = "Artículo 12.- Texto en el orden de la capa de texto.\n"


class FakeParser:
    def parse(self, path: Path, *, repair_reading_order: bool = True) -> SimpleNamespace:
        return SimpleNamespace(text=NEW if repair_reading_order else OLD)


def row(tmp: Path, stored: str) -> SimpleNamespace:
    (tmp / "law.pdf").write_bytes(b"%PDF-1.4")
    digest = hashlib.sha256(normalize_text(stored).encode("utf-8")).hexdigest()
    return SimpleNamespace(official_id="CPF", source_uri="file://law.pdf", checksum_sha256=digest)


@pytest.fixture(autouse=True)
def fake(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(rebuild, "ROOT", tmp_path)
    monkeypatch.setattr(parser_mod, "DoclingParser", FakeParser)


def test_a_version_stored_before_the_repair_is_reproduced(tmp_path: Path) -> None:
    assert rebuild._public_source(row(tmp_path, OLD))[1] == OLD


def test_a_version_stored_with_the_repair_keeps_todays_parse(tmp_path: Path) -> None:
    assert rebuild._public_source(row(tmp_path, NEW))[1] == NEW


def test_a_text_that_matches_neither_is_returned_as_is_for_the_checksum_guard(
    tmp_path: Path,
) -> None:
    """Neither parse hashes: today's text goes back and the caller's checksum guard refuses it."""
    assert rebuild._public_source(row(tmp_path, "otro texto"))[1] == NEW
