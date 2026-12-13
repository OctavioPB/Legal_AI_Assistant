# ruff: noqa: E501  (a table of citation patterns, one per line)
"""ADR-095: the names the citation grammar (app/corpus/verify.py) gives the laws loaded 2026-12-01.

Mexico: the constitution and codes of six more states and two regulations of Mérida, named with
their state ("Código Civil del Estado de Zacatecas", "Código Penal de Yucatán"); the State of
Mexico is only ever named with the word "Estado" (a bare "de México" also names the country).
United States: the federal Constitution, Code titles and rules, and the California, Texas and
Florida codes, in the forms lawyers cite them ("42 U.S.C. § 1983", "Fed. R. Civ. P. 56", "U.S.
Const. amend. XIV, § 1", "Cal. Penal Code § 187", "Tex. Code Crim. Proc. art. 38.22").
Patterns read FOLDED text (lower-case, no accents), like the rest of the grammar.
"""

from __future__ import annotations

import re

from app.ingestion.corpus import BY_KEY

# ---- Mexico -------------------------------------------------------------------------------------
_STATES = {
    "AGS": r"aguascalientes",
    "MEX": r"mexico",
    "QRO": r"queretaro(?:\s+de\s+arteaga)?",
    "BCS": r"baja\s+california\s+sur",
    "ZAC": r"zacatecas",
    "YUC": r"yucatan",
    # ADR-096
    "COAH": r"coahuila(?:\s+de\s+zaragoza)?",
    "SIN": r"sinaloa",
    "CHIS": r"chiapas",
    "SON": r"sonora",
    "TAMPS": r"tamaulipas",
    # ADR-097
    "DGO": r"durango",
    "COL": r"colima",
    "CAMP": r"campeche",
    "GRO": r"guerrero",
    "PUE": r"puebla",
    "QROO": r"quintana\s+roo",
    "VER": r"veracruz(?:\s+de\s+ignacio\s+de\s+la\s+llave)?",
    "SLP": r"san\s+luis\s+potosi",
    # ADR-098
    "TAB": r"tabasco",
    "HGO": r"hidalgo",
    "TLAX": r"tlaxcala",
    # ADR-100
    "NAY": r"nayarit",
    "MOR": r"morelos",
    # ADR-101: Mexico City's codes still carry "Distrito Federal" in their titles
    "CDMX": r"(?:la\s+)?(?:ciudad\s+de\s+mexico|distrito\s+federal|cdmx|d\.?\s?f\.?)",
    # ADR-110: the other branches of the first five states, and Chihuahua (their civil codes keep
    # their own names in verify.py and are not generated here: _NAMED_ELSEWHERE)
    "NL": r"nuevo\s+leon",
    "GTO": r"guanajuato",
    "JAL": r"jalisco",
    "BC": r"baja\s+california(?!\s+sur)",
    "MICH": r"michoacan(?:\s+de\s+ocampo)?",
    "CHIH": r"chihuahua",
    # ADR-121
    "OAX": r"oaxaca",
}
_NAMED_ELSEWHERE = frozenset({"CC_NL", "CC_BC", "CC_MICH", "CC_GTO", "CC_JAL"})
_KINDS = {
    "CONST": r"constitucion\s+politica",
    "CC": r"codigo\s+civil",
    "CFAM": r"(?:codigo\s+(?:familiar|de\s+familia|de\s+atencion\s+a\s+la\s+familia(?:\s+y\s+grupos"
    r"\s+vulnerables)?)|ley\s+para\s+(?:la\s+familia|el\s+desarrollo\s+familiar))",
    "CPF": r"codigo\s+(?:de\s+procedimientos\s+familiares|procesal\s+familiar)",
    "CP": r"codigo\s+penal",
    "CPC": r"codigo\s+(?:de\s+procedimientos\s+civiles|procesal\s+civil)",
    "CF": r"codigo\s+(?:fiscal|financiero)",
    # ADR-121: Oaxaca's municipal fiscal code (a state law; "codigo fiscal" alone never matches it)
    "CFM": r"codigo\s+fiscal\s+municipal",
    "CE": r"(?:codigo\s+electoral|ley\s+electoral(?:\s+y\s+de\s+partidos\s+politicos)?|(?:ley|codigo)\s+(?:numero\s+\d+\s+)?de\s+instituciones"
    r"\s+y\s+(?:procedimientos|procesos)\s+electorales)",
    "CPA": r"(?:(?:codigo|ley(?:\s+estatal)?)\s+de(?:l)?\s+(?:actos\s+y\s+)?procedimientos?\s+(?:contencioso\s+)?administrativos?"
    r"|ley\s+de\s+justicia\s+(?:y\s+procedimientos\s+)?administrativ[ao]s?"
    r"|codigo\s+de\s+procedimientos?\s+(?:y\s+de|y|de)\s+justicia\s+administrativa"
    # ADR-110: Michoacán and Baja California
    r"|codigo\s+de\s+justicia\s+administrativa"
    # ADR-112: San Luis Potosí
    r"|codigo\s+procesal\s+administrativo"
    r"|ley\s+del\s+procedimiento\s+para\s+los\s+actos\s+de\s+la\s+administracion\s+publica)",
    "CETICA": r"codigo\s+de\s+etica\s+de\s+la\s+administracion\s+publica",
}
# ADR-096: the municipal regulations of Tijuana and León, named with their municipality
_MUN = r"(?:\s+(?:para\s+el|del)\s+municipio)?\s+de\s+"
_MUNICIPAL = {
    "BANDO_TIJ": r"bando\s+de\s+(?:la\s+)?policia\s+y\s+gobierno" + _MUN + r"tijuana",
    "REDIF_TIJ": r"reglamento\s+de\s+la\s+ley\s+de\s+edificaciones" + _MUN + r"tijuana",
    "RJUST_TIJ": r"reglamento\s+de\s+justicia" + _MUN + r"tijuana",
    "RPOL_LEON": r"reglamento\s+de\s+policia\s+y\s+vialidad" + _MUN + r"leon",
    "RJUST_LEON": r"reglamento\s+de\s+justicia\s+civica" + _MUN + r"leon",
    "CRDU_LEON": r"codigo\s+reglamentario\s+de\s+desarrollo\s+urbano" + _MUN + r"leon",
}
# "del Estado de", "para el Estado Libre y Soberano de", "del Estado y Municipios del Estado de"
_OF_STATE = (
    r"\s+(?:del|para\s+el)\s+estado(?:\s+libre\s+y\s+soberano)?"
    r"(?:\s+y\s+(?:los\s+|sus\s+)?municipios(?:\s+del\s+estado)?)?\s+de\s+"
)


def mx_state_laws() -> list[tuple[str, str, str]]:
    """(official_id, folded pattern, label) for every loaded KIND_STATE document."""
    out = []
    for key, d in BY_KEY.items():
        kind, _, st = key.partition("_")
        if st not in _STATES or kind not in _KINDS or key in _NAMED_ELSEWHERE:
            continue
        if st == "CDMX":  # "para el Distrito Federal", "de la Ciudad de México"
            connector = r"\s+(?:para\s+el|para|del|de)\s+"
        else:
            connector = _OF_STATE if st == "MEX" else rf"(?:{_OF_STATE}|\s+de\s+)"
        out.append((key, _KINDS[kind] + connector + _STATES[st] + r"\b", d.title))
    for key, rx in _MUNICIPAL.items():
        if key in BY_KEY:
            out.append((key, rx, BY_KEY[key].title))
    out.append(
        (
            "BANDO_MER",
            r"bando\s+de\s+policia\s+y\s+(?:buen\s+)?gobierno(?:\s+del\s+municipio)?\s+de\s+merida",
            BY_KEY["BANDO_MER"].title,
        )
    )
    out.append(
        (
            "RCONST_MER",
            r"reglamento\s+de\s+construcciones(?:\s+del\s+municipio)?\s+de\s+merida",
            BY_KEY["RCONST_MER"].title,
        )
    )
    return out


# ---- United States ------------------------------------------------------------------------------
_S = r"(?:§§?|sec(?:tion|s?\.)?|s\.)\s*"
_SUBS = r"(?P<subs>(?:\([a-z0-9]{1,4}\))*)"
_USC_SEC = r"(?P<sec>\d{1,5}[a-z]*(?:-\d+[a-z]*)?)"
_TX_SEC = r"(?P<sec>\d{1,3}[a-z]?\.\d{1,4}[a-z]?)"
_CA_SEC = r"(?P<sec>\d{1,6}(?:\.\d{1,3})?)"
_CAL = r"(?:cal(?:ifornia)?\.?\s*)"
_TEX = r"(?:tex(?:as)?\.?\s*)"


def _usc(title: str) -> str:
    return rf"\b{title}\s+u\.?\s?s\.?\s?c\.?(?:\s?a\.?)?\s*{_S}?{_USC_SEC}{_SUBS}"


def _const(prefix: str) -> str:
    return (
        rf"{prefix}\s*const(?:itution)?\.?\s*,?\s*(?:art(?:icle|\.)?\s*(?P<art>[ivx]+|\d+)\s*,?\s*"
        rf"{_S}(?P<asec>\d+[a-z]?)|amend(?:ment|\.)?\s*(?P<amend>[ivx]+)(?:\s*,?\s*{_S}"
        r"(?P<amsec>\d+))?)"
    )


def _const_of(state: str) -> str:
    """ADR-096: the provision named before its constitution ("article I, section 7 of the
    Washington Constitution")."""
    return (
        rf"art(?:icle|\.)?\s*(?P<art>[ivx]+|\d+)\s*,?\s*{_S}(?P<asec>\d+[a-z]?)\s*,?\s*"
        rf"of\s+the\s+{state}\s+(?:state\s+)?constitution"
    )


US_LAWS: list[tuple[str, str]] = [
    ("US_CONST", _const(r"u\.?\s?s\.?")),
    ("US_INA", _usc("8")),
    ("US_CRIMES", _usc("18")),
    ("US_IRC", r"(?:\b26\s+u\.?\s?s\.?\s?c\.?(?:\s?a\.?)?|\bi\.?r\.?c\.?|internal\s+revenue\s+code)"
     rf"\s*,?\s*{_S}?{_USC_SEC}{_SUBS}"),
    ("US_LABOR", _usc("29")),
    ("US_CIVRIGHTS", _usc("42")),
    ("US_ELECTIONS", _usc("52")),
    ("US_APA", _usc("5")),
    ("US_FRCP", r"fed(?:eral)?\.?\s*r(?:ules?)?\.?\s*(?:of\s+)?civ(?:il)?\.?\s*p(?:roc(?:edure)?)?\.?\s*"
     r"(?:rule\s*)?(?P<rule>\d{1,3}(?:\.\d)?)" + _SUBS),
    ("US_FRCRP", r"fed(?:eral)?\.?\s*r(?:ules?)?\.?\s*(?:of\s+)?crim(?:inal)?\.?\s*p(?:roc(?:edure)?)?\.?"
     r"\s*(?:rule\s*)?(?P<rule>\d{1,3}(?:\.\d)?)" + _SUBS),
    ("US_FRE", r"fed(?:eral)?\.?\s*r(?:ules?)?\.?\s*(?:of\s+)?evid(?:ence)?\.?\s*(?:rule\s*)?"
     r"(?P<rule>\d{3,4})" + _SUBS),
    ("CA_CONS", _const(r"cal(?:ifornia)?\.?")),
    ("CA_CCP", rf"{_CAL}(?:civ(?:il)?\.?\s*proc(?:edure)?\.?\s*code|code\s+(?:of\s+)?civ(?:il)?\.?\s*"
     rf"proc(?:edure)?\.?)\s*,?\s*{_S}{_CA_SEC}{_SUBS}"),
    ("CA_CIV", rf"{_CAL}civ(?:il)?\.?\s*code\s*,?\s*{_S}{_CA_SEC}{_SUBS}"),
    ("CA_FAM", rf"{_CAL}fam(?:ily)?\.?\s*code\s*,?\s*{_S}{_CA_SEC}{_SUBS}"),
    ("CA_PEN", rf"{_CAL}pen(?:al)?\.?\s*code\s*,?\s*{_S}{_CA_SEC}{_SUBS}"),
    ("CA_COM", rf"{_CAL}com(?:mercial|m)?\.?\s*code\s*,?\s*{_S}{_CA_SEC}{_SUBS}"),
    ("CA_ELEC", rf"{_CAL}elec(?:tions?)?\.?\s*code\s*,?\s*{_S}{_CA_SEC}{_SUBS}"),
    ("CA_RTC", rf"{_CAL}rev(?:enue)?\.?\s*(?:&|and)\s*tax(?:ation)?\.?\s*code\s*,?\s*{_S}{_CA_SEC}{_SUBS}"),
    ("CA_APA", rf"{_CAL}gov(?:ernment|t)?\.?\s*code\s*,?\s*{_S}{_CA_SEC}{_SUBS}"),
    ("TX_CONST", _const(r"tex(?:as)?\.?")),
    ("TX_CRIMPROC", rf"{_TEX}code\s+(?:of\s+)?crim(?:inal)?\.?\s*proc(?:edure)?\.?\s*(?:ann\.?\s*)?,?\s*"
     r"art(?:icle|\.)?\s*(?P<txart>\d{1,3}[a-z]?\.\d{1,4})" + _SUBS),
    ("TX_CRIMPROC", r"\bart(?:icle|\.)?\s*(?P<txart>\d{1,3}[a-z]?\.\d{1,4})\s+of\s+the\s+(?:texas\s+)?code\s+of\s+criminal\s+procedure"),
    ("TX_PENAL",rf"{_TEX}penal\s+code(?:\s+ann\.?)?\s*,?\s*{_S}{_TX_SEC}{_SUBS}"),
    ("TX_FAMILY", rf"{_TEX}fam(?:ily)?\.?\s*code(?:\s+ann\.?)?\s*,?\s*{_S}{_TX_SEC}{_SUBS}"),
    ("TX_CIVPRAC", rf"{_TEX}civ(?:il)?\.?\s*prac(?:tice)?\.?\s*(?:&|and)\s*rem(?:edies)?\.?\s*code"
     rf"(?:\s+ann\.?)?\s*,?\s*{_S}{_TX_SEC}{_SUBS}"),
    ("TX_BUSCOM", rf"{_TEX}bus(?:iness)?\.?\s*(?:&|and)\s*com(?:merce)?\.?\s*code(?:\s+ann\.?)?\s*,?\s*"
     rf"{_S}{_TX_SEC}{_SUBS}"),
    ("TX_ELECTION", rf"{_TEX}elec(?:tion)?\.?\s*code(?:\s+ann\.?)?\s*,?\s*{_S}{_TX_SEC}{_SUBS}"),
    ("TX_TAX", rf"{_TEX}tax\s+code(?:\s+ann\.?)?\s*,?\s*{_S}{_TX_SEC}{_SUBS}"),
    ("FL_CONST", _const(r"fla(?:\.|orida)?")),
    # ADR-096: Washington, Illinois and New Mexico. One numbering per state spans several loaded
    # documents (RCW title, ILCS chapter and act, NMSA chapter): the key below is a placeholder
    # that `state_doc` replaces with the document that holds the section.
    ("WA_CONST", _const(r"wash(?:ington)?\.?")),
    ("IL_CONST", _const(r"ill(?:inois)?\.?")),
    ("NM_CONST", _const(r"(?:n\.?\s?m\.?|new\s+mexico)")),
    # "article I, section 7 of the Washington Constitution"
    ("WA_CONST", _const_of(r"washington(?:\s+state)?")),
    ("IL_CONST", _const_of(r"illinois")),
    ("NM_CONST", _const_of(r"new\s+mexico")),
    ("WA_CRIMES", r"(?:\brcw|rev(?:ised)?\.?\s*code\s+(?:of\s+)?wash(?:ington)?\.?(?:\s+ann\.?)?)\s*"
     rf"(?:{_S})?(?P<sec>\d{{1,2}}[a-z]?\.\d{{2,3}}[a-z]?\.\d{{3,4}}[a-z]?){_SUBS}"),
    ("WA_CRIMES", rf"(?:{_S})?(?P<sec>\d{{1,2}}[a-z]?\.\d{{2,3}}[a-z]?\.\d{{3,4}}[a-z]?){_SUBS}\s*,?\s*"
     r"(?:of\s+the\s+)?(?:rcw\b|revised\s+code\s+of\s+washington)"),
    ("IL_CRIMES", r"\b(?P<ilch>\d{1,3})\s+ilcs\s+(?P<ilact>\d{1,4})\s*/\s*"
     r"(?P<sec>\d{1,4}[a-z]?(?:[.\-]\d{1,4}[a-z]?)*)" + _SUBS),
    ("NM_CRIMES", r"(?:\bnmsa(?:\s+1978)?|n\.?\s?m\.?\s*stat\.?(?:\s+ann\.?)?)\s*,?\s*"
     rf"(?:{_S})?(?P<sec>\d{{1,2}}[a-z]?-\d{{1,2}}[a-z]?-\d{{1,3}}(?:\.\d{{1,2}})?){_SUBS}"),
    ("NM_CRIMES", rf"(?:{_S})?(?P<sec>\d{{1,2}}[a-z]?-\d{{1,2}}[a-z]?-\d{{1,3}}(?:\.\d{{1,2}})?){_SUBS}"
     r"\s*,?\s*nmsa(?:\s+1978)?"),
]  # fmt: skip

# ADR-096: which loaded document holds a section of a numbering shared by several documents.
WA_TITLES: dict[str, tuple[str, ...]] = {
    "WA_CRIMES": ("9A",), "WA_CRIMPROC": ("10",), "WA_FAMILY": ("26",), "WA_CIVPROC": ("4",),
    "WA_COMMERCIAL": ("62A",), "WA_TAX": ("82",), "WA_ELECTIONS": ("29A",), "WA_APA": ("34",),
    "WA_LABOR": ("49",), "WA_PROPERTY": ("64",),
}  # fmt: skip
NM_CHAPTERS: dict[str, tuple[str, ...]] = {
    "NM_CRIMES": ("30",), "NM_CRIMPROC": ("31",), "NM_DOMESTIC": ("40",), "NM_LIMITATIONS": ("37",),
    "NM_HUMANRIGHTS": ("28",), "NM_EMPLOYMENT": ("50",), "NM_UCC": ("55",), "NM_ELECTIONS": ("1",),
    "NM_TAXATION": ("7",), "NM_PUBLICAFFAIRS": ("12",),
}  # fmt: skip
IL_ACTS: dict[tuple[int, int], str] = {
    (750, 5): "IL_MARRIAGE", (720, 5): "IL_CRIMES", (725, 5): "IL_CRIMPROC", (735, 5): "IL_CIVPROC",
    (810, 5): "IL_UCC", (35, 5): "IL_INCOMETAX", (10, 5): "IL_ELECTIONS", (5, 100): "IL_APA",
    (820, 105): "IL_MINWAGE", (820, 115): "IL_WAGEPAY", (775, 5): "IL_HUMANRIGHTS",
}  # fmt: skip


AZ_TITLES: dict[str, tuple[str, ...]] = {
    "AZ_CRIMES": ("13",), "AZ_FAMILY": ("25",), "AZ_CIVPROC": ("12",), "AZ_COMMERCIAL": ("47",),
    "AZ_TAX": ("42", "43"), "AZ_ELECTIONS": ("16",), "AZ_ADMIN": ("41",), "AZ_LABOR": ("23",),
}  # fmt: skip
AZ_IMMIGRATION_SECTIONS = frozenset({"11-1051", "13-1509", "23-211", "23-212"})


def state_doc(official_id: str, sec: str | None, groups: dict[str, str | None]) -> str | None:
    """The loaded document a Washington, Illinois or New Mexico section belongs to; None when the
    section's title, act or chapter is not loaded (the reference is then reported as such)."""
    if not sec:
        return None
    if official_id == "WA_CRIMES":
        title = sec.split(".")[0].upper()
        key = next((k for k, ts in WA_TITLES.items() if title in ts), None)
    elif official_id == "NM_CRIMES":
        chapter = sec.split("-")[0].upper()
        key = next((k for k, cs in NM_CHAPTERS.items() if chapter in cs), None)
    elif official_id == "AZ_LABOR":  # A.R.S. title-section: the title names the document
        if sec.split("(")[0] in AZ_IMMIGRATION_SECTIONS:
            key = "AZ_IMMIGRATION"
        else:
            title = sec.split("-")[0]
            key = next((k for k, ts in AZ_TITLES.items() if title in ts), None)
    elif official_id == "IL_CRIMES":
        try:
            key = IL_ACTS.get((int(groups.get("ilch") or 0), int(groups.get("ilact") or 0)))
        except ValueError:
            key = None
    else:
        return official_id
    return key if key in BY_KEY else None


# Florida Statutes are one numbering: the chapter decides which loaded document holds a section.
FL_CHAPTERS: dict[str, tuple[int, ...]] = {
    "FL_LABOR": (448, 450, 760),
    "FL_CIVIL": (83, 95, 689, 725, 726, 732, 733, 768),
    "FL_FAMILY": (61, 741, 742),
    "FL_CRIMINAL": (775, 776, 777, 782, 784, 787, 790, 794, 810, 812, 817, 893),
    "FL_CRIMPROC": (901, 903, 907, 918, 921, 924, 925),
    "FL_CIVPROC": (48, 57, 90),
    "FL_COMMERCIAL": (605, 607, 671, 672, 673, 679),
    "FL_TAX": (212, 213, 220),
    "FL_ELECTIONS": (97, 98, 99, 100, 101, 102, 103, 104, 106),
    "FL_ADMIN": (120,),
    "FL_IMMIGRATION": (908,),
}


def florida_doc(section: str) -> str | None:
    """The loaded Florida document whose chapter holds `section` ("61.075" -> FL_FAMILY)."""
    m = re.match(r"(\d+)\.", section)
    if not m:
        return None
    ch = int(m[1])
    return next((k for k, chs in FL_CHAPTERS.items() if ch in chs and k in BY_KEY), None)


_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def roman_to_int(s: str) -> int:
    total, prev = 0, 0
    for ch in reversed(s.lower()):
        v = _ROMAN.get(ch, 0)
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total


def us_unit(official_id: str, g: dict[str, str | None]) -> tuple[str, str] | None:
    """(cite token, display) of a non-section reference: a rule, a constitutional provision or a
    Texas article; None for an ordinary section (the caller's "§" path)."""
    if g.get("rule"):
        n = g["rule"] or ""
        return "RULE" + n.replace(".", "P"), f"Rule {n}"
    if g.get("txart"):
        n = (g["txart"] or "").upper()
        return "ART" + n.replace(".", "P"), f"art. {n}"
    if g.get("art"):
        art = (g["art"] or "").upper()
        if official_id == "TX_CONST" and not art.isdigit():
            art = str(roman_to_int(art))  # Texas numbers its articles: art. I -> Art. 1
        sec = (g["asec"] or "").upper()
        return f"ART{art}SEC{sec}", f"art. {art}, § {sec}"
    if g.get("amend"):
        am = (g["amend"] or "").upper()
        if g.get("amsec"):
            return f"AMEND{am}SEC{g['amsec']}", f"amend. {am}, § {g['amsec']}"
        return f"AMEND{am}", f"amend. {am}"
    return None


US_LABELS = {k: BY_KEY[k].title for k, _ in US_LAWS if k in BY_KEY}
