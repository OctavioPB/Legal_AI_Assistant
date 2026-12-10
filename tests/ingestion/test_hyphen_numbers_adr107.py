"""ADR-107: a hyphenated article number ("ARTÍCULO 449-1.-", Mexico City's Código Fiscal; "Art. 426-6.-",
Campeche; "ARTÍCULO 58-10.-", the LFPCA) was read as the base article followed by the text "1.- ...", so
every one of them became a duplicate of art. 449 (a `-DUPn` unit) and none was citable by its number."""

from __future__ import annotations

from app.ingestion.normalizer_mx import normalize_text, parse


def _articles(text: str) -> list[tuple[str, str, bool]]:
    nodes = parse(normalize_text(text))
    return [(n.label, n.token, n.is_current) for n in nodes if n.node_type == "articulo"]


def test_a_hyphenated_number_is_its_own_article() -> None:
    arts = _articles(
        "ARTÍCULO 449.- Procede el recurso de revocación.\n\n"
        "ARTÍCULO 449-1.- El Procedimiento de e-Revocación tiene por objeto promover la conciliación.\n\n"
        "ARTÍCULO 449-10.- La resolución se notificará.\n\n"
        "Art. 426-6.- Cuando ciudadanos de otro país pretendan una adopción.\n\n"
        "ARTÍCULO 82-1.- DEROGADO.\n"
    )
    assert [(a[0], a[1]) for a in arts] == [
        ("Artículo 449", "ART449"),
        ("Artículo 449-1", "ART449H1"),
        ("Artículo 449-10", "ART449H10"),
        ("Artículo 426-6", "ART426H6"),
        ("Artículo 82-1", "ART82H1"),
    ]
    assert arts[-1][2] is False  # "DEROGADO." is the article's own text (ADR-102)


def test_a_letter_suffix_and_a_range_in_text_are_unchanged() -> None:
    arts = _articles(
        "Artículo 15-A.- El trabajo en régimen de subcontratación.\n\n"
        "Artículo 16.- Lo previsto en los artículos 10-15 y 18 de esta ley.\n"
    )
    assert [(a[0], a[1]) for a in arts] == [("Artículo 15 A", "ART15A"), ("Artículo 16", "ART16")]


def test_a_reference_to_a_hyphenated_article_resolves_to_its_own_stem() -> None:
    from tests.corpus.test_verify_extract import refs

    assert refs(
        "artículo 58-10 de la Ley Federal de Procedimiento Contencioso Administrativo."
    ) == [("named", "MX-FED-LFPCA-ART58H10")]
    assert refs("artículo 15-C de la Ley Federal del Trabajo") == [("named", "MX-FED-LFT-ART15C")]
