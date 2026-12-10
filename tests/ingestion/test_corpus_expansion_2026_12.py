"""ADR-095: the grammar and preparation rules added for the six states, Mérida and US law."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from pathlib import Path

from app.ingestion.normalizer_mx import normalize_text
from app.ingestion.normalizer_mx import parse as parse_mx
from app.ingestion.normalizer_us import normalize_us_text
from app.ingestion.normalizer_us import parse as parse_us
from app.ingestion.watch import published_on

ROOT = Path(__file__).resolve().parents[2]


def _script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "corpus" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _articles_us(text: str) -> list[tuple[str, str]]:
    return [
        (n.label, n.token) for n in parse_us(normalize_us_text(text)) if n.node_type == "articulo"
    ]


def test_state_of_mexico_book_numbered_articles_are_distinct_units() -> None:
    src = normalize_text(
        "LIBRO SEGUNDO\nArtículo 2.1.- Persona física es el ser humano.\n"
        "Artículo 2.2.- La minoría de edad es una restricción.\nArtículo 3.1.- Otro libro.\n"
    )
    arts = [(n.label, n.token) for n in parse_mx(src) if n.node_type == "articulo"]
    assert arts == [
        ("Artículo 2.1", "ART2P1"),
        ("Artículo 2.2", "ART2P2"),
        ("Artículo 3.1", "ART3P1"),
    ]


def test_an_article_number_followed_by_a_sentence_is_not_a_book_number() -> None:
    src = normalize_text("Artículo 1.- Esta ley es de orden público.\nArtículo 2. La ley rige.\n")
    tokens = [n.token for n in parse_mx(src) if n.node_type == "articulo"]
    assert tokens == ["ART1", "ART2"]


def test_us_code_sections_with_letters_inside_and_court_rules() -> None:
    text = (
        "Division - Title 42. Part - Chapter 21. Article -\n"
        "§ 2000e. Definitions\n(a) The term person\n§ 2000e-2. Unlawful practices\n"
        "§ 1324a. Unlawful employment of aliens\nRule 4. Summons\n(a) Contents.\nRule 5.1. Notice\n"
    )
    assert _articles_us(text) == [
        ("§ 2000e", "SEC2000E"), ("§ 2000e-2", "SEC2000E2"), ("§ 1324a", "SEC1324A"),
        ("Rule 4", "RULE4"), ("Rule 5.1", "RULE5P1"),
    ]  # fmt: skip


def test_constitution_sections_carry_their_article_and_whole_articles_are_units() -> None:
    text = (
        "Division - Title - Part - Chapter - Article -\n"
        "Art. I, § 8. The Congress shall have Power\nArt. II, § 8. Not a real section\n"
        "Art. V. The Congress, whenever two thirds\nAmend. I. Congress shall make no law\n"
        "Amend. XIV, § 1. All persons born\nArt. XIIIA, § 1. California property tax\n"
        "Art. 1, § 3. Texas numbers its articles\nArt. 38.22. When statements may be used\n"
    )
    assert _articles_us(text) == [
        ("Art. I, § 8", "ARTISEC8"), ("Art. II, § 8", "ARTIISEC8"), ("Art. V", "ARTV"),
        ("Amend. I", "AMENDI"), ("Amend. XIV, § 1", "AMENDXIVSEC1"),
        ("Art. XIIIA, § 1", "ARTXIIIASEC1"), ("Art. 1, § 3", "ART1SEC3"),
        ("Art. 38.22", "ART38P22"),
    ]  # fmt: skip


def test_bare_article_numbers_get_their_heading_and_quotations_do_not() -> None:
    prep = _script("prep_mx_state_text")
    lines = [
        "1o.- El Estado es libre.",
        "7o Bis.- Otro.",
        "105.-… cita en una nota",
        "I.- Fracción",
    ]
    out, n = prep.bare_articles(lines)
    assert n == 2
    assert out[:2] == ["Artículo 1o.- El Estado es libre.", "Artículo 7o Bis.- Otro."]
    assert out[2:] == lines[2:]


def test_yucatan_front_matter_is_dropped_and_the_reform_date_kept() -> None:
    prep = _script("prep_mx_state_text")
    lines = [
        "H. CONGRESO DEL ESTADO DE YUCATÁN",
        "Última reforma: 31-julio-2024",
        "ARTÍCULO 1. Objeto",  # the index: a title, no text
        "DECRETO 516",
        "E X P O S I C I Ó N D E M O T I V O S:",
        "Artículo 1o. En los Estados Unidos Mexicanos todas las personas gozarán de los derechos.",
        "Por todo lo expuesto y fundado, los integrantes de esta Comisión dictaminan lo siguiente.",
        "LIBRO PRIMERO",
        "FAMILIA",
        "Objeto",
        "Artículo 1. Las disposiciones del Derecho de Familia contenidas en este Código son de orden.",
    ]
    out, dropped = prep.yucatan(lines)
    assert out[:2] == lines[:2]
    assert out[3:] == lines[7:]
    assert dropped == 5


def test_state_reform_dates_are_read_from_the_header() -> None:
    for header, expected in [
        ("Última reforma POGG 09 de noviembre de 2026.", date(2026, 11, 9)),
        ("Última reforma publicada BOGE 08-09-2026", date(2026, 9, 8)),
        ("Última Reforma POG 18-07-2026", date(2026, 7, 18)),
        ("Última actualización 16-09-2026 Decreto 368", date(2026, 9, 16)),
        ("Última reforma D.O. 28-julio-2026", date(2026, 7, 28)),
        ("Última Reforma: 07-junio-2022", date(2022, 6, 7)),
    ]:
        assert published_on(header + "\nTEXTO\n") == expected, header
    assert published_on("Ley publicada en el Boletín Oficial el 14 de Mayo de 2018\n") is None


def test_uscode_extraction_keeps_levels_and_drops_notes(tmp_path: Path) -> None:
    ext = _script("extract_uscode")
    xml = tmp_path / "t.xml"
    xml.write_text(
        '<uscDoc xmlns="http://xml.house.gov/schemas/uslm/1.0"><title identifier="/us/usc/t42">'
        '<chapter identifier="/us/usc/t42/ch21"><num value="21">CHAPTER 21</num>'
        '<section identifier="/us/usc/t42/s2000e-2"><num value="2000e–2">§ 2000e–2.</num>'
        "<heading> Unlawful practices</heading>"
        '<subsection identifier="/us/usc/t42/s2000e-2/a"><num value="a">(a)</num>'
        "<chapeau> It shall be unlawful—</chapeau>"
        '<paragraph identifier="/us/usc/t42/s2000e-2/a/1"><num value="1">(1)</num>'
        "<content> to fail or refuse to hire.</content></paragraph></subsection>"
        "<sourceCredit>(Pub. L. 88-352)</sourceCredit><notes><note>Amendments</note></notes>"
        "</section></chapter></title></uscDoc>",
        encoding="utf-8",
    )
    out = ext.extract(xml, ["/us/usc/t42/ch21"], "42")
    assert "§ 2000e-2. Unlawful practices" in out
    assert "Pub. L." not in out and "Amendments" not in out
    assert _articles_us(out) == [("§ 2000e-2", "SEC2000E2")]


def test_queretaro_history_items_get_a_paragraph_each_and_no_character_changes() -> None:
    prep = _script("prep_mx_state_text")
    lines = [
        "TRANSITORIOS",
        "- Ley que reforma el artículo 268: publicada el 18 de mayo de 2012 (P. O. No. 25)",
        "- Ley que reforma diversas disposiciones: publicada el 8 de junio de 2012",
        "Texto que no es historial",
    ]
    out, n = prep.history_items(lines)
    assert n == 2
    assert [x for x in out if x] == lines


def test_florida_long_subsections_keep_their_numbered_items_on_their_own_lines() -> None:
    ext = _script("extract_us_statutes")
    short = ["(1) Short subsection.", "  (a) item", "  1. sub item"]
    assert ext._fl_unjoin_long(short) == short  # unchanged under the threshold
    long_ = ["(1) SCHEDULE I.", "  (a) Opiates.", *[f"  {i}. " + "x" * 400 for i in range(60)]]
    out = ext._fl_unjoin_long(long_)
    assert out[1] == "  (a) Opiates."  # "(a)" stays joined: typing it would be at a wrong depth
    assert all(not x.startswith(" ") for x in out[2:])  # "1." items: own lines, splittable


def test_the_embedder_asks_for_its_whole_window_in_one_batch() -> None:
    import json

    import httpx

    from app.ingestion import embedders

    seen: list[dict[str, object]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/show":
            return httpx.Response(200, json={"digest": "sha256:" + "a" * 64})
        if req.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "bge-m3:latest", "digest": "a" * 64}]}
            )
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"embeddings": [[1.0, 0.0]]})

    e = embedders.OllamaEmbedder("bge-m3", transport=httpx.MockTransport(handler))
    e.embed(["texto"])
    assert seen[-1]["options"] == {"num_batch": 8192, "num_ctx": 8192}
    assert seen[-1]["truncate"] is False
