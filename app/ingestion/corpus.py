"""The demo corpus registry (WS2.T07): which file is which law, under which jurisdiction.

The jurisdiction is looked up in the closed catalog by (country, level, state, municipality), never
from free text. `source_url` is the closed registry of official downloads the reform watcher may
fetch
(ADR-017); nothing else on the network is ever contacted. `file` paths are relative to data/corpus
(gitignored; see MANIFEST.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CorpusDoc:
    key: str
    folder: Literal["text", "raw"]
    country: Literal["MX", "US"]
    scope: str  # cite_id scope segment: FED, NL, MTY, CA
    code: str  # cite_id code segment
    language: Literal["es", "en"]
    doc_type: str  # documents.doc_type
    title: str
    jurisdiction: tuple[
        str, str, str | None, str | None
    ]  # country, level, state_code, municipality
    legal_domain: tuple[str, ...]
    grammar: Literal["mx", "us"] = "mx"
    version_label: str = "2026.11"
    # ADR-017: the official URL the reform watcher checks (closed list, https only). None: the
    # source has no stable official download; a new version is brought to data/corpus/inbox/.
    source_url: str | None = None
    # How `source_url` is read (ADR-026): `file` = the URL IS the law (PDF/text); `leginfo` = the
    # URL is California's official bulk-download directory and the code is extracted from its
    # newest yearly archive by HTTP range requests (`app/ingestion/leginfo.py`).
    fetch: Literal["file", "leginfo"] = "file"
    # ADR-026: approved by an operator from an official index (`corpus_sources`), not in this file.
    # Such a source has no seed: the watcher ingests its first version.
    approved: bool = False
    # No fixed official file to watch (plain http only, a zip of HTML, or one page per chapter or
    # section): new versions come only through data/corpus/inbox/. Declared, so the canary reports
    # it as such instead of treating a missing URL as a problem (a lost URL still is one).
    inbox_only: bool = False
    # ADR-066: a source that publishes every reform under a NEW file name. The watcher reads this
    # official page (same rules: https, robots.txt, one request) and follows the https link that
    # matches `listing_pattern` with the highest numeric group `order`; `source_url` is the file
    # found last time (the seed) and is never fetched in its place when the page has no match.
    listing_url: str | None = None
    listing_pattern: str | None = None
    # ADR-069: fields a browser posts back to `listing_url` to show the list (an ASP.NET selector);
    # the page's own hidden fields are added by `listing.read_listing`. None: a plain GET.
    listing_form: tuple[tuple[str, str], ...] | None = None

    @property
    def filename(self) -> str:
        return f"{self.key}.txt"


_DIP = "https://www.diputados.gob.mx/LeyesBiblio/pdf/"
# ADR-026 (2026-11-17): the three state/municipal URLs return byte-for-byte the files in
# data/corpus/SHA256SUMS; robots.txt of both hosts allows these paths (a person reviews the terms).
_HCNL = "https://www.hcnl.gob.mx/trabajo_legislativo/leyes/pdf/"
_MTY = "https://www.monterrey.gob.mx/pdf/reglamentos/1/"
LEGINFO = "https://downloads.leginfo.legislature.ca.gov/"

CORPUS: tuple[CorpusDoc, ...] = (
    CorpusDoc("LFT", "text", "MX", "FED", "LFT", "es", "ley", "Ley Federal del Trabajo",
              ("MX", "federal", None, None), ("labor",), source_url=_DIP + "LFT.pdf"),
    CorpusDoc("CPEUM", "text", "MX", "FED", "CPEUM", "es", "ley",
              "Constitución Política de los Estados Unidos Mexicanos",
              ("MX", "federal", None, None), ("constitutional",), source_url=_DIP + "CPEUM.pdf"),
    CorpusDoc("CCF", "text", "MX", "FED", "CCF", "es", "codigo", "Código Civil Federal",
              ("MX", "federal", None, None), ("civil",), source_url=_DIP + "CCF.pdf"),
    CorpusDoc("CPF", "text", "MX", "FED", "CPF", "es", "codigo", "Código Penal Federal",
              ("MX", "federal", None, None), ("criminal",), source_url=_DIP + "CPF.pdf"),
    CorpusDoc("CC_NL", "text", "MX", "NL", "CCNL", "es", "codigo",
              "Código Civil para el Estado de Nuevo León",
              ("MX", "state", "NL", None), ("civil",),
              source_url=_HCNL + "CODIGO%20CIVIL%20PARA%20EL%20ESTADO%20DE%20NUEVO%20LEON.pdf"),
    CorpusDoc("REG_ADMIN_MTY", "text", "MX", "MTY", "RAPMTY", "es", "reglamento",
              "Reglamento de la Administración Pública Municipal de Monterrey",
              ("MX", "municipal", "NL", "Monterrey"), ("administrative",),
              source_url=_MTY + "Reglamento%20de%20la%20Administracion%20Publica%20Municipal"
                                "%20de%20Monterrey.pdf"),
    CorpusDoc("REG_JUSTICIA_CIVICA_MTY", "text", "MX", "MTY", "RJCMTY", "es", "reglamento",
              "Reglamento de Justicia Cívica del Municipio de Monterrey",
              ("MX", "municipal", "NL", "Monterrey"), ("administrative", "criminal"),
              source_url=_MTY + "Reglamento_de_Justicia_Civica_Municipal_de_Monterrey"
                                "_Nuevo_Leon.pdf"),
    CorpusDoc("CA_LABOR_CODE", "raw", "US", "CA", "LAB", "en", "statute", "California Labor Code",
              ("US", "state", "CA", None), ("labor",), grammar="us", version_label="2025",
              source_url=LEGINFO, fetch="leginfo"),
    # Corpus expansion 2026-11-28 (MANIFEST.md). BC, GTO and JAL: the official file that was read;
    # its name carries the reform date, so each is followed from its official listing (ADR-066,
    # ADR-069): a reform published under a new name is found there. The other four are inbox-only:
    # Michoacán is
    # served over plain http only, Texas publishes a zip of HTML, Florida and Arizona one page per
    # chapter or section. A new version of any of them is brought to data/corpus/inbox/ (ADR-017 f).
    CorpusDoc("CC_BC", "text", "MX", "BC", "CCBC", "es", "codigo",
              "Código Civil para el Estado de Baja California",
              ("MX", "state", "BC", None), ("civil",),
              source_url="https://www.congresobc.gob.mx/Documentos/ProcesoParlamentario/Leyes/"
                         "TOMO_III/20261113_CODCIVIL.PDF",
              # ADR-069: the laws page lists the codes after its selector picks "CÓDIGOS VIGENTES"
              listing_url="https://www.congresobc.gob.mx/TrabajoLegislativo/Leyes",
              listing_form=(("__EVENTTARGET", "ctl00$MainContent$ddl_legislatura"),
                            ("ctl00$MainContent$ddl_legislatura", "2")),
              listing_pattern=r"^https://www\.congresobc\.gob\.mx/Documentos/ProcesoParlamentario/"
                              r"Leyes/TOMO_[IVX]+/(?P<order>\d{8})_CODCIVIL\.PDF$"),
    CorpusDoc("CC_MICH", "text", "MX", "MICH", "CCMICH", "es", "codigo",
              "Código Civil para el Estado de Michoacán de Ocampo",
              ("MX", "state", "MICH", None), ("civil",), version_label="2022.09", inbox_only=True),
    CorpusDoc("CC_GTO", "text", "MX", "GTO", "CCGTO", "es", "codigo",
              "Código Civil para el Estado de Guanajuato",
              ("MX", "state", "GTO", None), ("civil",), version_label="2025.12",
              source_url="https://congreso-gto.s3.amazonaws.com/uploads/reforma/pdf/3689/"
                         "CCG_REF_18Diciembre2025_DL113.pdf",
              listing_url="https://www.congresogto.gob.mx/codigos/"
                          "codigo-civil-para-el-estado-de-guanajuato",
              listing_pattern=r"^https://congreso-gto\.s3\.amazonaws\.com/uploads/reforma/pdf/"
                              r"(?P<order>\d+)/CCG_REF[^/]*\.pdf$"),
    CorpusDoc("CC_JAL", "text", "MX", "JAL", "CCJAL", "es", "codigo",
              "Código Civil del Estado de Jalisco",
              ("MX", "state", "JAL", None), ("civil",), version_label="2024.06",
              source_url="https://congresoweb.congresojal.gob.mx/BibliotecaVirtual/legislacion/"
                         "C%C3%B3digos/Documentos_PDF-C%C3%B3digos/"
                         "C%C3%B3digo%20Civil%20del%20Estado%20de%20Jalisco-240626.pdf",
              # ADR-069: the codes section of the Biblioteca Virtual (ISO-8859-1, raw accents);
              # the suffix is the reform date as yymmdd; "(anterior)" never matches
              listing_url="https://congresoweb.congresojal.gob.mx/BibliotecaVirtual/busquedasleyes/"
                          "Listado'2.cfm",
              listing_pattern=r"/Documentos_PDF-C%C3%B3digos/C%C3%B3digo%20Civil%20del%20Estado"
                              r"%20de%20Jalisco-(?P<order>\d{6})\.pdf$"),
    CorpusDoc("TX_LABOR_CODE", "raw", "US", "TX", "LAB", "en", "statute",
              "Texas Labor Code, Title 2 (Protection of Laborers)",
              ("US", "state", "TX", None), ("labor",), grammar="us", version_label="2025",
              inbox_only=True),
    CorpusDoc("FL_LABOR", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, chapters 448, 450 and 760 (labor regulations, child labor, "
              "civil rights)",
              ("US", "state", "FL", None), ("labor",), grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("AZ_LABOR", "raw", "US", "AZ", "ARS", "en", "statute",
              "Arizona Revised Statutes, title 23, chapter 2, articles 7 to 8.1 (wages, "
              "minimum wage, earned paid sick time)",
              ("US", "state", "AZ", None), ("labor",), grammar="us", version_label="2026.11",
              inbox_only=True),
)  # fmt: skip
# The closed catalog of legal domains a source may be filed under: the domains of the corpus and of
# the personas' soft boost (0001_jurisdictions.PERSONAS), plus a few common ones of federal law.
LEGAL_DOMAINS: tuple[str, ...] = (
    "administrative", "civil", "constitutional", "corporate", "criminal", "electoral",
    "environmental", "family", "finance", "fiscal", "immigration", "labor", "procedural",
    "social_security",
)  # electoral, immigration: ADR-092  # fmt: skip
BY_KEY = {d.key: d for d in CORPUS}
