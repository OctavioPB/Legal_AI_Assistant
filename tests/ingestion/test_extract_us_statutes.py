"""scripts/corpus/extract_us_statutes.py: official Texas, Florida and Arizona HTML -> the dump format of the US
grammar, and the tree that grammar builds from it (corpus expansion 2026-11-28)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from app.ingestion.normalizer_us import normalize_us_text, parse

ROOT = Path(__file__).resolve().parents[2]


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "extract_us_statutes", ROOT / "scripts" / "corpus" / "extract_us_statutes.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TX = """<html><head><style>p{margin:0}</style></head><body><pre>
<p class="center">LABOR CODE</p><p class="center">TITLE 2. PROTECTION OF LABORERS</p>
<p class="center">SUBTITLE C. WAGES</p><p class="center">CHAPTER 61. PAYMENT OF WAGES</p>
<p class="center">SUBCHAPTER A. GENERAL PROVISIONS</p>
<p class="left">Sec. 61.001.  DEFINITIONS.  In this chapter:</p>
<p class="left">(1)  "Commission" means the Texas Workforce Commission.</p>
<p class="left">(3)  "Employee" means an individual. The term does not include:</p>
<p class="left">(A)  a relative;  or</p>
<p class="left">Acts 1993, 73rd Leg., ch. 269, Sec. 1, eff. Sept. 1, 1993.</p>
<p class="left">Sec. 61.002.  COMMISSION DUTIES.  (a)  The commission shall:</p>
<p class="left">(1)  administer this chapter;  and</p>
<p class="left">(b)  The commission may require reports.</p>
<p class="left">Amended by: Acts 2019, 86th Leg.</p>
</pre></body></html>"""

FL = (
    '<html><body><a>Title XXXI</a><div class="ChapterNumber">CHAPTER 448</div>'
    '<div class="Section"><span class="SectionNumber">448.07&#x2003;</span>'
    '<span class="Catchline"><span class="CatchlineText">Wage rate discrimination.</span>'
    '<span class="EmDash">&#x2014;</span></span><span class="SectionBody">'
    '<div class="Subsection"><span class="Number">(1)&#x2003;</span>'
    '<span class="Text Intro Justify">DEFINITIONS.<span class="EmDash">&#x2014;</span></span>'
    '<div class="Paragraph"><span class="Number">(a)&#x2003;</span>'
    '<span class="Text Intro Justify">"Employee" means any individual.</span></div></div>'
    '<div class="Subsection"><span class="Number">(2)&#x2003;</span>'
    '<span class="Text Intro Justify">CIVIL ACTION.<span class="EmDash">&#x2014;</span>Any '
    "employer is liable.</span></div>"
    # a subsection with no text of its own: its first paragraph carries "(3)(a)"
    '<div class="Subsection"><div class="Paragraph"><span class="Number">(3)(a)&#x2003;</span>'
    '<span class="Text Intro Justify">Beginning in 2005, the rate is adjusted.</span></div>'
    '<div class="Paragraph"><span class="Number">(b)&#x2003;</span>'
    '<span class="Text Intro Justify">The rate is published.</span></div></div></span>'
    '<div class="History"><span class="HistoryText">s. 1, ch. 92-177.</span></div></div>'
    '<div class="Section"><span class="SectionNumber">448.08&#x2003;</span>'
    '<span class="Catchline"><span class="CatchlineText">Attorney fees.</span></span>'
    '<span class="SectionBody"><span class="Text Intro Justify">The court may award fees.'
    "</span></span></div></body></html>"
)

AZ = """<HTML><HEAD><TITLE>23-363 - Minimum wage</TITLE></HEAD><BODY>
<p><font color=GREEN>23-363</font>. <font color=PURPLE><u>Minimum wage</u></font></p>
<p>A. Employers shall pay employees no less than the minimum wage.</p>
<p>1. One rule:</p>
<p>(a) a nested item.</p>
<p>B. A second paragraph.</p>
</BODY></HTML>"""

AZ_INDEX = """<div>Chapter 2 Employment practices</div><div>Article 8 Minimum wage</div>
<a href="/viewdocument/?docName=https://www.azleg.gov/ars/23/00363.htm">23-363</a>"""


def test_texas_keeps_its_nesting_and_drops_history(tmp_path: Path) -> None:
    (tmp_path / "la.61.htm").write_text(TX, encoding="utf-8")
    out = _script().texas(tmp_path, None)
    assert out.splitlines()[:9] == [
        "Division - Title 2. Part - Chapter 61. Article -",
        "§ 61.001. DEFINITIONS. In this chapter:",
        '(1) "Commission" means the Texas Workforce Commission.',
        '(3) "Employee" means an individual. The term does not include:',
        "(A) a relative; or",
        "§ 61.002. COMMISSION DUTIES.",  # the first subdivision starts its own line
        "(a) The commission shall:",
        "(1) administer this chapter; and",
        "(b) The commission may require reports.",
    ]
    assert "Acts 1993" not in out and "Amended by" not in out and "SUBTITLE" not in out
    nodes = {n.label: n for n in parse(normalize_us_text(out))}
    assert nodes["§ 61.002"].node_type == "articulo"
    assert [n.node_type for n in parse(normalize_us_text(out)) if n.label == "(1)"] == [
        "inciso", "inciso",
    ]  # fmt: skip


def test_florida_only_subsections_start_a_line_and_the_dash_stays(tmp_path: Path) -> None:
    (tmp_path / "0448.html").write_text(FL, encoding="utf-8")
    out = _script().florida(tmp_path)
    assert out.splitlines() == [
        "Division - Title XXXI. Part - Chapter 448. Article -",
        "§ 448.07. Wage rate discrimination.",
        "(1) DEFINITIONS.—",
        '  (a) "Employee" means any individual.',
        "(2) CIVIL ACTION.—Any employer is liable.",
        "(3) (a) Beginning in 2005, the rate is adjusted.",
        "  (b) The rate is published.",
        "§ 448.08. Attorney fees. The court may award fees.",
    ]
    nodes = parse(normalize_us_text(out))
    # the indented "(a)" is joined to its subsection, never typed at the wrong depth, and a fused
    # "(3)(a)" opens subsection (3) instead of joining subsection (2)
    assert [n.label for n in nodes if n.node_type in ("fraccion", "inciso")] == [
        "(1)", "(2)", "(3)",
    ]  # fmt: skip
    assert "92-177" not in out


def test_arizona_sections_with_hyphenated_numbers(tmp_path: Path) -> None:
    (tmp_path / "00363.htm").write_text(AZ, encoding="utf-8")
    index = tmp_path / "title23.html"
    index.write_text(AZ_INDEX, encoding="utf-8")
    out = _script().arizona(tmp_path, index)
    assert out.splitlines()[:6] == [
        "Division - Title 23. Part - Chapter 2. Article 8",
        "§ 23-363. Minimum wage",
        "A. Employers shall pay employees no less than the minimum wage.",
        "1. One rule:",
        "  (a) a nested item.",
        "B. A second paragraph.",
    ]
    sec = next(n for n in parse(normalize_us_text(out)) if n.node_type == "articulo")
    assert sec.label == "§ 23-363"
    assert sec.token == "SEC23363"
    # "(a)" under "1." never becomes a subsection, and "B." is never pulled into it
    assert [n.node_type for n in parse(normalize_us_text(out))][
        -1
    ] == "articulo"  # the cite token verify.stem builds for "23-363"
