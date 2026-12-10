"""ADR-112: San Luis Potosí from the inbox: the `slp` preparation and the seven names."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _prep():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        "prep_mx_state_text", ROOT / "scripts" / "corpus" / "prep_mx_state_text.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["prep_mx_state_text"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_slp_composes_accents_and_restores_broken_headings() -> None:
    lines = [
        "ARTCULO 3º.- Texto.",
        "ART 12.- Otro texto.",
        "ART.-5.- Otro.",
        "ART. 7 · .- Otro.",
        "ARTÍCULO 8.- Decomposed accent.",
    ]
    out, changed = _prep().slp(lines)
    assert changed >= 4
    assert out[0].startswith("ARTÍCULO 3")
    assert out[1].startswith("ART. 12.- ")
    assert out[2].startswith("ART. 5.- ")
    assert out[3].startswith("ART. 7.- ")
    assert out[4].startswith("ARTÍCULO 8.-")


def test_every_slp_law_is_named_by_its_own_title() -> None:
    from app.corpus.verify import extract
    from app.ingestion.corpus import BY_KEY

    keys = [k for k in BY_KEY if k.endswith("_SLP")]
    assert len(keys) == 7
    for key in keys:
        found = [r.official_id for r in extract("artículo 10 del " + BY_KEY[key].title)]
        assert found == [key], key
