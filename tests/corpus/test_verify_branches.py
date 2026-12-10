"""ADR-092: procedural, immigration, tax and electoral laws are named by the citation grammar, and the
operator may give an approved law a better cite_id code than its official file name."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.ingestion.discover import _CODE, code_for
from tests.corpus.test_verify_extract import refs

CASES = {
    "artículo 107 de la Ley de Amparo": "MX-FED-LAMP-ART107",
    "art. 2 de la Ley Federal de Procedimiento Contencioso Administrativo": "MX-FED-LFPCA-ART2",
    "artículo 3 de la Ley Federal de Procedimiento Administrativo": "MX-FED-LFPA-ART3",
    "artículo 52 de la Ley de Migración": "MX-FED-LMIGRA-ART52",
    "art. 13 de la Ley sobre Refugiados, Protección Complementaria y Asilo Político": "MX-FED-LRPCAP-ART13",
    "artículo 30 de la Ley de Nacionalidad": "MX-FED-LNAC-ART30",
    "art. 27 del Código Fiscal de la Federación": "MX-FED-CFF-ART27",
    "artículo 9 de la Ley del Impuesto sobre la Renta": "MX-FED-LISR-ART9",
    "art. 1 de la Ley del Impuesto al Valor Agregado": "MX-FED-LIVA-ART1",
    "art. 8 de la Ley General de Instituciones y Procedimientos Electorales": "MX-FED-LGIPE-ART8",
    "art. 9 de la Ley General del Sistema de Medios de Impugnación en Materia Electoral": (
        "MX-FED-LGSMIME-ART9"
    ),
    "artículo 3 de la Ley General de Partidos Políticos": "MX-FED-LGPP-ART3",
    "art. 7 de la Ley General en Materia de Delitos Electorales": "MX-FED-LGMDE-ART7",
}


@pytest.mark.parametrize(("text", "stem"), list(CASES.items()))
def test_each_new_law_resolves_by_name(text: str, stem: str) -> None:
    assert refs(text) == [("named", stem)]


def test_the_usual_abbreviations_resolve_and_the_two_procedures_stay_apart() -> None:
    assert refs("art. 27 CFF") == [("named", "MX-FED-CFF-ART27")]
    assert refs("art. 9 LISR") == [("named", "MX-FED-LISR-ART9")]
    assert refs("art. 1 LIVA") == [("named", "MX-FED-LIVA-ART1")]
    assert refs("art. 8 de la LGIPE") == [("named", "MX-FED-LGIPE-ART8")]
    assert refs("art. 2 LFPCA") == [("named", "MX-FED-LFPCA-ART2")]
    assert refs("art. 2 LFPA") == [("named", "MX-FED-LFPA-ART2")]


def test_a_code_override_follows_the_same_rule_as_a_derived_code() -> None:
    assert code_for("53") == "L53", "a file name that starts with a digit"
    assert code_for("LGMDE_200521") == "LGMDE200521"
    for ok in ("LNAC", "LGMDE", "CFF"):
        assert _CODE.fullmatch(ok)
    for bad in ("lnac", "53", "L", "L-NAC", "LNAC; DROP", "A" * 17):
        assert not _CODE.fullmatch(bad), bad


def test_the_name_catalog_holds_no_control_characters() -> None:
    src = (Path(__file__).resolve().parents[2] / "app" / "corpus" / "verify.py").read_bytes()
    assert b"\x08" not in src


def test_the_ordinal_forms_the_laws_print_keep_their_letter_and_their_law() -> None:
    # the LIVA heads "Artículo 2o.-A.-": read as art. 2 before ADR-092
    assert refs("¿Qué establece el artículo 2o.-A de la Ley del Impuesto al Valor Agregado?") == [
        ("named", "MX-FED-LIVA-ART2A")
    ]
    # "1o." ended the sentence, so the law named after it was lost
    assert refs("artículo 1o. de la Ley Federal del Trabajo") == [("named", "MX-FED-LFT-ART1")]
    assert refs("art. 47 bis LFT") == [("named", "MX-FED-LFT-ART47BIS")]
