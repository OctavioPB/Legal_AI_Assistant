"""US statute grammar (WS2.T04): the California code dump format -> the same typed node tree.

Input shape (extracted from the official leginfo bulk data, see data/corpus/MANIFEST.md):

    Division 2 Title - Part 3 Chapter 5 Article -
    § 1102.5. (a)An employer ... (b)An employer ...      <- subdivisions may start mid-line
    (c)(1)An employer ...

Mapping onto the closed node-type set (no schema change): Division->libro, Title->titulo,
Part->capitulo, Chapter(+Article)->seccion, § section->articulo, (a)->fraccion, (1)->inciso,
(A)/(i)->parrafo. Case law (holding/syllabus) is not covered here: no case-law source is in the
demo corpus yet (PLAN WS2.T04 stays [~]).
"""

from __future__ import annotations

import re
from datetime import date

from app.ingestion.model import Node, NodeType
from app.ingestion.normalizer_mx import _freeze, _ident, _live, _Open, normalize_text

_HEADING = re.compile(
    r"^Division\s+(?P<d>\S+)\s+Title\s+(?P<t>\S+)\s+Part\s+(?P<p>\S+)\s+Chapter\s+(?P<c>\S+)"
    r"\s+Article\s+(?P<a>\S+)$"
)
# "§ 1102.5", "§ 61.0031" (Texas), "§ 448.110" (Florida), "§ 23-361.01" (Arizona: title-section).
# The hyphen was added for Arizona; California's parse is identical with or without it (checked).
# ADR-095: the United States Code numbers sections with letters inside ("§ 2000e-2", "§ 1324a") and
# the federal rules are "Rule 4.", "Rule 5.1."; a constitution's sections repeat their numbers in
# every article, so they carry it: "Art. I, § 8.", "Amend. XIV, § 1." (Texas: "Art. 1, § 3."), and
# an article or amendment without sections is one unit: "Art. V.", "Amend. I."; Texas' Code of
# Criminal Procedure numbers articles, "Art. 1.01.". Every loaded state text parses identically.
_PRE = r"(?:Art|Amend)\.\s+(?:[IVXLC]+[A-Z]?|\d+[A-Za-z]?)"  # California: "Art. XIIIA"
_SECTION = re.compile(
    rf"^(?:(?P<pre>{_PRE}),\s+)?(?P<kind>§|Rule|Art\.(?=\s*\d+[A-Za-z]*\.\d))\s*"
    r"(?P<num>\d+[A-Za-z]*(?:[.-]\d+[A-Za-z]*)*)\.?\s*(?P<rest>.*)$"
)
_WHOLE = re.compile(rf"^(?P<pre>{_PRE})\.\s+(?P<rest>.*)$")
# ADR-108: an article of Texas' Code of Criminal Procedure is divided into "Sec. 1.", "Sec. 2." ...;
# they were text, so "(b)" of Sec. 2 and "(b)" of Sec. 9 collided (-DUPn ids, a citation without its
# section). Inside an "Art." article such a line opens a division typed `parrafo` (like a Mexican
# apartado, ADR-023), between the article and its subsections.
_ART_SEC = re.compile(r"^Sec\.\s+(?P<num>\d+[A-Za-z]?(?:-[A-Za-z0-9]+)?)\.\s*(?P<rest>.*)$")
_ART_SEC_LEVEL = 5.5
_SUB = re.compile(r"^\((?P<tok>[A-Za-z]{1,4}|\d{1,3})\)")
# ADR-108: the United States Code keeps a repealed or transferred subdivision as a bracketed line,
# "[(4) Repealed. Pub. L. 116-94, ...]", "[(b) Transferred]", "[(v), (w) Repealed. ...]": it was
# text of the previous unit (shown as law in force); now its own unit, not current. Only a bracket
# that opens with a marker AND says repealed / transferred / omitted (state codes print "[one or
# more ...]" form blanks, never this).
_GONE = r"(?:Repealed|Transferred|Omitted)\b"
_BRACKET_SUB = re.compile(
    r"^\[\((?P<tok>[A-Za-z]{1,4}|\d{1,3})\)"
    rf"(?=(?:\s*,?\s*(?:and\s+|to\s+)?\([A-Za-z0-9-]{{1,5}}\))*\s*{_GONE})"
)
_GONE_TEXT = re.compile(rf"^(?:\s*,?\s*(?:and\s+|to\s+)?\([A-Za-z0-9-]{{1,5}}\))*\s*{_GONE}")
_ROMAN_LOWER = {"i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"}
# ADR-102: a node is repealed when its OWN text is the repeal ("§ 1. Repealed.", "§ 5-45.1.
# (Repealed).", "(c) Repealed by Acts 2023 ..."), never because a sentence mentions repeal ("as
# repealed by", "Amending and repealing.", "shall remain in effect only until ... and as of that
# date is repealed").
# A repeal of several subdivisions at once names the others first: "(c), (d) Repealed by Acts ...".
_DEROGA = re.compile(
    r"^(?:\s*,?\s*(?:and\s+|to\s+)?\([A-Za-z0-9-]{1,5}\))*\s*[\[(]?\s*(?:repealed|inoperative)\b",
    re.IGNORECASE,
)
# Texas prints a section's own repeal as a line after its text: "Repealed by Acts 2025, 89th Leg.,
# ..., eff. September 1, 2025." It repeals the section from that date; a later date (53 articles
# of the Code of Criminal Procedure, eff. April 1, 2027) leaves it in force until then.
_REPEALED_BY = re.compile(
    r"^Repealed by\b.*?\beff\.\s+(?P<m>[A-Z][a-z]{2})[a-z]*\.?\s+(?P<d>\d{1,2}),\s+(?P<y>\d{4})"
)
_MONTHS = {
    m: i
    for i, m in enumerate(
        ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1
    )
}

# subdivision depth: 6 (a) / 7 (1) / 8 (A) / 9 (i)
_SUB_TYPE: dict[int, NodeType] = {6: "fraccion", 7: "inciso", 8: "parrafo", 9: "parrafo"}
# cite-token prefix per depth, so (I) uppercase and (i) roman never collide under one parent
_SUB_PREFIX = {6: "SUB", 7: "SUB", 8: "SUBU", 9: "SUBR"}


def normalize_us_text(raw: str) -> str:
    """Generic normalization + joining of soft-wrapped lines (newline followed by indentation)."""
    return re.sub(r"\n[ \t]+", " ", normalize_text(raw))


def _sub_level(tok: str, top_level: float) -> int | None:
    """Depth of a "(x)" marker given the depth of the node currently open; None = not a marker."""
    if tok.isdigit():
        return 7
    if tok.isupper() and tok.isalpha() and len(tok) == 1:
        return 8
    if tok.islower() and tok.isalpha():
        if tok in _ROMAN_LOWER and top_level >= 8:  # (i) inside an (A) is a roman, else a letter
            return 9
        return 6 if len(tok) == 1 else None
    return None


def repeal_date(line: str) -> date | None:
    m = _REPEALED_BY.match(line)
    if m is None or m["m"] not in _MONTHS:
        return None
    try:
        return date(int(m["y"]), _MONTHS[m["m"]], int(m["d"]))
    except ValueError:
        return None


def parse(src: str, *, today: date | None = None) -> list[Node]:
    """`today` decides whether a dated repeal ("Repealed by ..., eff. <date>") is in force yet."""
    today = today or date.today()
    roots: list[_Open] = []
    stack: list[_Open] = []
    level: dict[int, float] = {}
    chain: tuple[str | None, ...] = ()
    texas_articles: set[int] = set()  # ids of "Art. 1.01." sections, the only ones with "Sec. N."

    def add(node: _Open, lvl: float) -> None:
        while stack and level[id(stack[-1])] >= lvl:
            stack.pop()
        node.parent = stack[-1] if stack else None
        (node.parent.children if node.parent else roots).append(node)
        level[id(node)] = lvl
        stack.append(node)

    def new(ntype: NodeType, label: str, token: str, start: int, end: int, lvl: float) -> _Open:
        n = _Open(ntype, label, token, ntype[0], start)
        n.end = n.own_end = end
        add(n, lvl)
        n.touch(end, own=True)
        return n

    def feed(text: str, start: int) -> None:
        """One logical line starting at absolute offset `start` (recurses on a mid-line rest)."""
        nonlocal chain
        end = start + len(text)
        s = text.strip()
        if not s:
            return
        m = _HEADING.match(s)
        if m:
            vals = [None if m[k] == "-" else m[k].rstrip(".") for k in "dtpca"]
            new_chain = (
                vals[0],
                vals[1],
                vals[2],
                f"{vals[3]}|{vals[4]}" if vals[3] or vals[4] else None,
            )
            names = ("Division", "Title", "Part", "Chapter")
            types: tuple[NodeType, ...] = ("libro", "titulo", "capitulo", "seccion")
            first = next((i for i in range(4) if i >= len(chain) or chain[i] != new_chain[i]), 4)
            # A heading line always ends the open section, even when it repeats the previous
            # chain and so creates no node (otherwise later subdivisions would hang from it).
            while stack and level[id(stack[-1])] >= 5:
                stack.pop()
            for i in range(first, 4):
                v = new_chain[i]
                if v is None:
                    continue
                if i == 3:
                    ch, art = v.split("|")
                    label = "Chapter " + ch if ch != "None" else ""
                    if art != "None":
                        label = (label + " Article " + art).strip()
                    token = "C" + _ident(
                        (ch if ch != "None" else "") + "A" + (art if art != "None" else "")
                    )
                else:
                    label = f"{names[i]} {v}"
                    token = names[i][0] + _ident(v)
                new(types[i], label, token.upper(), start, end, i + 1)
            chain = new_chain
            return
        m = _SECTION.match(s)
        whole = None if m else _WHOLE.match(s)
        if m or whole:
            lead = len(text) - len(text.lstrip())
            if m:
                num = m["num"]
                word, prefix = {"Rule": ("Rule", "RULE"), "Art.": ("Art.", "ART")}.get(
                    m["kind"], ("§", "SEC")
                )
                label = f"{word} {num}"
                # ADR-096: a number with two or more hyphens (New Mexico's "12-1-11") keeps them
                # as "H", or "12-1-11" and "12-11-1" would share one token; one hyphen ("23-363",
                # "2000e-2") drops as before
                tok = num.replace("-", "H") if num.count("-") >= 2 else num
                token = prefix + _ident(tok.replace(".", "P")).upper()
                if m["pre"]:
                    label = f"{m['pre']}, {label}"
                    token = _ident(m["pre"]).upper() + token
            else:
                assert whole is not None
                m = whole
                label, token = whole["pre"], _ident(whole["pre"]).upper()
            node = new(
                "articulo", label, token,
                start + lead, start + lead + len(s[: len(s) - len(m["rest"])].rstrip()), 5,
            )  # fmt: skip
            if whole is None and m["kind"] == "Art.":
                texas_articles.add(id(node))
            rest = m["rest"]
            if rest:
                rest_off = start + lead + (len(s) - len(rest))
                if _SUB.match(rest):
                    feed(rest, rest_off)  # first subdivision shares the heading line
                else:
                    node.touch(rest_off + len(rest), own=True)
                    node.has_text = _live(rest)
                    if _DEROGA.match(rest):
                        node.current = False
            return
        top = stack[-1] if stack else None
        am = _ART_SEC.match(s)
        article = next((x for x in reversed(stack) if level[id(x)] == 5), None)
        if am and article is not None and id(article) in texas_articles:
            lead = len(text) - len(text.lstrip())
            rest = am["rest"]
            head_end = start + lead + len(s) - len(rest)
            node = new(
                "parrafo", f"Sec. {am['num']}", "SEC" + _ident(am["num"]).upper(),
                start + lead, len(s[: len(s) - len(rest)].rstrip()) + start + lead, _ART_SEC_LEVEL,
            )  # fmt: skip
            if rest:
                if _SUB.match(rest):
                    feed(rest, head_end)
                else:
                    node.touch(head_end + len(rest), own=True)
                    node.has_text = _live(rest)
                    if _DEROGA.match(rest):
                        node.current = False
            return
        sm = _SUB.match(s) or _BRACKET_SUB.match(s)
        if sm and top is not None and level[id(top)] >= 5:
            tok = sm["tok"]
            lvl = _sub_level(tok, level[id(top)])
            if lvl is not None:
                lead = len(text) - len(text.lstrip())
                label = f"({tok})"
                # a marker directly followed by another "(x)" opens both ("(c)(1)Any ...")
                inner = s[len(sm[0]) :]
                node = new(
                    _SUB_TYPE[lvl], label, _SUB_PREFIX[lvl] + _ident(tok).upper(), start + lead,
                    start + lead + len(sm[0]), lvl,
                )  # fmt: skip
                if inner:
                    off = start + lead + len(sm[0])
                    if _SUB.match(inner):
                        feed(inner, off)
                    else:
                        node.touch(off + len(inner), own=True)
                        node.has_text = _live(inner)
                        if _DEROGA.match(inner) or (s[0] == "[" and _GONE_TEXT.match(inner)):
                            node.current = False
                return
        # loose continuation text belongs to whatever is open
        if top is not None and level[id(top)] >= 5:
            own = not top.has_text
            top.touch(end, own=True)
            top.has_text = top.has_text or _live(s)
            if own and _DEROGA.match(s):
                top.current = False
            when = repeal_date(s)
            if when is not None and when <= today:
                section = next(x for x in reversed(stack) if level[id(x)] == 5)
                section.current = False
        else:
            p = new("parrafo", "Paragraph", "PARR", start, end, 6)
            p.flagged = True

    pos = 0
    for line in src.split("\n"):
        feed(line, pos)
        pos += len(line) + 1
    out: list[Node] = []
    _freeze(roots, None, "d", out)
    return out
