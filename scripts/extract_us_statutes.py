"""Official downloads of US state statutes -> the California dump format the US grammar reads.

    uv run python -I scripts/extract_us_statutes.py tx <dir of la.*.htm> <out.txt> --chapters 21,61
    uv run python -I scripts/extract_us_statutes.py fl <dir of NNNN.html> <out.txt>
    uv run python -I scripts/extract_us_statutes.py az <dir of NNNNN.htm> <out.txt> --title-index X

Sources (data/corpus/MANIFEST.md): Texas, the Labor Code's zipped HTML from tcss.legis.texas.gov
(the file server of statutes.capitol.texas.gov); Florida, whole chapters from Online Sunshine
(leg.state.fl.us); Arizona, one page per section from azleg.gov (crawl-delay honoured by the fetch).

Output shape (app/ingestion/normalizer_us.py):

    Division - Title 2. Part - Chapter 61. Article -
    § 61.001. DEFINITIONS. In this chapter:
    (1) "Commission" means ...

Only levels whose names are right are written in the heading line (Title, Chapter, and Arizona's
Article); a Texas subtitle or subchapter or a Florida part is left out rather than mislabelled as a
Part or an Article. Subdivision markers the grammar reads as (a)/(1)/(A)/(i) stay on their own line
only where the state nests them that way (Texas). Florida nests (1)/(a)/1. and Arizona A./1./(a),
so there only the top level (Florida's subsections) starts a line, and deeper levels are indented,
which the normalizer joins to their parent line: nothing is typed at the wrong depth. History notes
("Acts 1993, ...", Florida's "History.—") are not statute text and are dropped, as the California
extraction drops them. Standard library only.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import ClassVar


class _Blocks(HTMLParser):
    """Collects text per block element, with the element's class and inline style."""

    BLOCK: ClassVar[frozenset[str]] = frozenset(
        {"p", "div", "br", "h1", "h2", "h3", "h4", "li", "tr", "pre"}
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, str, str]] = []  # (class, style, text)
        self._cls: list[tuple[str, str, str]] = []
        self._buf: list[str] = []
        self._skip = 0

    def _flush(self) -> None:
        t = "".join(self._buf)
        self._buf = []
        if t.strip():
            cls, style = (self._cls[-1][1], self._cls[-1][2]) if self._cls else ("", "")
            self.blocks.append((cls, style, t))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "head", "title"):
            self._skip += 1
            return
        a = dict(attrs)
        if tag in self.BLOCK:
            self._flush()
            self._cls.append((tag, a.get("class") or "", a.get("style") or ""))

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "head", "title"):
            self._skip = max(0, self._skip - 1)
            return
        if tag in self.BLOCK:
            self._flush()
            for i in range(len(self._cls) - 1, -1, -1):
                if self._cls[i][0] == tag:
                    del self._cls[i:]
                    break

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._buf.append(data)


def _ws(s: str) -> str:
    return re.sub("[ \t\u00a0\u2002\u2003]+", " ", s).strip()  # no-break, en, em spaces


# --- Texas ---------------------------------------------------------------------------------------
_TX_TITLE = re.compile(r"^TITLE (\d+[A-Z]?)\.")
_TX_CHAPTER = re.compile(r"^CHAPTER (\d+[A-Z]?)\.")
_TX_SEC = re.compile(r"^Sec\. (\d+\.\d+[A-Z]?)\.\s+(.*)$")
# ADR-095: the Code of Criminal Procedure numbers "Art. 1.01."; the Constitution "ARTICLE 1." with
# "Sec. 3." inside it (written "Art. 1, § 3." so the number is unique)
_TX_ART = re.compile(r"^Art\. (\d+[A-Z]*\.\d+[A-Z]?)\.\s+(.*)$")
_TX_CN_ARTICLE = re.compile(r"^ARTICLE (\d+[A-Z]?)\.")
_TX_CN_SEC = re.compile(r"^Sec\. (\d+[a-z]?(?:-[a-z])?)\.\s+(.*)$")
_TX_HISTORY = re.compile(
    r"^(Acts \d{4}|Added by Acts|Amended by|Renumbered|Redesignated|Transferred|Reenacted)"
)
# the catchline ends at the first ".  " followed by a subdivision marker: "DUTIES.  (a)  The ..."
_TX_FIRST_SUB = re.compile(r"^(?P<head>[^a-z]*?[.)]) {1,2}(?P<sub>\([a-z0-9]{1,4}\) .*)$")


def texas(src: Path, chapters: set[str] | None, prefix: str = "la") -> str:
    """`prefix`: the code's file prefix inside its zip (la = Labor, pe = Penal, cn = Constitution
    ...), compared without case. The Constitution's files are articles, not chapters."""
    out: list[str] = []
    files = sorted(
        (f for f in src.glob("*.htm") if f.stem.split(".", 1)[0].lower() == prefix.lower()),
        key=lambda p: _chapter_key(p.stem.split(".", 1)[1]),
    )
    constitution = prefix.lower() == "cn"
    for f in files:
        ch = f.stem.split(".", 1)[1].upper()
        if chapters and ch not in chapters:
            continue
        p = _Blocks()
        p.feed(f.read_text(encoding="utf-8-sig", errors="replace"))
        title = chapter = None
        article: str | None = None
        for _cls, _style, raw in p.blocks:
            t = _ws(raw)
            if not t:
                continue
            if constitution:
                m = _TX_CN_ARTICLE.match(t)
                if m:
                    article = m[1]
                    if not out:
                        out.append("Division - Title - Part - Chapter - Article -")
                    continue
                if _TX_HISTORY.match(t) or article is None or t.isupper():
                    continue
                m = _TX_CN_SEC.match(t)
                if m:
                    rest = m[2]
                    fm = _TX_FIRST_SUB.match(rest)
                    head = f"Art. {article}, § {m[1]}."
                    if fm:
                        out.append(f"{head} {fm['head']}")
                        out.append(_tx_sub(fm["sub"]))
                    else:
                        out.append(f"{head} {rest}")
                    continue
                if out and out[-1].startswith("Art. "):
                    out.append(_tx_sub(t))
                continue
            m = _TX_TITLE.match(t)
            if m:
                title = m[1]
                continue
            m = _TX_CHAPTER.match(t)
            if m and chapter is None:
                chapter = m[1]
                out.append(f"Division - Title {title or '-'}. Part - Chapter {chapter}. Article -")
                continue
            if t.isupper() and not t.startswith("("):  # subtitle / subchapter / chapter headings
                continue
            if _TX_HISTORY.match(t):
                continue
            m = _TX_SEC.match(t)
            kind = "§"
            if not m:
                m = _TX_ART.match(t)
                kind = "Art."
            if m:
                rest = m[2]
                fm = _TX_FIRST_SUB.match(rest)
                if fm:
                    out.append(f"{kind} {m[1]}. {fm['head']}")
                    out.append(_tx_sub(fm["sub"]))
                else:
                    out.append(f"{kind} {m[1]}. {rest}")
                continue
            if chapter is None:
                continue
            out.append(_tx_sub(t))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _tx_sub(t: str) -> str:
    # "(1)  text" -> "(1) text"; the grammar reads the marker at the start of the line
    return re.sub(r"^(\([A-Za-z0-9-]{1,5}\))\s+", r"\1 ", t)


def _chapter_key(s: str) -> tuple[int, str]:
    m = re.match(r"(\d+)(.*)", s)
    return (int(m[1]), m[2]) if m else (10**9, s)


# --- Florida -------------------------------------------------------------------------------------
_FL_TITLE = re.compile(r"Title\s+([XLVI]+)\b")
_FL_FUSED = re.compile(r"^(\(\d+\))(?=\()")


def florida(src: Path) -> str:
    out: list[str] = []
    for f in sorted(src.glob("*.html")):
        s = f.read_text(encoding="utf-8", errors="replace")
        # the dash inside a subsection's text is its own span ("WAGES.<span>—</span>Any ...")
        s = re.sub(r'<span class="EmDash">([^<]*)</span>', r"\1", s)
        mt = _FL_TITLE.search(s)
        mc = re.search(r'class="ChapterNumber">\s*(?:Chapter|CHAPTER)\s+(\d+[A-Z]?)', s)
        if not mc:
            sys.stderr.write(f"{f.name}: no chapter number, skipped\n")
            continue
        out.append(f"Division - Title {mt[1] if mt else '-'}. Part - Chapter {mc[1]}. Article -")
        body = s[s.find('<div class="Section"') :]
        for sec in re.split(r'(?=<div class="Section">)', body):
            if not sec.startswith('<div class="Section">'):
                continue
            num = re.search(r'class="SectionNumber">([^<]+)<', sec)
            if not num:
                continue
            number = _ws(html.unescape(num[1]))
            catch = re.search(r'class="CatchlineText">(.*?)</span>', sec, re.S)
            head = _ws(html.unescape(re.sub("<[^>]+>", "", catch[1]))) if catch else ""
            sec = re.sub(r'<div class="History">.*', "", sec, flags=re.S)
            lines = _fl_lines(sec)
            first = lines[0][1] if lines and lines[0][0] == "text" else None
            out.append(f"§ {number}. {head}" + (f" {first}" if first else ""))
            sec_out: list[str] = []
            for kind, t in lines[1:] if first else lines:
                fused = _FL_FUSED.match(t)
                if kind == "deep" and fused:
                    # a subsection without text of its own prints "(4)(a) ..." on its first
                    # paragraph: that line opens subsection (4); the space keeps "(a)" as text
                    sec_out.append(f"{fused[1]} {t[fused.end() :]}")
                    continue
                sec_out.append(t if kind in ("sub", "text") else "  " + t)
            out += _fl_unjoin_long(sec_out)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


# ADR-095: a subsection whose joined text passes this many characters (drug schedules, the
# sentencing chart, tax exemption lists) would be one unit over the embedder window; its numbered
# items ("1.", "a.", never "(a)", which would be typed at a wrong depth) then keep their own lines,
# so the chunker can split it by line. No shorter subsection changes.
_FL_LONG = 20_000


def _fl_unjoin_long(lines: list[str]) -> list[str]:
    out: list[str] = []
    group: list[str] = []

    def flush() -> None:
        if sum(len(x) for x in group) > _FL_LONG:
            out.extend(x.lstrip() if x.startswith("  ") and not x.lstrip().startswith("(") else x
                       for x in group)  # fmt: skip
        else:
            out.extend(group)
        group.clear()

    for line in lines:
        if not line.startswith("  "):
            flush()
        group.append(line)
    flush()
    return out


def _fl_lines(sec: str) -> list[tuple[str, str]]:
    """(kind, text) per block of a section body, in order: `text` = the section's own text before
    any subdivision, `sub` = a Subsection "(1) ...", `deep` = a Paragraph or lower ("(a)", "1.")."""
    body = sec[sec.find('class="SectionBody"') :] if 'class="SectionBody"' in sec else ""
    res: list[tuple[str, str]] = []
    kind, number = "text", ""
    for m in re.finditer(
        r'<div class="(Subsection|Paragraph|SubParagraph|SubSubParagraph)"'
        r'|<span class="Number">([^<]*)</span>'
        r'|<span[^>]*class="Text[^"]*"[^>]*>(.*?)</span>',
        body,
        re.S,
    ):
        if m[1]:
            kind, number = ("sub" if m[1] == "Subsection" else "deep"), ""
        elif m[2] is not None:
            number = _ws(html.unescape(m[2]))
        else:
            t = _ws(html.unescape(re.sub("<[^>]+>", "", m[3] or "")))
            if t:
                res.append((kind, f"{number} {t}".strip()))
                number = ""
    return res


# --- Arizona -------------------------------------------------------------------------------------
_AZ_NUM = re.compile(r"^(\d+-\d+(?:\.\d+)?)\.\s*(.*)$")


def arizona(src: Path, title_html: Path | None) -> str:
    articles = _az_articles(title_html) if title_html else {}
    out: list[str] = []
    last: tuple[str, str] | None = None
    for f in sorted(src.glob("*.htm"), key=lambda p: _az_key(p.stem)):
        p = _Blocks()
        p.feed(f.read_text(encoding="utf-8", errors="replace"))
        texts = [_ws(b[2]) for b in p.blocks if _ws(b[2])]
        i = next((k for k, t in enumerate(texts) if _AZ_NUM.match(t)), None)
        if i is None:
            sys.stderr.write(f"{f.name}: no section heading, skipped\n")
            continue
        m = _AZ_NUM.match(texts[i])
        assert m
        num = m[1]
        ch_art = articles.get(num, ("-", "-"))
        if ch_art != last:
            out.append(f"Division - Title {num.split('-')[0]}. Part - Chapter {ch_art[0]}. "
                       f"Article {ch_art[1]}")  # fmt: skip
            last = ch_art
        # two official texts may share a number ("23-362; Version 1 - Definitions" next to
        # "23-362 - Minimum wage; prohibition"): the version is said, never dropped
        version = re.search(r"<TITLE>[^<]*;\s*(Version\s+\d+)", f.read_text(errors="replace"), re.I)
        out.append(f"§ {num}. " + (f"({version[1]}) " if version else "") + m[2])
        for t in texts[i + 1 :]:
            if t.startswith("Arizona Legislature") or t.startswith("©"):
                break
            # Arizona nests A. / 1. / (a): an "(a)" is under a "1.", never a subsection of the
            # section, so it is indented (joined to its parent line) and never opens a unit;
            # "(Caution: ...)" notes join the heading the same way
            out.append("  " + t if t.startswith("(") else t)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


_ROMAN_AZ = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII",
             "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII", "XXIII", "XXIV",
             "XXV", "XXVI", "XXVII", "XXVIII", "XXIX", "XXX"]  # fmt: skip


def arizona_constitution(src: Path) -> str:
    """ADR-095: azleg.gov/const/<article>/<section>.htm, one page per section (crawl-delay 120):
    "Art. II, § 4. Due process of law. No person shall ..." (the page's "Section 4." dropped)."""
    out = ["Division - Title - Part - Chapter - Article -"]
    for f in sorted(src.glob("*.htm"), key=lambda p: _az_key(p.stem)):
        raw = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(
            r"<TITLE>\s*Article\s+(\d+)\s+Section\s+(\d+[A-Za-z.]*)\s*-\s*([^<]*)</TITLE>",
            raw,
            re.I,
        )
        if not m:
            sys.stderr.write(f"{f.name}: no title, skipped\n")
            continue
        body = re.sub(r"<[^>]+>", " ", raw.split("</HEAD>", 1)[-1])
        body = _ws(html.unescape(body))
        body = re.sub(rf"^\s*{re.escape(m[2])}\.\s*{re.escape(_ws(m[3]))}\s*", "", body)
        body = re.sub(rf"^Section\s+{re.escape(m[2])}\.\s*", "", body)
        out.append(f"Art. {_ROMAN_AZ[int(m[1])]}, § {m[2].rstrip('.')}. {_ws(m[3])}. {body}")
    return "\n".join(out) + "\n"


def _az_key(stem: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", stem))


def _az_articles(title_html: Path) -> dict[str, tuple[str, str]]:
    """section number -> (chapter, article), read from the title's own index page."""
    s = title_html.read_text(encoding="utf-8", errors="replace")
    res: dict[str, tuple[str, str]] = {}
    chapter = article = "-"
    for m in re.finditer(
        r"(?:Chapter\s+(\d+(?:\.\d+)?))|(?:Article\s+(\d+(?:\.\d+)?))"
        r"|(?:ars/\d+/(\d+)(?:[.-](\d+))?\.htm)",
        s,
    ):
        if m[1]:
            chapter, article = m[1], "-"
        elif m[2]:
            article = m[2]
        elif m[3]:
            title = re.search(r"ars/(\d+)/", m[0])
            assert title
            n = f"{int(title[1])}-{int(m[3])}" + (f".{m[4]}" if m[4] else "")
            res.setdefault(n, (chapter, article))
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="extract_us_statutes")
    ap.add_argument("state", choices=["tx", "fl", "az", "az-const"])
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--chapters", help="tx: comma-separated chapter numbers to keep")
    ap.add_argument(
        "--prefix", default="la", help="tx: the code's file prefix (la, pe, fa, cn, ...)"
    )
    ap.add_argument("--title-index", type=Path, help="az: the title's index page (chapter/article)")
    a = ap.parse_args(argv)
    if a.state == "tx":
        chapters = {c.strip().upper() for c in a.chapters.split(",")} if a.chapters else None
        text = texas(a.src, chapters, a.prefix)
    elif a.state == "fl":
        text = florida(a.src)
    elif a.state == "az-const":
        text = arizona_constitution(a.src)
    else:
        text = arizona(a.src, a.title_index)
    a.out.write_text(text, encoding="utf-8", newline="\n")
    n = sum(1 for line in text.splitlines() if line.startswith("§ "))
    sys.stdout.write(f"{a.out.name}: {n} sections, {len(text)} chars\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
