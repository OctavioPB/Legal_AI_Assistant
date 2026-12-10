"""ADR-106: three heading forms and two vigencia notes the MX grammar did not read, found in live
state texts.

- "Artículo 13 El Gobierno ..." with no period (Guerrero's Constitution art. 13, its electoral law
  art. 212, Tlaxcala's Código Financiero art. 218): the article stayed inside the previous one.
- "Artículo. 520.-" / "Artículo.- 2583.-" (a stray period, CC_JAL, CC_COL, CC_QRO, CC_YUC, CE_CHIS).
- Nuevo León's "(SE SUSPENDE LA VIGENCIA, ...) Art. 2372.-" was not a heading, and
  "(DEROGADA LA SUSPENSIÓN DE LA VIGENCIA, ...) Art. 2373.-" hid art. 2373 as repealed, although
  what was repealed is the suspension.
"""

from __future__ import annotations

from app.ingestion.normalizer_mx import normalize_text, parse


def _articles(text: str) -> dict[str, bool]:
    nodes = parse(normalize_text(text))
    return {n.label: n.is_current for n in nodes if n.node_type == "articulo"}


def test_a_heading_without_a_period_opens_its_own_article() -> None:
    arts = _articles(
        "Artículo 12.- Los pueblos indígenas tienen derecho a su territorio.\n\n"
        "Artículo 13 El Gobierno del Estado generará las políticas públicas.\n\n"
        "ARTÍCULO 14.- La ley fijará los requisitos.\n"
    )
    assert list(arts) == ["Artículo 12", "Artículo 13", "Artículo 14"]


def test_a_reference_or_an_ordinal_after_the_number_is_not_a_heading() -> None:
    arts = _articles(
        "Artículo 1.- Las disposiciones son de orden público.\n\n"
        "Artículo 13 de la Constitución dispone lo anterior.\n\n"
        "Artículo 5 y 6 son aplicables.\n"
    )
    assert list(arts) == ["Artículo 1"]


def test_a_stray_period_after_the_word_still_opens_the_article() -> None:
    arts = _articles(
        "Artículo 519.- La adopción requiere consentimiento.\n\n"
        "Artículo. 520.- La adopción es el estado jurídico mediante el cual se confiere al adoptado "
        "la situación de hijo.\n\n"
        "Artículo.- 2583.- Derogado.\n"
    )
    assert list(arts) == ["Artículo 519", "Artículo 520", "Artículo 2583"]
    assert arts["Artículo 2583"] is False


def test_suffixes_that_were_never_read_open_their_own_article() -> None:
    """Nuevo León's "Art. 1720 Bis 1.-", Guerrero's "Artículo 160 Quinquies." and Colima's
    misprinted "ART. 24 BlS.-" all sat inside the previous article."""
    nodes = parse(
        normalize_text(
            "Art. 1720.- La oferta obliga al oferente.\n\n"
            "Art. 1720 Bis 1.- El documento de la preventa deberá contener lo siguiente.\n\n"
            "Art. 1720 Bis 2.- El destinatario no podrá recibir una oferta.\n\n"
            "Artículo 160 Quinquies. El Tribunal de Disciplina Judicial desahogará el procedimiento.\n\n"
            "ART. 24 BlS.- La identidad es un derecho de las personas.\n\n"
            "ARTÍCULO 168 Bis. Se impondrá pena de cien a trescientas jornadas de trabajo.\n\n"
            "ARTÍCULO 168 Bis A. Se impondrán de dos a ocho años de prisión al que simule.\n"
        )
    )
    arts = [(n.label, n.token) for n in nodes if n.node_type == "articulo"]
    assert arts == [
        ("Artículo 1720", "ART1720"),
        ("Artículo 1720 Bis 1", "ART1720BIS1"),
        ("Artículo 1720 Bis 2", "ART1720BIS2"),
        ("Artículo 160 Quinquies", "ART160QUINQUIES"),
        ("Artículo 24 Bis", "ART24BIS"),
        ("Artículo 168 Bis", "ART168BIS"),
        ("Artículo 168 Bis A", "ART168BISA"),
    ]


def test_a_suspended_article_is_not_in_force_and_a_lifted_suspension_is() -> None:
    arts = _articles(
        "Art. 2371.- Lo dispuesto en el artículo 2359 es aplicable a los aperos.\n\n"
        "(SE SUSPENDE LA VIGENCIA, P.O. 8 DE JULIO DE 1944) Art. 2372.- Todos los arrendamientos "
        "que no se hayan celebrado por tiempo expresamente determinado concluirán a voluntad.\n\n"
        "(DEROGADA LA SUSPENSIÓN DE LA VIGENCIA, P.O. 5 DE ENERO DE 1983) Art. 2373.- Dado el aviso "
        "a que se refiere el artículo anterior, el arrendatario está obligado a poner cédulas.\n\n"
        "(DEROGADO, P.O. 5 DE ENERO DE 1983) Art. 2374.- Se deroga.\n"
    )
    assert arts == {
        "Artículo 2371": True,
        "Artículo 2372": False,
        "Artículo 2373": True,
        "Artículo 2374": False,
    }
