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
    # ADR-095 (2026-12-01): six more states and Merida, by branch: constitution, civil (and family),
    # criminal, civil procedure, fiscal, electoral and administrative procedure, from the official
    # congress sites only (MANIFEST.md). Baja California Sur (Word files), Yucatan (front matter
    # removed by scripts/prep_mx_state_text.py) and Merida (a new file name per reform) are
    # inbox-only. Mexico City is not loaded: the Consejeria's robots.txt disallows its files and the
    # Congress' host fails its TLS check (recorded, never evaded).
    CorpusDoc("CONST_AGS", "text", "MX", "AGS", "CONSTAGS", "es", "ley",
              "Constitución Política del Estado de Aguascalientes",
              ("MX", "state", "AGS", None), ("constitutional",), version_label="2026.09.07",
              source_url="https://congresoags.gob.mx/agenda_legislativa/leyes/descargarPdf/2492"),
    CorpusDoc("CC_AGS", "text", "MX", "AGS", "CCAGS", "es", "codigo",
              "Código Civil del Estado de Aguascalientes",
              ("MX", "state", "AGS", None), ("civil", "family"), version_label="2026.11.02",
              source_url="https://congresoags.gob.mx/agenda_legislativa/leyes/descargarPdf/474"),
    CorpusDoc("CP_AGS", "text", "MX", "AGS", "CPAGS", "es", "codigo",
              "Código Penal para el Estado de Aguascalientes",
              ("MX", "state", "AGS", None), ("criminal",), version_label="2026.10.12",
              source_url="https://congresoags.gob.mx/agenda_legislativa/leyes/descargarPdf/2481"),
    CorpusDoc("CPC_AGS", "text", "MX", "AGS", "CPCAGS", "es", "codigo",
              "Código de Procedimientos Civiles del Estado de Aguascalientes",
              ("MX", "state", "AGS", None), ("procedural", "civil"), version_label="2018.11.12",
              source_url="https://congresoags.gob.mx/agenda_legislativa/leyes/descargarPdf/162"),
    CorpusDoc("CF_AGS", "text", "MX", "AGS", "CFAGS", "es", "codigo",
              "Código Fiscal del Estado de Aguascalientes",
              ("MX", "state", "AGS", None), ("fiscal",), version_label="2025.12.26",
              source_url="https://congresoags.gob.mx/agenda_legislativa/leyes/descargarPdf/404"),
    CorpusDoc("CE_AGS", "text", "MX", "AGS", "CEAGS", "es", "codigo",
              "Código Electoral del Estado de Aguascalientes",
              ("MX", "state", "AGS", None), ("electoral",), version_label="2026.07.03",
              source_url="https://congresoags.gob.mx/agenda_legislativa/leyes/descargarPdf/410"),
    CorpusDoc("CONST_MEX", "text", "MX", "MEX", "CONSTMEX", "es", "ley",
              "Constitución Política del Estado Libre y Soberano de México",
              ("MX", "state", "MEX", None), ("constitutional",), version_label="2026.09.25",
              source_url="https://legislacion.edomex.gob.mx/sites/legislacion.edomex.gob.mx/files/"
                         "files/pdf/ley/vig/leyvig001.pdf"),
    CorpusDoc("CC_MEX", "text", "MX", "MEX", "CCMEX", "es", "codigo",
              "Código Civil del Estado de México",
              ("MX", "state", "MEX", None), ("civil", "family"), version_label="2026.11.09",
              source_url="https://legislacion.edomex.gob.mx/sites/legislacion.edomex.gob.mx/files/"
                         "files/pdf/cod/vig/codvig001.pdf"),
    CorpusDoc("CP_MEX", "text", "MX", "MEX", "CPMEX", "es", "codigo",
              "Código Penal del Estado de México",
              ("MX", "state", "MEX", None), ("criminal",), version_label="2026.11.24",
              source_url="https://legislacion.edomex.gob.mx/sites/legislacion.edomex.gob.mx/files/"
                         "files/pdf/cod/vig/codvig006.pdf"),
    CorpusDoc("CPC_MEX", "text", "MX", "MEX", "CPCMEX", "es", "codigo",
              "Código de Procedimientos Civiles del Estado de México",
              ("MX", "state", "MEX", None), ("procedural", "civil"), version_label="2021.05.14",
              source_url="https://legislacion.edomex.gob.mx/sites/legislacion.edomex.gob.mx/files/"
                         "files/pdf/cod/vig/codvig003.pdf"),
    CorpusDoc("CF_MEX", "text", "MX", "MEX", "CFMEX", "es", "codigo",
              "Código Financiero del Estado de México y Municipios",
              ("MX", "state", "MEX", None), ("fiscal",), version_label="2026.10.01",
              source_url="https://legislacion.edomex.gob.mx/sites/legislacion.edomex.gob.mx/files/"
                         "files/pdf/cod/vig/codvig007.pdf"),
    CorpusDoc("CE_MEX", "text", "MX", "MEX", "CEMEX", "es", "codigo",
              "Código Electoral del Estado de México",
              ("MX", "state", "MEX", None), ("electoral",), version_label="2026.06.03",
              source_url="https://legislacion.edomex.gob.mx/sites/legislacion.edomex.gob.mx/files/"
                         "files/pdf/cod/vig/codvig005.pdf"),
    CorpusDoc("CPA_MEX", "text", "MX", "MEX", "CPAMEX", "es", "codigo",
              "Código de Procedimientos Administrativos del Estado de México",
              ("MX", "state", "MEX", None), ("administrative", "procedural"),
              version_label="2026.04.28",
              source_url="https://legislacion.edomex.gob.mx/sites/legislacion.edomex.gob.mx/files/"
                         "files/pdf/cod/vig/codvig002.pdf"),
    CorpusDoc("CONST_QRO", "text", "MX", "QRO", "CONSTQRO", "es", "ley",
              "Constitución Política del Estado Libre y Soberano de Querétaro",
              ("MX", "state", "QRO", None), ("constitutional",), version_label="2026.12",
              source_url="https://site.legislaturaqueretaro.gob.mx/CloudPLQ/InvEst/Leyes/CON-ID-00"
                         "1.pdf"),
    CorpusDoc("CC_QRO", "text", "MX", "QRO", "CCQRO", "es", "codigo",
              "Código Civil del Estado de Querétaro",
              ("MX", "state", "QRO", None), ("civil", "family"), version_label="2026.12",
              source_url="https://site.legislaturaqueretaro.gob.mx/CloudPLQ/InvEst/Codigos/COD-ID-"
                         "02.pdf"),
    CorpusDoc("CP_QRO", "text", "MX", "QRO", "CPQRO", "es", "codigo",
              "Código Penal para el Estado de Querétaro",
              ("MX", "state", "QRO", None), ("criminal",), version_label="2026.12",
              source_url="https://site.legislaturaqueretaro.gob.mx/CloudPLQ/InvEst/Codigos/COD-ID-"
                         "07.pdf"),
    CorpusDoc("CPC_QRO", "text", "MX", "QRO", "CPCQRO", "es", "codigo",
              "Código de Procedimientos Civiles del Estado de Querétaro",
              ("MX", "state", "QRO", None), ("procedural", "civil"), version_label="2026.12",
              source_url="https://site.legislaturaqueretaro.gob.mx/CloudPLQ/InvEst/Codigos/COD-ID-"
                         "04.pdf"),
    CorpusDoc("CF_QRO", "text", "MX", "QRO", "CFQRO", "es", "codigo",
              "Código Fiscal del Estado de Querétaro",
              ("MX", "state", "QRO", None), ("fiscal",), version_label="2026.12",
              source_url="https://site.legislaturaqueretaro.gob.mx/CloudPLQ/InvEst/Codigos/COD-ID-"
                         "05.pdf"),
    CorpusDoc("CE_QRO", "text", "MX", "QRO", "CEQRO", "es", "ley",
              "Ley Electoral del Estado de Querétaro",
              ("MX", "state", "QRO", None), ("electoral",), version_label="2026.12",
              source_url="https://site.legislaturaqueretaro.gob.mx/CloudPLQ/InvEst/Leyes/LEY-ID-01"
                         "11.pdf"),
    CorpusDoc("CPA_QRO", "text", "MX", "QRO", "CPAQRO", "es", "ley",
              "Ley de Procedimientos Administrativos del Estado de Querétaro",
              ("MX", "state", "QRO", None), ("administrative", "procedural"),
              version_label="2026.12",
              source_url="https://site.legislaturaqueretaro.gob.mx/CloudPLQ/InvEst/Leyes/LEY-ID-04"
                         "7.pdf"),
    CorpusDoc("CONST_BCS", "text", "MX", "BCS", "CONSTBCS", "es", "ley",
              "Constitución Política del Estado Libre y Soberano de Baja California Sur",
              ("MX", "state", "BCS", None), ("constitutional",), version_label="2026.09.08",
              inbox_only=True),
    CorpusDoc("CC_BCS", "text", "MX", "BCS", "CCBCS", "es", "codigo",
              "Código Civil para el Estado Libre y Soberano de Baja California Sur",
              ("MX", "state", "BCS", None), ("civil", "family"), version_label="2026.09.08",
              inbox_only=True),
    CorpusDoc("CP_BCS", "text", "MX", "BCS", "CPBCS", "es", "codigo",
              "Código Penal para el Estado Libre y Soberano de Baja California Sur",
              ("MX", "state", "BCS", None), ("criminal",), version_label="2026.10.10",
              inbox_only=True),
    CorpusDoc("CPC_BCS", "text", "MX", "BCS", "CPCBCS", "es", "codigo",
              "Código de Procedimientos Civiles para el Estado de Baja California Sur",
              ("MX", "state", "BCS", None), ("procedural", "civil"), version_label="2025.04.30",
              inbox_only=True),
    CorpusDoc("CF_BCS", "text", "MX", "BCS", "CFBCS", "es", "codigo",
              "Código Fiscal del Estado y Municipios del Estado de Baja California Sur",
              ("MX", "state", "BCS", None), ("fiscal",), version_label="2024.12.20",
              inbox_only=True),
    CorpusDoc("CE_BCS", "text", "MX", "BCS", "CEBCS", "es", "ley",
              "Ley de Instituciones y Procedimientos Electorales para el Estado de Baja "
              "California Sur",
              ("MX", "state", "BCS", None), ("electoral",), version_label="2026.05.31",
              inbox_only=True),
    CorpusDoc("CPA_BCS", "text", "MX", "BCS", "CPABCS", "es", "ley",
              "Ley de Procedimiento Administrativo para el Estado y los Municipios de Baja "
              "California Sur",
              ("MX", "state", "BCS", None), ("administrative", "procedural"),
              version_label="2026.12",
              inbox_only=True),
    CorpusDoc("CONST_ZAC", "text", "MX", "ZAC", "CONSTZAC", "es", "ley",
              "Constitución Política del Estado Libre y Soberano de Zacatecas",
              ("MX", "state", "ZAC", None), ("constitutional",), version_label="2026.09.16",
              source_url="https://www.congresozac.gob.mx/65/ley&cual=333&tipo=pdf"),
    CorpusDoc("CC_ZAC", "text", "MX", "ZAC", "CCZAC", "es", "codigo",
              "Código Civil del Estado de Zacatecas",
              ("MX", "state", "ZAC", None), ("civil",), version_label="2026.07.18",
              source_url="https://www.congresozac.gob.mx/65/ley&cual=101&tipo=pdf"),
    CorpusDoc("CFAM_ZAC", "text", "MX", "ZAC", "CFAMZAC", "es", "codigo",
              "Código Familiar del Estado de Zacatecas",
              ("MX", "state", "ZAC", None), ("family", "civil"), version_label="2026.08.22",
              source_url="https://www.congresozac.gob.mx/65/ley&cual=104&tipo=pdf"),
    CorpusDoc("CP_ZAC", "text", "MX", "ZAC", "CPZAC", "es", "codigo",
              "Código Penal para el Estado de Zacatecas",
              ("MX", "state", "ZAC", None), ("criminal",), version_label="2026.09.16",
              source_url="https://www.congresozac.gob.mx/65/ley&cual=103&tipo=pdf"),
    CorpusDoc("CPC_ZAC", "text", "MX", "ZAC", "CPCZAC", "es", "codigo",
              "Código de Procedimientos Civiles para el Estado de Zacatecas",
              ("MX", "state", "ZAC", None), ("procedural", "civil"), version_label="2018.02.21",
              source_url="https://www.congresozac.gob.mx/65/ley&cual=102&tipo=pdf"),
    CorpusDoc("CF_ZAC", "text", "MX", "ZAC", "CFZAC", "es", "codigo",
              "Código Fiscal del Estado de Zacatecas y sus Municipios",
              ("MX", "state", "ZAC", None), ("fiscal",), version_label="2025.12.31",
              source_url="https://www.congresozac.gob.mx/65/ley&cual=209&tipo=pdf"),
    CorpusDoc("CE_ZAC", "text", "MX", "ZAC", "CEZAC", "es", "ley",
              "Ley Electoral del Estado de Zacatecas",
              ("MX", "state", "ZAC", None), ("electoral",), version_label="2026.12",
              source_url="https://www.congresozac.gob.mx/65/ley&cual=173&tipo=pdf"),
    CorpusDoc("CPA_ZAC", "text", "MX", "ZAC", "CPAZAC", "es", "ley",
              "Ley de Procedimiento Administrativo del Estado y Municipios de Zacatecas",
              ("MX", "state", "ZAC", None), ("administrative", "procedural"),
              version_label="2026.12",
              source_url="https://www.congresozac.gob.mx/65/ley&cual=148&tipo=pdf"),
    CorpusDoc("CONST_YUC", "text", "MX", "YUC", "CONSTYUC", "es", "ley",
              "Constitución Política del Estado de Yucatán",
              ("MX", "state", "YUC", None), ("constitutional",), version_label="2026.09.04",
              inbox_only=True),
    CorpusDoc("CC_YUC", "text", "MX", "YUC", "CCYUC", "es", "codigo",
              "Código Civil del Estado de Yucatán",
              ("MX", "state", "YUC", None), ("civil",), version_label="2022.06.07",
              inbox_only=True),
    CorpusDoc("CFAM_YUC", "text", "MX", "YUC", "CFAMYUC", "es", "codigo",
              "Código de Familia para el Estado de Yucatán",
              ("MX", "state", "YUC", None), ("family", "civil"), version_label="2024.07.31",
              inbox_only=True),
    CorpusDoc("CP_YUC", "text", "MX", "YUC", "CPYUC", "es", "codigo",
              "Código Penal del Estado de Yucatán",
              ("MX", "state", "YUC", None), ("criminal",), version_label="2026.10.19",
              inbox_only=True),
    CorpusDoc("CPC_YUC", "text", "MX", "YUC", "CPCYUC", "es", "codigo",
              "Código de Procedimientos Civiles de Yucatán",
              ("MX", "state", "YUC", None), ("procedural", "civil"), version_label="2016.12.28",
              inbox_only=True),
    CorpusDoc("CF_YUC", "text", "MX", "YUC", "CFYUC", "es", "codigo",
              "Código Fiscal del Estado de Yucatán",
              ("MX", "state", "YUC", None), ("fiscal",), version_label="2023.12.28",
              inbox_only=True),
    CorpusDoc("CE_YUC", "text", "MX", "YUC", "CEYUC", "es", "ley",
              "Ley de Instituciones y Procedimientos Electorales del Estado de Yucatán",
              ("MX", "state", "YUC", None), ("electoral",), version_label="2026.07.28",
              inbox_only=True),
    CorpusDoc("CPA_YUC", "text", "MX", "YUC", "CPAYUC", "es", "ley",
              "Ley de Actos y Procedimientos Administrativos del Estado de Yucatán",
              ("MX", "state", "YUC", None), ("administrative", "procedural"),
              version_label="2026.05.25",
              inbox_only=True),
    CorpusDoc("BANDO_MER", "text", "MX", "MER", "BANDOMER", "es", "reglamento",
              "Bando de Policía y Gobierno del Municipio de Mérida",
              ("MX", "municipal", "YUC", "Mérida"), ("administrative",), version_label="2026.12",
              inbox_only=True),
    CorpusDoc("RCONST_MER", "text", "MX", "MER", "RCONSTMER", "es", "reglamento",
              "Reglamento de Construcciones del Municipio de Mérida",
              ("MX", "municipal", "YUC", "Mérida"), ("administrative",), version_label="2025.12.29",
              inbox_only=True),
    # ADR-095 (2026-12-01): US law for every branch the Mexican corpus covers. Federal: the
    # Constitution (archives.gov), the United States Code titles and federal rules from the Law
    # Revision Counsel's release point 119-149 (uscode.house.gov, USLM XML,
    # scripts/extract_uscode.py).
    # California from the leginfo bulk dump, Texas from its code zips, Florida from Online Sunshine;
    # all inbox-only (a zip, a dump or many pages: a new version is brought to the inbox).
    CorpusDoc("US_CONST", "raw", "US", "FED", "CONST", "en", "statute",
              "Constitution of the United States",
              ("US", "federal", None, None), ("constitutional",),
              grammar="us", version_label="2026.11",
              inbox_only=True),
    CorpusDoc("US_INA", "raw", "US", "FED", "USC8", "en", "statute",
              "United States Code, Title 8, Chapter 12 (Immigration and Nationality)",
              ("US", "federal", None, None), ("immigration",),
              grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("US_CRIMES", "raw", "US", "FED", "USC18", "en", "statute",
              "United States Code, Title 18, Part I (Crimes)",
              ("US", "federal", None, None), ("criminal",),
              grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("US_FRCRP", "raw", "US", "FED", "FRCRP", "en", "regulation",
              "Federal Rules of Criminal Procedure",
              ("US", "federal", None, None), ("procedural", "criminal"),
              grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("US_FRCP", "raw", "US", "FED", "FRCP", "en", "regulation",
              "Federal Rules of Civil Procedure",
              ("US", "federal", None, None), ("procedural", "civil"),
              grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("US_FRE", "raw", "US", "FED", "FRE", "en", "regulation",
              "Federal Rules of Evidence",
              ("US", "federal", None, None), ("procedural",),
              grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("US_IRC", "raw", "US", "FED", "IRC", "en", "statute",
              "Internal Revenue Code (26 U.S.C.), Subtitle A (Income Taxes)",
              ("US", "federal", None, None), ("fiscal",), grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("US_LABOR", "raw", "US", "FED", "USC29", "en", "statute",
              "United States Code, Title 29 (National Labor Relations Act; Fair Labor Standards "
              "Act)",
              ("US", "federal", None, None), ("labor",), grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("US_CIVRIGHTS", "raw", "US", "FED", "USC42", "en", "statute",
              "United States Code, Title 42, Chapter 21 (Civil Rights: §§ 1981-1996 and Title VII)",
              ("US", "federal", None, None), ("constitutional", "labor"),
              grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("US_ELECTIONS", "raw", "US", "FED", "USC52", "en", "statute",
              "United States Code, Title 52 (Voting and Elections)",
              ("US", "federal", None, None), ("electoral",),
              grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("US_APA", "raw", "US", "FED", "APA", "en", "statute",
              "Administrative Procedure Act (5 U.S.C. §§ 551-559, 701-706)",
              ("US", "federal", None, None), ("administrative", "procedural"),
              grammar="us", version_label="2026.11.23",
              inbox_only=True),
    CorpusDoc("CA_CONS", "raw", "US", "CA", "CONS", "en", "statute",
              "California Constitution",
              ("US", "state", "CA", None), ("constitutional",),
              grammar="us", version_label="2026.11.30",
              inbox_only=True),
    CorpusDoc("CA_CIV", "raw", "US", "CA", "CIV", "en", "statute",
              "California Civil Code",
              ("US", "state", "CA", None), ("civil",), grammar="us", version_label="2026.11.30",
              inbox_only=True),
    CorpusDoc("CA_FAM", "raw", "US", "CA", "FAM", "en", "statute",
              "California Family Code",
              ("US", "state", "CA", None), ("family",), grammar="us", version_label="2026.11.30",
              inbox_only=True),
    CorpusDoc("CA_PEN", "raw", "US", "CA", "PEN", "en", "statute",
              "California Penal Code",
              ("US", "state", "CA", None), ("criminal",), grammar="us", version_label="2026.11.30",
              inbox_only=True),
    CorpusDoc("CA_CCP", "raw", "US", "CA", "CCP", "en", "statute",
              "California Code of Civil Procedure",
              ("US", "state", "CA", None), ("procedural", "civil"),
              grammar="us", version_label="2026.11.30",
              inbox_only=True),
    CorpusDoc("CA_COM", "raw", "US", "CA", "COM", "en", "statute",
              "California Commercial Code",
              ("US", "state", "CA", None), ("corporate",), grammar="us", version_label="2026.11.30",
              inbox_only=True),
    CorpusDoc("CA_ELEC", "raw", "US", "CA", "ELEC", "en", "statute",
              "California Elections Code",
              ("US", "state", "CA", None), ("electoral",), grammar="us", version_label="2026.11.30",
              inbox_only=True),
    CorpusDoc("CA_RTC", "raw", "US", "CA", "RTC", "en", "statute",
              "California Revenue and Taxation Code (sales and use, personal income and "
              "corporation taxes)",
              ("US", "state", "CA", None), ("fiscal",), grammar="us", version_label="2026.11.30",
              inbox_only=True),
    CorpusDoc("CA_APA", "raw", "US", "CA", "GOV", "en", "statute",
              "California Government Code, Administrative Procedure Act (§§ 11340-11529)",
              ("US", "state", "CA", None), ("administrative", "procedural"),
              grammar="us", version_label="2026.11.30",
              inbox_only=True),
    CorpusDoc("TX_CONST", "raw", "US", "TX", "CONST", "en", "statute",
              "Texas Constitution",
              ("US", "state", "TX", None), ("constitutional",),
              grammar="us", version_label="2026.11.12",
              inbox_only=True),
    CorpusDoc("TX_PENAL", "raw", "US", "TX", "PE", "en", "statute",
              "Texas Penal Code",
              ("US", "state", "TX", None), ("criminal",), grammar="us", version_label="2026.04.09",
              inbox_only=True),
    CorpusDoc("TX_FAMILY", "raw", "US", "TX", "FA", "en", "statute",
              "Texas Family Code",
              ("US", "state", "TX", None), ("family",), grammar="us", version_label="2026.06.13",
              inbox_only=True),
    CorpusDoc("TX_CIVPRAC", "raw", "US", "TX", "CP", "en", "statute",
              "Texas Civil Practice and Remedies Code",
              ("US", "state", "TX", None), ("procedural", "civil"),
              grammar="us", version_label="2026.11.20",
              inbox_only=True),
    CorpusDoc("TX_BUSCOM", "raw", "US", "TX", "BC", "en", "statute",
              "Texas Business and Commerce Code",
              ("US", "state", "TX", None), ("corporate",), grammar="us", version_label="2026.11.12",
              inbox_only=True),
    CorpusDoc("TX_ELECTION", "raw", "US", "TX", "EL", "en", "statute",
              "Texas Election Code",
              ("US", "state", "TX", None), ("electoral",), grammar="us", version_label="2026.05.14",
              inbox_only=True),
    CorpusDoc("TX_TAX", "raw", "US", "TX", "TX", "en", "statute",
              "Texas Tax Code",
              ("US", "state", "TX", None), ("fiscal",), grammar="us", version_label="2026.09.01",
              inbox_only=True),
    CorpusDoc("TX_CRIMPROC", "raw", "US", "TX", "CR", "en", "statute",
              "Texas Code of Criminal Procedure",
              ("US", "state", "TX", None), ("procedural", "criminal"),
              grammar="us", version_label="2026.10.08",
              inbox_only=True),
    CorpusDoc("FL_CONST", "raw", "US", "FL", "CONST", "en", "statute",
              "Florida Constitution",
              ("US", "state", "FL", None), ("constitutional",), grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_CIVIL", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, civil law (chapters 83, 95, 689, 725, 726, 732, 733, 768)",
              ("US", "state", "FL", None), ("civil",), grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_FAMILY", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, family law (chapters 61, 741, 742)",
              ("US", "state", "FL", None), ("family",), grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_CRIMINAL", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, crimes (chapters 775 to 893, selected)",
              ("US", "state", "FL", None), ("criminal",), grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_CRIMPROC", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, criminal procedure (chapters 901 to 925, selected)",
              ("US", "state", "FL", None), ("procedural", "criminal"),
              grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_CIVPROC", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, civil procedure and evidence (chapters 48, 57, 90)",
              ("US", "state", "FL", None), ("procedural", "civil"),
              grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_COMMERCIAL", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, commercial law (chapters 605, 607, 671, 672, 673, 679)",
              ("US", "state", "FL", None), ("corporate",), grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_TAX", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, taxation (chapters 212, 213, 220)",
              ("US", "state", "FL", None), ("fiscal",), grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_ELECTIONS", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, elections (chapters 97 to 106)",
              ("US", "state", "FL", None), ("electoral",), grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_ADMIN", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, chapter 120 (Administrative Procedure Act)",
              ("US", "state", "FL", None), ("administrative", "procedural"),
              grammar="us", version_label="2026",
              inbox_only=True),
    CorpusDoc("FL_IMMIGRATION", "raw", "US", "FL", "FS", "en", "statute",
              "Florida Statutes, chapter 908 (Federal Immigration Enforcement)",
              ("US", "state", "FL", None), ("immigration",), grammar="us", version_label="2026",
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
