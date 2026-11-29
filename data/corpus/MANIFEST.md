# Corpus demo — fuentes descargadas (2026-11-06)
Los PDFs viven en `raw/` (ignorado por git); `SHA256SUMS` fija los bytes ingeridos.

| Archivo | Fuente | Jurisdicción |
|---|---|---|
| LFT.pdf | diputados.gob.mx/LeyesBiblio/pdf/LFT.pdf | MX federal |
| CPEUM.pdf | diputados.gob.mx/LeyesBiblio/pdf/CPEUM.pdf | MX federal |
| CCF.pdf, CPF.pdf | diputados.gob.mx/LeyesBiblio/pdf/{CCF,CPF}.pdf | MX federal |
| CC_NL.pdf | hcnl.gob.mx (Código Civil para el Estado de Nuevo León) | MX-NL |
| REG_JUSTICIA_CIVICA_MTY.pdf | monterrey.gob.mx/pdf/reglamentos/1/Reglamento_de_Justicia_Civica_Municipal_de_Monterrey_Nuevo_Leon.pdf (39 pp.; sustituye al Reglamento de Policía y Buen Gobierno, abrogado según dictamen de cabildo 2026) | MX-NL / Monterrey |
| CA_LABOR_CODE.txt | Extraído de `downloads.leginfo.legislature.ca.gov/pubinfo_2025.zip` (volcado oficial, 2026-11-01): `LAW_SECTION_TBL` con `LAW_CODE=LAB`, `ACTIVE_FLG=Y`, 2 636 secciones en orden natural (versión vigente por fecha; ver scripts/extract_ca_code.py), con cabeceras Division/Title/Part/Chapter/Article | US-CA |
| REG_ADMIN_MTY.pdf | monterrey.gob.mx/pdf/reglamentos/1/ (Reglamento de la Administración Pública Municipal) | MX-NL / Monterrey |

Nota: leginfo.legislature.ca.gov y Justia devuelven 403 a descargas automáticas; no se evadió el bloqueo, se usó el volcado oficial. El .zip (1.2 GB) se borró tras extraer.

ADR-026 (2026-11-17): las 8 fuentes tienen URL oficial en `app/ingestion/corpus.py`. Las de hcnl.gob.mx y monterrey.gob.mx devolvieron exactamente los bytes de `SHA256SUMS`. California se lee por rangos del `pubinfo_YYYY.zip` más reciente de downloads.leginfo.legislature.ca.gov (nunca completo); el caché de secciones vive en `raw/history/CA_LABOR_CODE.leginfo-cache.json`.

## Ampliación 2026-11-28: cuatro estados de México y cuatro de EE. UU.

Descargadas de las fuentes oficiales, una petición por archivo, con un User-Agent genérico y robots.txt
respetado; ningún bloqueo se evadió. Revisión pendiente por una persona: los términos de uso de cada sitio.

| Archivo | Fuente oficial | Jurisdicción | Versión |
|---|---|---|---|
| CC_BC.pdf | congresobc.gob.mx, «Códigos vigentes»: `Documentos/ProcesoParlamentario/Leyes/TOMO_III/20261113_CODCIVIL.PDF` (578 pp.). El vigilante lee la página de leyes, elige «CÓDIGOS VIGENTES» con el propio formulario de la página y toma el `CODCIVIL` de fecha más reciente (ADR-069) | MX-BC | reforma 2026-11-13 |
| CC_MICH.pdf | congresomich.gob.mx/leyes: `file/CODIGO-CIVIL-REF-26-DE-SEPT-2022.pdf` (263 pp.; el sitio solo responde por http, no por https) | MX-MICH | reforma 2022-09-26 |
| CC_GTO.pdf | congresogto.gob.mx/codigos/codigo-civil-para-el-estado-de-guanajuato, que enlaza a `congreso-gto.s3.amazonaws.com/uploads/reforma/pdf/3689/CCG_REF_18Diciembre2025_DL113.pdf` (354 pp.). El robots.txt de www.congresogto.gob.mx prohíbe `/uploads` en SU host; el archivo está en otro host (S3, sin robots.txt) y se descargó una vez desde el enlace oficial: revisarlo. El vigilante sigue la página oficial del código y toma el enlace `CCG_REF` de id más alto (ADR-066) | MX-GTO | reforma 2025-12-18 |
| CC_JAL.pdf | congresoweb.congresojal.gob.mx, Biblioteca Virtual, `legislacion/Códigos/Documentos_PDF-Códigos/Código Civil del Estado de Jalisco-240626.pdf` (339 pp.). El vigilante lee la sección de códigos de la Biblioteca Virtual (`busquedasleyes/Listado'2.cfm`) y toma el sufijo de fecha más reciente (ADR-069) | MX-JAL | 2024-06-26 |
| TX_LABOR_CODE.txt | Labor Code en HTML comprimido, servidor de archivos de statutes.capitol.texas.gov: `tcss.legis.texas.gov/resources/Zips/LA.htm.zip` (2026-05-14). Solo el Título 2 (Protection of Laborers, capítulos 21-93, 328 secciones) | US-TX | 2025 (89.ª Legislatura) |
| FL_LABOR.txt | Online Sunshine (leg.state.fl.us), capítulos 448 (General Labor Regulations), 450 (Child Labor) y 760 (Civil Rights), Florida Statutes 2026 (96 secciones) | US-FL | 2026 |
| AZ_LABOR.txt | azleg.gov, una página por sección del título 23, capítulo 2, artículos 7, 8 y 8.1 (23-350 a 23-381: salarios, salario mínimo, días de enfermedad pagados); robots.txt pide `Crawl-delay: 120`, respetado (30 páginas en ~1 h) | US-AZ | 2026 |

Los textos de EE. UU. se convierten con `scripts/extract_us_statutes.py` al formato del volcado de California
(`Division … Title … Part … Chapter … Article …` y `§ N.`); se descartan las notas de historia legislativa
(«Acts 1993…», «History.—»), como en California.

**Nevada no se cargó:** www.leg.state.nv.us responde 403 a la descarga automática, incluso a robots.txt. Se
registra como bloqueo y no se evade; la jurisdicción existe en el catálogo (migración 0018) y una sesión de
Nevada se rechaza por falta de fuentes. Una persona puede traer el NRS 608/613 a `data/corpus/inbox/`.

**Seguimiento de reformas:** BC, GTO y JAL quedan con su URL oficial en `corpus.py`, pero el nombre del archivo
lleva la fecha de la reforma: una reforma publicada con otro nombre no la ve el vigilante (el canario sí ve
que el archivo desaparece). Michoacán (solo http), Texas (zip), Florida y Arizona (varias páginas) se declaran
`inbox_only`: una nueva versión se deja en `data/corpus/inbox/`.

## Ampliación 2026-11-29: leyes federales mercantiles y procesales (ADR-076)

Aprobadas del índice oficial «Leyes Federales Vigentes» de la Cámara de Diputados
(`python -m app.ingestion.discover approve DIP_FED:<clave>`) y descargadas por el vigilante desde
`www.diputados.gob.mx/LeyesBiblio/pdf/<clave>.pdf`, una petición por archivo, robots.txt respetado.

| Clave | Ley | Versión (encabezado del PDF) | Fragmentos |
|---|---|---|---|
| CCOM | Código de Comercio | 2025.11.14 (el índice dice 18/02/2026: confirmar) | 2 148 |
| LGSM | Ley General de Sociedades Mercantiles | 2023.10.20 (el índice dice 26/12/2025: confirmar) | 369 |
| LGTOC | Ley General de Títulos y Operaciones de Crédito | 2024.03.26 | 601 |
| CNPP | Código Nacional de Procedimientos Penales | 2025.11.28 | 745 |
| CNPCF | Código Nacional de Procedimientos Civiles y Familiares | 2026.01.15 | 1 390 |

El derecho familiar sustantivo ya estaba en el Código Civil Federal y en los códigos civiles estatales; el CNPCF
es el procedimiento nacional. Revisión pendiente por una persona: las fechas de versión y los términos de uso.
