"""Mexican legal grammar (WS2.T03): normalized text -> typed node tree.

Docling gives typography and reading order; this module owns the legal semantics (ADR-004).
Input is plain text (what the Docling wrapper will emit); every span indexes the normalized text
returned by `normalize_text`, so chunk `text` can be an exact slice of it.
Unparseable material is never guessed: loose text under a heading becomes a `parrafo` node.
"""

from __future__ import annotations

import re
import unicodedata

from app.ingestion.model import HEADING_TYPES, Node, NodeType

_RANK: dict[str, float] = {
    "libro": 1, "titulo": 2, "capitulo": 3, "seccion": 4,
    "articulo": 5, "transitorio": 5, "fraccion": 6, "inciso": 7,
}  # fmt: skip
# An "Apartado" (CPEUM art. 2, 41, 123: "A. ...", "B. ...") sits between an article and its
# fracciones, or between a fracción and its incisos when it appears inside one. It is stored as a
# `parrafo` node (content, chunked) with a half-step rank.
_APARTADO_RANK = 5.5
_APARTADO_IN_FRACCION_RANK = 6.5

_ORD = (
    r"(?:(?:D[eé]cimo|Vig[eé]simo)\s+)?(?:Primero|Segundo|Tercero|Cuarto|Quinto|Sexto|S[eé]ptimo"
    r"|Octavo|Noveno)|D[eé]cimo|Vig[eé]simo|[UÚ]nico"
)
_ROMAN = r"(?=[IVXLC])M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})"

_ORD_WORD = (
    r"(?:(?:D[eé]cimo|Vig[eé]simo|Trig[eé]simo)\s+)?(?:Primer[oa]?|Segund[oa]|Tercer[oa]?|Cuart[oa]"
    r"|Quint[oa]|Sext[oa]|S[eé]ptim[oa]|Octav[oa]|Noven[oa])|D[eé]cim[oa]|Vig[eé]sim[oa]"
    r"|[UÚ]nic[oa]|Preliminar"
    # ADR-049: Títulos numbered with cardinal words (LFT: "TITULO ONCE" ... "TITULO DIECISEIS")
    r"|Und[eé]cim[oa]|Duod[eé]cim[oa]|Once|Doce|Trece|Catorce|Quince|Diecis[eé]is|Diecisiete"
    r"|Dieciocho|Diecinueve|Veinte"
)
_HEADING = re.compile(
    rf"^(?P<kind>LIBRO|T[IÍ]TULO|CAP[IÍ]TULO|SECCI[OÓ]N)\s+"
    rf"(?P<id>(?:[IVXLC]+|\d+|{_ORD_WORD})(?:\s+(?:Bis|Ter|Qu[aá]ter))?)(?![\wáéíóúñ])",
    re.IGNORECASE,
)
_SUF_WORDS = (
    r"Bis|Bls|Ter|Qu[aá]ter|Cuarter|Quintus|Quinqui[eé]s|Sexies|Sextus|Septies|Septimus|Octies"
    r"|Octavus|Nonies"
    r"|Decies|Undecies|Duodecies"
)
_ARTICLE = re.compile(
    # ADR-095: the State of Mexico numbers its codes by book, "Artículo 2.345.-"
    # ADR-106: a stray period or ".-" after the word ("Artículo. 520.-", "Artículo.- 2583.-"; the
    # Docling clean-up removes it since ADR-098, five live texts were stored before that)
    # ADR-107: a hyphenated number, "Artículo 449-1.-" (Mexico City's Código Fiscal), "Art. 426-6.-"
    # (Campeche's Civil Code); only digits after the hyphen and only before the heading's own ".-"
    # ("15-A" stays a letter suffix)
    r"^Art(?:[ií]culo(?:\.-?)?|\.)\s*(?P<num>\d+(?:\.\d+(?=[\s.\-–—]))?(?:-\d+(?=\s*[.\-–—]))?)"
    r"(?:\s*[º°o]\.?)?"
    # ADR-106: "Bis 1.-" (an Arabic number: CPF, LGSM, Nuevo León, Jalisco), "Bis A." (a letter:
    # Sinaloa), Quinquies/Septies/Octies (Guerrero, Jalisco) and Colima's misprinted "BlS" were
    # never read: those articles sat inside the previous one
    rf"(?:[\s.-]+(?P<suf>(?:[A-ZÑ]\s+)?(?:{_SUF_WORDS})"
    r"(?:\s+(?:[IVXLC]+|\d+|[A-ZÑ])\b(?=\s*[.\-–—]))?|[A-ZÑ])\b)?"
    # ADR-092: the LGSMIME prints "Artículo 1" alone on its line, with no ".-"; a bare heading is
    # accepted only when nothing else is on the line (no loaded text outside transitorios has one)
    # ADR-096: Sinaloa's Constitution prints "Art. 1º El Estado ...": after the ordinal sign "º"
    # (not the degree sign "°", which Zacatecas' transitorios print the same way), a space and a
    # capital letter open the article's text; every loaded text parses as before (checked)
    # ADR-106: Guerrero (Constitution art. 13, electoral law art. 212) and Tlaxcala (Código
    # Financiero art. 218) print "Artículo 13 El ..." with no period: right after an Arabic number
    # (never an ordinal or degree sign), a space and a TRUE capital (case-sensitive) open the text
    r"(?:\s*[.\-–—]+\s*(?P<rest>.*)|(?<=º)\s+(?P<rest_o>[A-ZÁÉÍÓÚÑ].*)"
    # ... never a suffix word, never a word that is itself followed by ".-" (an unknown suffix),
    # and only sentence text of four words or more (a table cell "Artículo 1 Define" is not one)
    rf"|(?<=\d)\s+(?!(?:{_SUF_WORDS})\b)(?!\S+\s*[.\-–—])(?=(?:\S+\s+){{3}}\S)"
    r"(?P<rest_n>(?-i:[A-ZÁÉÍÓÚÑ][a-záéíóúñ]).*)"
    r"|\s*(?P<bare>))$",
    re.IGNORECASE,
)
_TRANS_HEAD = re.compile(r"^TRANSITORIOS?\s*:?\s*$", re.IGNORECASE)
# corpus expansion 2026-11-28: none of the texts loaded before it has such a line (checked), so the
# rule changes no existing chunk
_HISTORY = re.compile(
    r"^ART[IÍ]CULOS?\s+\d+[^.]{0,30}\.\s*-\s*Fue(?:ron)?\s+(?:reformad|derogad|adicionad)",
    re.IGNORECASE,
)
_TRANS_ITEM = re.compile(rf"^(?:Art[ií]culo\s+)?(?P<ord>{_ORD})\s*[.\-–—]+\s*(?P<rest>.*)$", re.I)
_FRACCION = re.compile(
    rf"^(?P<num>{_ROMAN})(?:[\s-]+(?P<suf>[Bb]is|[Tt]er|Qu[aá]ter|[A-ZÑ]))?\s*[.\-–—)]+\s*(?P<rest>.*)$"
)
# ADR-109: Docling marks an added fracción as a list item ("- XIV Bis. La falta de documentos ...",
# LFT art. 47; "- XXII Bis." CPEUM art. 123-A); the marker hid it, so its text was stored inside the
# fracción before it. A "- " or "• " is dropped only before a fracción's own shape, never before a
# letter suffix ("- I I. ." is fake bold in Nayarit's code, not "Fracción I I").
_LIST_MARK = re.compile(rf"^[-•]\s+(?={_ROMAN}(?:[\s-]+(?:[Bb]is|[Tt]er|Qu[aá]ter))?\s*[.\-–—)])")
_APARTADO = re.compile(r"^(?:Apartado\s+)?(?P<l>[A-Z])\s*[.)]\s+(?P<rest>\S.*)$")
_INCISO = re.compile(r"^(?P<l>[a-z])\)\s*(?P<rest>.*)$")
_NAV_TITLE = re.compile(r"^(?:[IÍ]NDICE|TABLA DE CONTENIDOS?|CONTENIDO)\s*$", re.IGNORECASE)
_NAV_LINE = re.compile(r"(?:\.{3,}|\s{2,})\s*\d+\s*$|\.{4,}")
# ADR-097: an article's index entry is short. An article whose text holds a form's blank ("el señor
# ....................", the holographic-will article of several civil codes) is longer than any
# entry and stays an article. A heading keeps the old rule (Sonora's index has long CAPÍTULO
# entries).
_NAV_ENTRY_MAX = 300
# "(Se deroga)", "Artículo 611.- Se deroga.", "I. Se deroga." — derogation as the node's own text,
# never a sentence that merely mentions it ("la ley que se deroga ...").
# ADR-109: a repeal followed by its own publication note ("VIII.- DEROGADA. P.O. 25 DE MARZO DE
# 2000.", Colima) is still the line's repeal.
_DEROGA = re.compile(
    r"(?:^|[.\-–—)(]\s*)(?:se\s+deroga|derogad[oa])\s*\)?\.?"
    r"(?:\s*\(?(?:P\.\s?O\.|D\.\s?O\.(?:\s?F\.)?|DOF|G\.\s?O\.)[^()]{0,60}\)?\.?)?\s*$",
    re.IGNORECASE,
)
# State codes (CC de Nuevo León) put the annotation on the same line, before the marker.
# ADR-106: Nuevo León also prints "(SE SUSPENDE LA VIGENCIA, P.O. 8 DE JULIO DE 1944) Art. 2372.-"
# and "(DEROGADA LA SUSPENSIÓN DE LA VIGENCIA, P.O. 5 DE ENERO DE 1983) Art. 2373.-": both are notes
# before the heading. Repealing a suspension puts the article back in force, so that note never
# repeals it; a suspension with no later note lifting it means the article is not in force.
_LEAD_NOTE = re.compile(
    r"^\((?:REFORMAD|ADICIONAD|DEROGAD|F\. DE E|SE SUSPENDE)[^)]*\)\s*", re.IGNORECASE
)
_LEAD_DEROGADO = re.compile(r"^\((?:DEROGAD(?![AO]\s+LA\s+SUSPENSI)|SE SUSPENDE)", re.IGNORECASE)
# Pure annotation lines the diputados PDFs print under a node: "Título recorrido DOF ...",
# "Párrafo reformado DOF ...". They belong to the previous node and never open structure.
_NOTE_LINE = re.compile(
    r"^(?:Art[ií]culos?|Fracci[oó]n(?:es)?|P[aá]rrafos?|T[ií]tulos?|Cap[ií]tulos?|Secci[oó]n(?:es)?"
    r"|Libros?|Incisos?|Apartados?)\s+(?:reformad|adicionad|derogad|recorrid|modificad)[oa]s?\b.*\bDOF\b",
    re.IGNORECASE,
)
# ADR-049: a heading's name on its own line ("CAPITULO IV" / "Rescisión de las relaciones de
# trabajo"): a short line that is not structure, an annotation, a sentence or an index line
_HEADING_NAME_MAX = 150


def _is_heading_name(line: str) -> bool:
    if not line or len(line) > _HEADING_NAME_MAX or not line[0].isupper():
        return False
    if line[-1] in ".;:," or re.search(r"\bDOF\b", line):
        return False
    return not any(
        rx.match(line)
        for rx in (_HEADING, _TRANS_HEAD, _ARTICLE, _FRACCION, _INCISO, _APARTADO, _NOTE_LINE)
    ) and not _NAV_LINE.search(line)


# ADR-052: a reform decree's heading inside the transitorios ("DECRETO por el que se reforman ..."
# / "Publicado en el Diario Oficial de la Federación el 23 de abril de 2021") opens THAT decree:
# its lines become a hidden unit of their own (navigation: stored, never searched) right before the
# decree's first unit, never part of the previous decree's last one, and every unit after it
# carries the decree's publication date in its label (breadcrumb, citation).
_DECREE_HEAD = re.compile(r"^DECRETO\s")
_DECREE_TITLE_LINES = 4  # a decree title wrapped over a few lines, before its "Publicado" line
_PUBLISHED = re.compile(
    r"^Publicad[oa] en el Diario Oficial de la Federaci[oó]n,?\s+(?:el\s+)?(?:d[ií]a\s+)?"
    r"(?P<d>\d{1,2})(?:o|º|°)?\s+de\s+(?P<m>[a-záéíóú]+)\s+del?\s+(?P<y>\d{4})",
    re.IGNORECASE,
)
_MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip


def _decree_date(m: re.Match[str]) -> str | None:
    month = _MONTHS.get(m["m"].lower())
    return f"{int(m['d']):02d}-{month:02d}-{m['y']}" if month else None


_REFORM = re.compile(r"\((?:Reformad[oa]|Adicionad[oa]|Derogad[oa]|F\. de E\.)[^)]*\)", re.I)


def normalize_text(raw: str) -> str:
    """NFC, LF newlines, no form feeds / trailing spaces, <= 1 consecutive blank line."""
    t = unicodedata.normalize("NFC", raw).replace("\r\n", "\n").replace("\r", "\n")
    t = t.replace("\f", "\n").replace(" ", " ")
    t = "\n".join(line.rstrip() for line in t.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", t).strip("\n")


def _ident(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]", "", s)


class _Open:
    """Mutable builder state; frozen into `Node` at the end."""

    def __init__(self, ntype: NodeType, label: str, token: str, prefix: str, start: int) -> None:
        self.ntype, self.label, self.token, self.prefix = ntype, label, token, prefix
        self.start, self.end, self.own_end = start, start, start
        self.parent: _Open | None = None
        self.children: list[_Open] = []
        self.current = True
        self.nav = False
        self.flagged = False
        self.implicit = False  # loose-text parrafo opened by the parser, not by a marker
        self.rank: float = _RANK.get(ntype, 99)
        self.has_text = False  # live text of its own beyond the heading label
        self.notes: list[str] = []
        self.path = ""

    def touch(self, end: int, own: bool) -> None:
        node: _Open | None = self
        while node is not None:
            node.end = max(node.end, end)
            node = node.parent
        if own and not self.children:
            self.own_end = max(self.own_end, end)


def parse(src: str) -> list[Node]:
    """Parse NORMALIZED text (see `normalize_text`). Returns nodes in document order."""
    roots: list[_Open] = []
    stack: list[_Open] = []
    in_trans = False
    n_trans = 0
    decree: str | None = None  # ADR-052: publication date of the decree being read (DD-MM-YYYY)
    pending: int | None = None  # start of a decree heading not yet given to its first unit
    held = pending_at = replay_until = pending_end = n_decree = 0
    held_pub = pending_blank = False
    nav: _Open | None = None
    hist: _Open | None = None  # a code's printed reform history (see _HISTORY)
    pos = 0
    lines = src.split("\n")
    i = 0
    blank_before = True

    def add(node: _Open, rank: float) -> _Open:
        nonlocal stack
        while stack and stack[-1].rank >= rank:
            stack.pop()
        node.rank = rank
        node.parent = stack[-1] if stack else None
        (node.parent.children if node.parent else roots).append(node)
        stack.append(node)
        node.touch(node.end, own=True)
        return node

    def next_marker_restarts_list(idx: int) -> bool:
        """True when the next non-blank line is fracción "I." (numbering starts over)."""
        for nxt in lines[idx:]:
            if nxt.strip():
                lead_n = _LEAD_NOTE.match(nxt.strip())
                head = nxt.strip()[lead_n.end() :] if lead_n else nxt.strip()
                nm = _FRACCION.match(_LIST_MARK.sub("", head, count=1))
                return bool(nm and nm["num"] == "I" and not nm["suf"])
        return False

    def open_list_paragraph(start_at: int, end_at: int, text_here: bool) -> _Open:
        """Close the open list: a new `Párrafo n` of the enclosing article/apartado, rank just
        below fracciones so the restarted numbering nests under it (ids stay unique)."""
        base = next((x.rank for x in reversed(stack) if x.rank < 6), 5.0)
        sibling_parent = next((x for x in reversed(stack) if x.rank < 6), None)
        sibs = sibling_parent.children if sibling_parent else roots
        n_par = sum(1 for x in sibs if x.label.startswith("Párrafo")) + 1
        para = _Open("parrafo", f"Párrafo {n_par}", f"PARR{n_par}", "p", start_at)
        para.end = para.own_end = end_at
        add(para, base + 0.2)
        para.touch(end_at, own=True)
        para.has_text = text_here
        return para

    def body_target() -> _Open | None:
        """Where loose text goes; None => open an implicit `parrafo` under the headings."""
        if stack and stack[-1].ntype not in HEADING_TYPES:
            return stack[-1]
        return None

    while i < len(lines) or pending is not None:
        if pending is not None and i >= len(lines):  # text ended inside a decree heading
            replay_until = len(lines)
            i, pos, blank_before = pending_at, pending, pending_blank
            pending, held_pub = None, False
            continue
        line = lines[i]
        start = pos
        end = pos + len(line)
        pos = end + 1
        stripped = line.strip()
        i += 1
        if not stripped:
            blank_before = True
            continue
        was_blank = blank_before
        blank_before = False
        lead = _LEAD_NOTE.match(stripped)
        core = stripped[lead.end() :] if lead else stripped  # markers are matched on `core`
        core = _LIST_MARK.sub("", core, count=1)

        # --- navigation (índice / tabla de contenidos): one flagged node, never structure ------
        if _NAV_TITLE.match(stripped) or (nav is not None and _NAV_LINE.search(stripped)):
            if nav is None or _NAV_TITLE.match(stripped):
                nav = _Open("parrafo", "Índice", "NAV", "n", start)
                nav.nav = True
                stack = []
                roots.append(nav)
            nav.touch(end, own=True)
            continue
        if _NAV_LINE.search(stripped) and (
            _HEADING.match(core) or (_ARTICLE.match(core) and len(stripped) <= _NAV_ENTRY_MAX)
        ):
            if nav is None:
                nav = _Open("parrafo", "Índice", "NAV", "n", start)
                nav.nav = True
                stack = []
                roots.append(nav)
            nav.touch(end, own=True)
            continue
        nav = None

        # --- a code's printed reform history: Baja California's Civil Code ends with one line per
        # touched article ("ARTÍCULO 498.- Fue reformado por Decreto No. 208, publicado en el
        # Periódico Oficial ..."), ~590 of them. Publication data, not law, and read as articles
        # they would duplicate the real ones: one hidden unit (stored, never searched, like an
        # índice) that keeps the lines that follow until the next heading or real article.
        structure = _HEADING.match(core) or _TRANS_HEAD.match(core) or _ARTICLE.match(core)
        if _HISTORY.match(core) or (hist is not None and not structure):
            if hist is None:
                hist = _Open("parrafo", "Historial de reformas", "HIST", "n", start)
                hist.nav = True
                stack = []
                roots.append(hist)
            hist.touch(end, own=True)
            continue
        hist = None

        pub = _PUBLISHED.match(stripped)
        if pub and not in_trans and decree is None:
            decree = _decree_date(pub)  # the law's own publication: its original transitorios
        holding = i - 1 >= replay_until  # a released block is re-read normally, never held twice
        if holding and in_trans and (_DECREE_HEAD.match(stripped) or pub):
            # the heading block: "DECRETO ...", its title lines, "Publicado en el DOF el ..."
            if pub:
                decree = _decree_date(pub) or decree
                held_pub = True
            if pending is None:
                pending, held = start, 0
                pending_at, pending_blank = i - 1, was_blank
            pending_end = end
            continue
        if pending is not None:
            title_line = not held_pub and held < _DECREE_TITLE_LINES
            marker = bool(
                _TRANS_HEAD.match(core) or _TRANS_ITEM.match(core) or _HEADING.match(core)
            )
            if title_line and not marker:
                held += 1
                pending_end = end
                continue
            if not _TRANS_ITEM.match(core):
                # not followed by a unit of its own (a TRANSITORIOS heading has no text of its
                # own either): re-read the block as before, so it stays
                # where it always was and the structure (every cite_id) is unchanged
                replay_until = i - 1
                i, pos, blank_before = pending_at, pending, pending_blank
                pending, held_pub = None, False
                continue

        if stack and _NOTE_LINE.match(core):
            stack[-1].touch(end, own=True)
            stack[-1].notes.append(core)
            continue

        m = _HEADING.match(core)
        if m:
            kind = m["kind"].lower().replace("í", "i").replace("ó", "o")
            ntype: NodeType = kind  # type: ignore[assignment]
            label = stripped
            # title on the next line: non-blank, no lowercase letters, not itself structure
            if i < len(lines):
                nxt = lines[i].strip()
                if (
                    nxt
                    and nxt == nxt.upper()
                    and not _HEADING.match(nxt)
                    and not _TRANS_HEAD.match(nxt)
                ):
                    label = f"{stripped} {nxt}"
                    pos += len(lines[i]) + 1
                    end = pos - 1
                    i += 1
                    # ADR-049: the all-caps name may run onto up to two more lines (CC NL)
                    for _ in range(2):
                        cont = lines[i].strip() if i < len(lines) else ""
                        if not (cont and cont == cont.upper() and _is_heading_name(cont)):
                            break
                        label = f"{label} {cont}"
                        pos += len(lines[i]) + 1
                        end = pos - 1
                        i += 1
                elif core.strip() == m.group(0).strip():
                    # ADR-049: a bare heading ("CAPITULO IV") named by the next non-blank line, up
                    # to two blank lines below ("Rescisión de las relaciones de trabajo")
                    j = i
                    while j < len(lines) and j - i < 2 and not lines[j].strip():
                        j += 1
                    if j < len(lines) and _is_heading_name(lines[j].strip()):
                        name = [lines[j].strip()]
                        # an all-caps name may continue ("DE LAS OBLIGACIONES DEL MANDATARIO CON"
                        # / "RESPECTO AL MANDANTE"), one blank line allowed between the parts
                        while name[0] == name[0].upper() and len(name) < 3:
                            k = j + 1
                            if k < len(lines) and not lines[k].strip():
                                k += 1
                            cont = lines[k].strip() if k < len(lines) else ""
                            if not (cont and cont == cont.upper() and _is_heading_name(cont)):
                                break
                            name.append(cont)
                            j = k
                        label = f"{stripped} {' '.join(name)}"
                        for k in range(i, j + 1):
                            pos += len(lines[k]) + 1
                        end = pos - 1
                        i = j + 1
            node = _Open(
                ntype, label, f"{ntype[0].upper()}{_ident(m['id']).upper()}", ntype[0], start
            )
            node.end = node.own_end = end
            in_trans = False
            add(node, _RANK[ntype])
            node.touch(end, own=True)
            continue

        if _TRANS_HEAD.match(core):
            n_trans += 1
            in_trans = True
            node = _Open("seccion", "TRANSITORIOS", f"TRANS{n_trans}", "s", start)
            node.end = node.own_end = end
            add(node, _RANK["seccion"] - 3)  # closes everything: a decree's transitorios end it
            node.touch(end, own=True)
            continue

        m = _TRANS_ITEM.match(core) if in_trans else None
        if m:
            ordw = _ident(m["ord"]).upper()
            label = f"Artículo {m['ord'].title()} transitorio"
            if decree:
                label = f"{label}, decreto DOF {decree}"
            if pending is not None:
                # ADR-052 (amended): the heading is publication data, not law. It is kept as its
                # own unit, flagged as navigation (stored, never searched), so no fragment opens
                # with a decree's title and the date travels in the labels instead.
                n_decree += 1
                head = _Open("parrafo", f"Decreto DOF {decree}" if decree else "Decreto",
                             f"DECRETO{n_decree}", "dc", pending)  # fmt: skip
                head.nav = True
                head.end = head.own_end = pending_end
                add(head, _RANK["transitorio"])
                head.touch(pending_end, own=True)
                pending, held_pub = None, False
            node = _Open("transitorio", label, ordw, "tr", start)
            node.end = node.own_end = end
            add(node, _RANK["transitorio"])
            node.touch(end, own=True)
            node.has_text = _live(m["rest"])
            _flags(node, stripped, rest=m["rest"])
            continue

        m = _ARTICLE.match(core) if not in_trans else None
        if m:
            suf = _suffix(m["suf"] or "")
            label = f"Artículo {m['num']}" + (f" {suf}" if suf else "")
            # "2.345" -> ART2P345, as US "1102.5"; "449-1" -> ART449H1, as US "12-1-11" (ADR-096)
            num = m["num"].replace(".", "P").replace("-", "H")
            node = _Open("articulo", label, f"ART{num}{_ident(suf).upper()}", "a", start)
            node.end = node.own_end = end
            add(node, _RANK["articulo"])
            node.touch(end, own=True)
            node.has_text = _live(m["rest"] or m["rest_o"] or m["rest_n"] or "")
            _flags(node, stripped, rest=m["rest"] or m["rest_o"] or m["rest_n"] or "")
            continue

        top = stack[-1] if stack else None
        m = _APARTADO.match(core)
        if m and top is not None and any(x.ntype == "articulo" for x in stack):
            letter = m["l"]
            open_ap = next(
                (x for x in reversed(stack) if x.ntype == "parrafo" and not x.implicit), None
            )
            first = open_ap is None and letter == "A"
            sibling = open_ap is not None and letter == _next_letter(open_ap.label[-1])
            if first or sibling:
                if open_ap is not None:
                    rank = open_ap.rank
                elif any(x.ntype == "fraccion" for x in stack):
                    rank = _APARTADO_IN_FRACCION_RANK
                else:
                    rank = _APARTADO_RANK
                node = _Open("parrafo", f"Apartado {letter}", f"APARTADO{letter}", "ap", start)
                node.end = node.own_end = end
                add(node, rank)
                node.touch(end, own=True)
                node.has_text = _live(m["rest"])
                _flags(node, stripped, rest=m["rest"])
                continue

        m = _FRACCION.match(core)
        if m and top is not None and any(s.ntype in ("articulo", "transitorio") for s in stack):
            if m["num"] == "I" and not m["suf"] and any(x.ntype == "fraccion" for x in stack):
                open_list_paragraph(start, start, False)
            fsuf = _suffix(m["suf"] or "")
            node = _Open(
                "fraccion",
                f"Fracción {m['num']}" + (f" {fsuf}" if fsuf else ""),
                f"FRAC{m['num']}{_ident(fsuf).upper()}",
                "f",
                start,
            )
            node.end = node.own_end = end
            add(node, _RANK["fraccion"])
            node.touch(end, own=True)
            node.has_text = _live(m["rest"])
            _flags(node, stripped, rest=m["rest"])
            continue

        m = _INCISO.match(core)
        if m and top is not None and top.ntype in ("fraccion", "inciso", "articulo"):
            node = _Open("inciso", f"inciso {m['l']})", f"INC{m['l'].upper()}", "i", start)
            node.end = node.own_end = end
            add(node, _RANK["inciso"])
            node.touch(end, own=True)
            node.has_text = _live(m["rest"])
            _flags(node, stripped, rest=m["rest"])
            continue

        # --- loose body text -----------------------------------------------------------------
        if (
            any(x.ntype == "fraccion" for x in stack)
            and stack[-1].ntype in ("fraccion", "inciso")
            and next_marker_restarts_list(i)
        ):
            para = open_list_paragraph(start, end, _live(stripped))
            _flags(para, stripped)
            continue
        target = body_target()
        if target is None:
            parent = stack[-1] if stack else None
            siblings = parent.children if parent else roots
            n = sum(1 for s in siblings if s.ntype == "parrafo" and not s.nav) + 1
            para = _Open("parrafo", f"Párrafo {n}", f"PARR{n}", "p", start)
            para.implicit = True
            para.flagged = parent is None  # text before any structure: flag, do not guess
            para.parent = parent
            siblings.append(para)
            para.end = para.own_end = end
            para.touch(end, own=True)
            stack.append(para)
            target = para
            _flags(para, stripped)
        elif target.ntype == "parrafo" and target.implicit and was_blank:
            # a new blank-separated block under headings is a new parrafo
            stack.pop()
            parent = stack[-1] if stack else None
            siblings = parent.children if parent else roots
            n = sum(1 for s in siblings if s.ntype == "parrafo" and not s.nav) + 1
            para = _Open("parrafo", f"Párrafo {n}", f"PARR{n}", "p", start)
            para.implicit = True
            para.parent = parent
            siblings.append(para)
            para.end = para.own_end = end
            para.touch(end, own=True)
            stack.append(para)
            _flags(para, stripped)
        else:
            # ADR-102: a derogation line repeals the node only while the node has no text of its
            # own yet ("Artículo 611.-" / "Se deroga."). After its text, a line such as "Párrafo
            # tercero. Se deroga." or "(DEROGADO ÚLTIMO PÁRRAFO ...)" repeals a part of it, and
            # the node stays in force.
            own = not target.has_text
            tail = _REFORM.sub("", stripped).strip()  # "(ADICIONADO, P.O. ...) En cualquiera ..."
            if (
                not target.current
                and target.ntype in ("fraccion", "inciso")
                and _live(tail)
                and not _DEROGA.search(tail)
                and not _LEAD_DEROGADO.match(tail)
                and not _TAIL_NOTE.match(tail)
                and not _NOTE_LINE.match(tail)
            ):
                # ADR-109: live text after a repealed LAST item ("III. Derogada." then "Obra
                # dolosamente el que ...") closes the article; hiding the item would hide that law.
                target.current = True
            target.touch(end, own=True)
            target.has_text = target.has_text or _live(stripped)
            _flags(target, stripped, derogation=own)

    out: list[Node] = []
    _freeze(roots, None, "d", out)
    return out


_WORD_SUFFIX = {
    "bis", "ter", "quáter", "quater", "quintus", "quinquies", "sexies", "sextus", "septies",
    "septimus", "octies", "octavus", "nonies", "decies", "undecies", "duodecies",
}  # fmt: skip
# ADR-106: misprints read as the suffix they stand for: Colima's "BlS" (an "l" for the "i"),
# Aguascalientes' "Cuarter", the State of Mexico's accented "Quinquiés"
_MISPRINT = {"bls": "Bis", "cuarter": "Quáter", "quinquiés": "Quinquies"}


def _suffix(raw: str) -> str:
    """Closed-list words are title-cased, letters upper-cased: "F bis" -> "F Bis"."""
    return " ".join(
        _MISPRINT.get(w.lower()) or (w.title() if w.lower() in _WORD_SUFFIX else w.upper())
        for w in raw.split()
    )


def _next_letter(letter: str) -> str:
    return chr(ord(letter) + 1)


# ADR-109: a reform or publication note under a repealed item ("Nota: Se reformó mediante decreto
# 50 ...", "REFORMADO POR DEC. 110 P.O. 50 ...", "(REFORMADO, G.O. ...)", "Fracción reformada DOF
# ...") is not the article's closing text and never puts the item back in force.
_TAIL_NOTE = re.compile(
    r"^\(?\s*(?:nota\b|reformad|adicionad|derogad|modificad|recorrid|f\.\s?de\s?e|fe de erratas"
    r"|(?:fracci[oó]n|inciso|p[aá]rrafo|art[ií]culo)\s+(?:reformad|adicionad|derogad)"
    r"|p\.\s?o\.|d\.\s?o\.|g\.\s?o\.|dof\b|publicad|[uú]ltima\s+reforma|https?://)",
    re.IGNORECASE,
)


def _live(text: str) -> bool:
    """True when `text` is real content, i.e. not empty and not just a derogation marker."""
    t = text.strip()
    if _LEAD_DEROGADO.match(t):  # ADR-102: "(DEROGADO, G.O. 25 DE MAYO DE 2000)" is a note
        return False
    return (bool(t) and not _DEROGA.search(t)) or (bool(t) and len(t.split()) > 3)


def _flags(node: _Open, line: str, *, derogation: bool = True, rest: str | None = None) -> None:
    """`line` is the whole line; `rest` the text after a marker that opens the node. A
    derogation note that IS the node's own text ("ARTICULO 152.- (DEROGADO, G.O. 25 DE MAYO DE
    2000)", "VIII. (DEROGADA, ...)") repeals it."""
    if derogation and (
        _LEAD_DEROGADO.match(line)
        or _DEROGA.search(line)
        or (rest is not None and _LEAD_DEROGADO.match(rest.strip()))
    ):
        node.current = False
    node.notes.extend(m.group(0) for m in _REFORM.finditer(line))


def _settle_vigencia(n: _Open) -> bool:
    """A node whose children are ALL derogated/repealed is itself not in force."""
    kids = [_settle_vigencia(c) for c in n.children]
    if kids and not any(kids) and not n.has_text:
        n.current = False
    return n.current


def _freeze(nodes: list[_Open], parent: str | None, base: str, out: list[Node]) -> None:
    if parent is None:
        for r in nodes:
            _settle_vigencia(r)
    seen: dict[str, int] = {}
    for ordinal, n in enumerate(nodes):
        key = _ident(n.token).lower()
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            key = f"{key}_{seen[key]}"
        n.path = f"{base}.{key}"
        # own text ends where the first child begins (children carry the rest)
        own_end = n.children[0].start if n.children else n.end
        out.append(
            Node(
                path=n.path,
                parent=parent,
                node_type=n.ntype,
                label=n.label,
                token=n.token,
                ordinal=ordinal,
                start=n.start,
                end=n.end,
                own_end=own_end,
                is_current=n.current,
                is_navigation=n.nav,
                flagged=n.flagged,
                reform_notes=tuple(n.notes),
            )
        )
        _freeze(n.children, n.path, n.path, out)
