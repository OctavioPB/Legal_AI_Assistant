"""ADR-096: preparation rules, grammar and converters added for five more states, two municipalities
and Washington, Illinois and New Mexico."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from app.ingestion.normalizer_mx import normalize_text
from app.ingestion.normalizer_mx import parse as parse_mx
from app.ingestion.normalizer_us import normalize_us_text
from app.ingestion.normalizer_us import parse as parse_us

ROOT = Path(__file__).resolve().parents[2]


def _script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "corpus" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _mx_articles(text: str) -> list[str]:
    return [n.token for n in parse_mx(normalize_text(text)) if n.node_type == "articulo"]


def test_an_ordinal_sign_and_a_capital_open_an_article_but_a_degree_sign_does_not() -> None:
    assert _mx_articles("Art. 1º El Estado de Sinaloa es libre.\nArt. 2º En lo que atañe.\n") == [
        "ART1",
        "ART2",
    ]
    # Zacatecas' transitorios print the degree sign the same way: they stay as they were read
    assert _mx_articles("Artículo 2° Se derogan las leyes.\n") == []


def test_repealed_runs_are_split_and_bare_numbers_get_their_heading() -> None:
    prep = _script("prep_mx_state_text")
    lines = [
        "ARTÍCULO 59. (DEROGADO, P.O. 15 DE DICIEMBRE DE 2015) ARTÍCULO 60. (DEROGADO, P.O. 15 DE "
        "DICIEMBRE DE 2015)",
        "740. (DEROGADO, P.O. 15 DE DICIEMBRE DE 2015)",
        "ARTÍCULO 61. El texto (vigente) ARTÍCULO 62 no se toca si no está derogado.",
    ]
    out, n = prep.repealed_run(lines)
    assert out[:3] == [
        "ARTÍCULO 59. (DEROGADO, P.O. 15 DE DICIEMBRE DE 2015)",
        "ARTÍCULO 60. (DEROGADO, P.O. 15 DE DICIEMBRE DE 2015)",
        "ARTÍCULO 740. (DEROGADO, P.O. 15 DE DICIEMBRE DE 2015)",
    ]
    assert out[3] == lines[2]
    assert n == 2


def test_titled_articles_and_leading_notes_only_break_lines() -> None:
    prep = _script("prep_mx_state_text")
    out, n = prep.titled_articles(["Artículo 21 (Modificación de penas después de sentencia)"])
    assert (out, n) == (["Artículo 21", "(Modificación de penas después de sentencia)"], 1)
    out, n = prep.leading_notes(["(REFORMA PUBLICADA EN EL P.O. NÚM. 267) Artículo 7.- Cuando se"])
    assert (out, n) == (["(REFORMA PUBLICADA EN EL P.O. NÚM. 267)", "Artículo 7.- Cuando se"], 1)
    titled = "\n".join(prep.titled_articles(["Artículo 21 (Modificación de penas)", "Texto."])[0])
    assert _mx_articles(titled) == ["ART21"]


def _us_tokens(text: str) -> list[str]:
    return [n.token for n in parse_us(normalize_us_text(text)) if n.node_type == "articulo"]


def test_washington_sections_keep_numbered_subsections_and_join_deeper_items(
    tmp_path: Path,
) -> None:
    ext = _script("extract_us_statutes")
    d = tmp_path / "9A.32"
    d.mkdir()
    (d / "9A.32.030.htm").write_text(
        "<html><body><div><h3><!-- field: Citations -->RCW <a href='x'>9A.32.030</a>"
        "<!-- field: --></h3></div><div><h3><!-- field: CaptionsTitles -->Murder in the first "
        "degree.<!-- field: --></h3></div><div><!-- field: Text -->"
        "<div>(1) A person is guilty of murder in the first degree when:</div>"
        "<div>(a) With a premeditated intent; or</div>"
        "<div>(2) Murder in the first degree is a class A felony.</div>"
        "<!-- TextEnd --><!-- field: --></div><div>[1975 c 260]</div></body></html>",
        encoding="utf-8",
    )
    out = ext.washington(tmp_path)
    assert "§ 9A.32.030. Murder in the first degree." in out
    assert "  (a) With a premeditated intent; or" in out  # joined to "(1)", never its own unit
    assert "1975" not in out
    assert _us_tokens(out) == ["SEC9AP32P030"]


def test_illinois_sections_drop_citation_lines_and_history(tmp_path: Path) -> None:
    ext = _script("extract_us_statutes")
    (tmp_path / "9-1.html").write_text(
        '<table><tr><td><div align="justify"><code>&nbsp;&nbsp;&nbsp;&nbsp;</code><code><font>'
        "(720 ILCS 5/9-1)</font></code> <code><font>(from Ch. 38, par. 9-1)</font></code><br>"
        "<code>&nbsp;&nbsp;&nbsp;&nbsp;</code><code><font>Sec. 9-1. </font></code><code><font>"
        "First degree murder. </font></code><br><code>&nbsp;&nbsp;&nbsp;&nbsp;</code><code><font>"
        "(a) A person who kills an individual\nwithout lawful justification</font></code></div></td>"
        '</tr><tr><td><table><tr><td width="1"></td><td><div align="justify"><code><font>commits '
        "first degree murder.</font></code></div></td></tr></table></td></tr><tr><td>"
        '<div align="justify"><code>&nbsp;&nbsp;&nbsp;&nbsp;</code><code><font>(Source: P.A. '
        "103-51, eff. 1-1-24.)</font></code></div></td></tr></table>",
        encoding="utf-8",
    )
    out = ext.illinois(tmp_path)
    assert "§ 9-1. First degree murder." in out
    assert "(a) A person who kills an individual without lawful justification commits first " in out
    assert "ILCS" not in out and "Source" not in out and "Ch. 38" not in out
    assert _us_tokens(out) == ["SEC91"]


def test_washington_constitution_drops_superseded_texts(tmp_path: Path) -> None:
    ext = _script("extract_us_statutes")
    src = tmp_path / "WA CONSTITUTION.htm"
    src.write_text(
        "<p>ARTICLE I</p><p>DECLARATION OF RIGHTS</p><p>SECTION 11 RELIGIOUS FREEDOM. Absolute "
        "freedom of conscience.</p><p>NOTES:</p><p>Original text — Art. 1 Section 11 RELIGIOUS "
        "FREEDOM — the old wording.</p><p>SECTION 12 SPECIAL PRIVILEGES. No law shall be passed.</p>",
        encoding="utf-8",
    )
    out = ext.washington_constitution(src)
    assert "Art. I, § 11. RELIGIOUS FREEDOM. Absolute freedom of conscience." in out
    assert "old wording" not in out and "DECLARATION OF RIGHTS" not in out
    assert _us_tokens(out) == ["ARTISEC11", "ARTISEC12"]


def test_a_node_with_no_text_is_no_chunk() -> None:
    from app.ingestion.chunker import Chunker
    from app.ingestion.model import DocMeta, Node
    from app.ingestion.tokens import ApproxCounter

    src = "Artículo 1.- Texto del artículo:\nI. Primera fracción.\n"
    head = len("Artículo 1.- Texto del artículo:\n")
    nodes = [
        Node(path="d.a1", parent=None, node_type="articulo", label="Artículo 1", token="ART1",
             ordinal=1, start=0, end=len(src), own_end=head),
        # León's Código Reglamentario: a paragraph opened, empty, where a fracción begins
        Node(path="d.a1.p1", parent="d.a1", node_type="parrafo", label="Párrafo 1", token="P1",
             ordinal=1, start=head, end=head, own_end=head),
        Node(path="d.a1.fI", parent="d.a1", node_type="fraccion", label="Fracción I", token="FRACI",
             ordinal=2, start=head, end=len(src), own_end=len(src)),
    ]  # fmt: skip
    meta = DocMeta(country="MX", scope="LEON", code="CRDULEON", title="X", version_label="2023")
    chunks = Chunker(ApproxCounter()).chunk(src, nodes, meta)
    assert chunks and all(c.char_end > c.char_start for c in chunks)


def test_a_number_with_two_hyphens_keeps_them_so_two_sections_never_share_a_token() -> None:
    text = "\n".join(
        [
            "Division - Title - Part - Chapter 12. Article 1",
            "§ 12-1-11. One. Text one.",
            "§ 12-11-1. Other. Text other.",
            "§ 23-363. Arizona. Text.",
        ]
    )
    assert _us_tokens(text) == ["SEC12H1H11", "SEC12H11H1", "SEC23363"]


def test_an_illinois_section_number_keeps_its_decimal_part(tmp_path: Path) -> None:
    ext = _script("extract_us_statutes")
    (tmp_path / "13-202.1.html").write_text(
        '<div align="justify"><code>&nbsp;&nbsp;&nbsp;&nbsp;</code><code><font>(Text of Section '
        "from P.A. 104-1)</font></code></div>"
        '<div align="justify"><code>&nbsp;&nbsp;&nbsp;&nbsp;</code><code><font>Sec. 13-202.1. '
        "No limitations on certain actions.</font></code></div>",
        encoding="utf-8",
    )
    out = ext.illinois(tmp_path)
    assert "§ 13-202.1. No limitations on certain actions." in out
    assert "Text of Section" not in out
