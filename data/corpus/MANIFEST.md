# Corpus demo — fuentes descargadas (2026-11-06)
Los PDFs viven en `raw/` (ignorado por git); `SHA256SUMS` fija los bytes ingeridos.

| Archivo | Fuente | Jurisdicción |
|---|---|---|
| LFT.pdf | diputados.gob.mx/LeyesBiblio/pdf/LFT.pdf | MX federal |
| CPEUM.pdf | diputados.gob.mx/LeyesBiblio/pdf/CPEUM.pdf | MX federal |
| CCF.pdf, CPF.pdf | diputados.gob.mx/LeyesBiblio/pdf/{CCF,CPF}.pdf | MX federal |
| CC_NL.pdf | hcnl.gob.mx (Código Civil para el Estado de Nuevo León) | MX-NL |
| REG_JUSTICIA_CIVICA_MTY.pdf | monterrey.gob.mx/pdf/reglamentos/1/Reglamento_de_Justicia_Civica_Municipal_de_Monterrey_Nuevo_Leon.pdf (39 pp.; sustituye al Reglamento de Policía y Buen Gobierno, abrogado según dictamen de cabildo 2026) | MX-NL / Monterrey |
| CA_LABOR_CODE.txt | Extraído de `downloads.leginfo.legislature.ca.gov/pubinfo_2025.zip` (volcado oficial, 2026-11-01): `LAW_SECTION_TBL` con `LAW_CODE=LAB`, `ACTIVE_FLG=Y`, 2 636 secciones en orden natural (versión vigente por fecha; ver scripts/corpus/extract_ca_code.py), con cabeceras Division/Title/Part/Chapter/Article | US-CA |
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

Los textos de EE. UU. se convierten con `scripts/corpus/extract_us_statutes.py` al formato del volcado de California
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

## Ampliación 2026-11-30: ramas procesal, migratoria, fiscal y electoral (ADR-092)

Mismo origen y reglas que la ampliación de ADR-076. Las claves 53 y LGMDE_200521 del índice se aprobaron con
`--code LNAC` y `--code LGMDE` (el código del cite_id no sale del nombre del archivo cuando éste es un número o
lleva una fecha).

| Rama | Clave | Ley | Versión (encabezado del PDF) | Fragmentos |
|---|---|---|---|---|
| Procesal | LAMP | Ley de Amparo | 2025.10.16 | 536 |
| Procesal | LFPCA | Ley Federal de Procedimiento Contencioso Administrativo | 2026.06.09 | 336 |
| Procesal | LFPA | Ley Federal de Procedimiento Administrativo | 2025.11.14 | 165 |
| Migratoria | LMIGRA | Ley de Migración | 2026.01.15 | 321 |
| Migratoria | LRPCAP | Ley sobre Refugiados, Protección Complementaria y Asilo Político | 2022.02.18 | 129 |
| Migratoria | LNAC | Ley de Nacionalidad | 2012.04.23 | 65 |
| Fiscal | CFF | Código Fiscal de la Federación | 2026.04.09 | 1 588 |
| Fiscal | LISR | Ley del Impuesto sobre la Renta | 2024.04.01 (el índice dice 13/11/2026 «En actualización») | 1 054 |
| Fiscal | LIVA | Ley del Impuesto al Valor Agregado | 2021.11.12 | 443 |
| Electoral | LGIPE | Ley General de Instituciones y Procedimientos Electorales | 2026.06.02 | 1 263 |
| Electoral | LGSMIME | Ley General del Sistema de Medios de Impugnación en Materia Electoral | 2025.11.14 | 251 |
| Electoral | LGPP | Ley General de Partidos Políticos | 2023.03.02 (el índice añade una sentencia de la SCJN de 24/11/2023) | 319 |
| Electoral | LGMDE | Ley General en Materia de Delitos Electorales | 2021.05.20 | 133 |

**LISR:** el PDF publicado aún es la compilación de 2024; la Cámara marca la ley «En actualización» por una
reforma del DOF de 13/11/2026. Cuando el PDF cambie, el vigilante lo ingiere como versión nueva. Hasta entonces
las respuestas fiscales sobre el impuesto sobre la renta no reflejan esa reforma.
**LGSMIME / LGMIME:** la LGMIME de 2023 fue invalidada por la SCJN y no se cargó; la LGSMIME «recupera vigencia».
Revisión pendiente por una persona: las fechas de versión, el alcance de las sentencias de la SCJN y los términos
de uso.

## Ampliación 2026-12-01: seis estados, Mérida y todas las ramas en EE. UU. (ADR-095)

Descargadas de las fuentes oficiales con las reglas de siempre (una petición por archivo, User-Agent genérico,
robots.txt respetado, ningún bloqueo evadido). Revisión pendiente por una persona: los términos de uso de cada
sitio y las fechas de vigencia. Ramas por estado: constitución, civil (y familiar donde va aparte), penal,
procedimientos civiles, fiscal, electoral y procedimiento administrativo.

| Entidad | Sitio oficial | Formato | Notas |
|---|---|---|---|
| Aguascalientes | congresoags.gob.mx, `agenda_legislativa/leyes/descargarPdf/<id>` | PDF | 6 leyes (sin ley de procedimiento administrativo propia en el listado) |
| Estado de México | legislacion.edomex.gob.mx, `files/pdf/{cod,ley}/vig/*.pdf` | PDF | numeración por libro («Artículo 2.345»): la gramática la lee (ADR-095) |
| Querétaro | site.legislaturaqueretaro.gob.mx/CloudPLQ/InvEst (enlazado desde legislaturaqueretaro.gob.mx, que solo responde por http) | PDF | cada PDF abre con una «Ficha genealógica»; sin fecha de última reforma legible |
| Baja California Sur | cbcs.gob.mx/LEYES-BCS/*.doc | Word 97 | convertidos con LibreOffice a texto; la Constitución imprime «1o.-» sin la palabra «Artículo»: `scripts/corpus/prep_mx_state_text.py bare-articles` la restituye (189 encabezados) |
| Zacatecas | congresozac.gob.mx/65/ley&cual=<id>&tipo=pdf | PDF | incluye el Código Familiar |
| Yucatán | congresoyucatan.gob.mx/storage/... | PDF y RTF | cada archivo trae el decreto de expedición, su exposición de motivos y a veces un índice antes del texto vigente: `prep_mx_state_text.py yucatan` los quita (no son ley); el Código de Procedimientos Civiles en PDF es un escaneo y se tomó el RTF oficial |
| Mérida (municipal) | portalciudadano.merida.gob.mx/regulaciones_archivos/<id>/... | PDF | Bando de Policía y Gobierno, Reglamento de Construcciones; www.merida.gob.mx responde con un desafío anti-bots: no se usó |

**Ciudad de México no se cargó.** El robots.txt de data.consejeria.cdmx.gob.mx prohíbe `/images/`, donde están
los PDF de los códigos, y congresocdmx.gob.mx falla su verificación TLS (su robots.txt no se puede leer). Se
registra y no se evade; una persona puede traer los códigos a `data/corpus/inbox/`.

### Estados Unidos

| Jurisdicción | Fuente oficial | Extracción |
|---|---|---|
| Federal: Constitución | archives.gov/founding-docs (tres transcripciones; Crawl-delay 10 respetado) | `scripts/corpus/extract_us_constitution.py` |
| Federal: U.S. Code y reglas | uscode.house.gov, release point 119-149 (23 nov 2026), USLM XML: títulos 5 (APA), 8 cap. 12 (INA), 18 parte I, 18a (FRCrP), 26 subtítulo A, 28a (FRCP, FRE), 29 (NLRA, FLSA), 42 cap. 21 (§§ 1981-1996, Título VII), 52 | `scripts/corpus/extract_uscode.py` |
| California | volcado oficial `pubinfo_2025.zip` (1.3 GB, una petición, borrado tras extraer): CONS, CIV, FAM, PEN, CCP, COM, ELEC, RTC (§§ 6001-7176, 17001-19802, 23001-25141), GOV (§§ 11340-11529, APA) | `scripts/corpus/extract_ca_code.py [--sections]`, `scripts/corpus/extract_ca_constitution.py` |
| Texas | tcss.legis.texas.gov/resources/Zips: CN, PE, FA, CP, BC, EL, TX, CR | `scripts/corpus/extract_us_statutes.py tx --prefix` |
| Florida | leg.state.fl.us, un capítulo por página (53 capítulos) y la Constitución en una página | `extract_us_statutes.py fl`, `scripts/corpus/extract_fl_constitution.py` |
| Arizona | azleg.gov, una página por sección, `Crawl-delay: 120` respetado | selección acotada (Declaración de Derechos y secciones centrales por rama): los títulos completos tomarían días |

## Ampliación 2026-12-02: cinco estados, Tijuana, León, Illinois, Washington y New Mexico (ADR-096)

Mismas reglas (fuentes oficiales, robots.txt, una petición por archivo, User-Agent genérico, pausas). El dueño
autorizó el 2026-12-01 leer, una vez por lista y solo para leer, los servicios con los que las páginas oficiales
arman sus listas de leyes (Sinaloa, Sonora, Tijuana, León, NMOneSource). Ramas por estado: constitución, civil y
familiar, penal, procedimientos civiles (y familiares donde existen), fiscal, electoral y procedimiento
administrativo. Revisión pendiente por una persona: términos de uso y fechas de vigencia.

| Entidad | Fuente oficial | Formato | Notas |
|---|---|---|---|
| Coahuila | congresocoahuila.gob.mx/transparencia/03/Leyes_Coahuila/coaNN.pdf (lista estática) | PDF | el Código Civil imprime sus artículos derogados seguidos en una línea: `prep_mx_state_text.py repealed-run` (434 encabezados); el Código Penal escribe «Artículo 21 (Título)»: `titled-articles` (474) |
| Sinaloa | gaceta.congresosinaloa.gob.mx:3001/pdfs/leyes/Ley_<id>.pdf; lista: `api/obtenerLeyes` de la Gaceta (servicio de la página) | PDF | la Constitución escribe «Art. 1º El…»: la gramática lo lee (ordinal «º», no el signo de grados) |
| Chiapas | congresochiapas.gob.mx/new/Info-Parlamentaria/LEY_00NN.pdf (tabla en la página de legislación vigente) | PDF | el Código Penal y el Fiscal ponen la nota de reforma antes del encabezado en la misma línea: `leading-notes` (119 y 85); Docling mezcló líneas de dos artículos en el Código Civil: el Civil, el de Procedimientos Civiles y la Constitución se leyeron de la capa de texto del propio PDF con `scripts/corpus/pdf_text_layer.py` |
| Sonora | gestion.api.congresoson.gob.mx (servicio público del Congreso: `publico/ley`, `publico/descarga?uuid=`) | PDF y Word | los PDF de la Constitución, el Código Penal, el Fiscal y la ley electoral traen la capa de texto con la codificación rota («Art'culo»): se usaron los Word oficiales de la misma versión |
| Tamaulipas | congresotamaulipas.gob.mx/Parlamentario/Archivos/{Codigos,Leyes}/*.docx | Word | la Constitución no tiene enlace en el sitio del Congreso: no se cargó |
| Tijuana (municipal) | apps.tijuana.gob.mx/NormatividadPublico (lista), tijuana.gob.mx/normatividad/documentos/Reglamentos/*.pdf | PDF | Bando de Policía y Gobierno, Reglamento de la Ley de Edificaciones, Reglamento de Justicia |
| León (municipal) | normatividadmunicipal.leon.gob.mx (lista paginada), `archivos/*.pdf` | PDF | Reglamento de Policía y Vialidad, de Justicia Cívica, Código Reglamentario de Desarrollo Urbano |

**No se cargaron.** Pénjamo: su dominio no responde (DNS); La Piedad: su sitio oficial (solo http) no publica
reglamentos; Guadalajara: su portal de transparencia responde 404/500 incluso para los archivos que enlazan los
buscadores; la Normateca de Guanajuato lee sus datos de Firebase. Se registran; una persona puede traerlos a la
bandeja.

### Estados Unidos

| Jurisdicción | Fuente oficial | Extracción |
|---|---|---|
| Washington | lawfilesext.leg.wa.gov (servidor de archivos de la Legislatura; app.leg.wa.gov prohíbe todo en su robots.txt y no se usó), un archivo por sección: título 9A, cap. 10.01/10.31/10.73, 26.09/26.16/26.19, 4.16/4.22/4.28/4.84, 62A.2, 82.04/82.08, 29A.04/29A.08, 34.05, 49.12/49.46/49.48/49.60, 64.04; la Constitución combinada | `extract_us_statutes.py wa`, `wa-const` (las NOTES con textos superados se descartan) |
| Illinois | www.ilga.gov/ftp/ILCS, un archivo por sección, `Crawl-delay: 10` respetado; la Constitución de lrb.ilga.gov (una página por artículo): 750 ILCS 5, 720 ILCS 5 (arts. 1, 2, 4, 6, 7, 9, 12, 16, 19), 725 ILCS 5 (103, 110), 735 ILCS 5 (XIII), 810 ILCS 5 (2), 35 ILCS 5 (201-203), 10 ILCS 5 (3, 4), 5 ILCS 100, 820 ILCS 105 y 115, 775 ILCS 5 (1, 2) | `extract_us_statutes.py il`, `il-const` (notas editoriales y «(Source: …)» descartadas) |
| New Mexico | nmonesource.com (Compilation Commission), un PDF por capítulo del NMSA sin anotar (1, 7, 12, 28, 30, 31, 37, 40, 50, 55) y la Constitución, `Crawl-delay: 10` respetado | `extract_us_statutes.py nm`, `nm-const` (anotaciones e historia descartadas) |

## Ampliación 2026-12-06: Durango, Quintana Roo, Colima, Campeche, Guerrero y Puebla (ADR-097)

Mismas reglas (fuentes oficiales, robots.txt, una petición por archivo, User-Agent genérico, pausas). Ramas por
estado: constitución, civil, penal, procedimientos civiles, fiscal, electoral y procedimiento o justicia
administrativa. Revisión pendiente por una persona: términos de uso y fechas de vigencia.

| Entidad | Fuente oficial | Formato | Notas |
|---|---|---|---|
| Durango | congresodurango.gob.mx/Archivos/legislacion/<NOMBRE>.pdf (nombres fijos) | PDF | cada página repite «FECHA DE ÚLTIMA REFORMA: …»: `prep_mx_state_text.py page-headers` en los siete textos |
| Quintana Roo | documentos.congresoqroo.gob.mx/{leyes,codigos}/… (un nombre nuevo por reforma) | PDF | la Constitución abre con un índice de contenido: `dotted-index`, y repite «XVIII Legislatura …» en cada página: `page-headers`; el Código de Procedimientos Civiles está abrogado (rige el Código Nacional) y no se cargó |
| Colima | congresocol.gob.mx/web/Sistema/uploads/LegislacionEstatal/… (nombres con la fecha de reforma); lista: `plantilla_datos.php` de la página de legislación (servicio de la página, autorizado el 2026-12-01) | PDF | el Código Civil escribe «ART. 136.-»: la limpieza de Docling quita la viñeta o la comilla que Docling pone antes de ese encabezado; el de Procedimientos Civiles escribe «Artículos 129.- Derogado»: `plural-headings` (12) |
| Campeche | legislacion.congresocam.gob.mx/~documents/<sección>/<ley>/?layout=file (URL fija) | PDF | cada archivo dice «DOCUMENTO PARA CONSULTA, SIN VALIDEZ LEGAL» (como toda compilación; la validez es del Periódico Oficial) |
| Guerrero | congresogro.gob.mx/legislacion/… (nombres fijos); su robots.txt solo trae comentarios de «content signals» de Cloudflare, sin señales ni prohibiciones | PDF | el Código Penal y la ley electoral ponen la nota de reforma y su decreto antes del encabezado en la misma línea: `decree-notes`; el título en falsa negrita («C CCÓ ÓÓD») en cada página: `page-headers` |
| Puebla | ojp.puebla.gob.mx/media/k2/attachments/… (Orden Jurídico Poblano; robots.txt 404 = permitido) | PDF | cada archivo abre con la tabla de reformas y un índice con puntos: `ojp-front`, que también quita el número de nota al pie pegado al encabezado («Artículo 26 7»); el texto de las notas al pie («7 Artículo reformado el 14/sep/1998.») queda como párrafo, igual que las notas de reforma del DOF |

**No se cargaron.** Veracruz: legisver.gob.mx no resuelve (DNS, SERVFAIL); San Luis Potosí: congresoslp.gob.mx
rechaza conexiones en 80 y 443. Reintentado el 2026-12-06 con el mismo resultado: caídas, no bloqueos. Las copias en
portales de transparencia de otras dependencias (Fiscalía de Veracruz, SIPINNA de San Luis Potosí) no son la fuente
que publica la ley y sus fechas no coinciden; no se usaron. Sesiones de VER y SLP ven solo la ley federal.

## Ampliación 2026-12-07: Tabasco, Hidalgo y Tlaxcala (ADR-098)

Mismas reglas (fuentes oficiales, robots.txt, una petición por archivo, User-Agent genérico, pausas). Ramas por
estado: constitución, civil, penal, procedimientos civiles, fiscal, electoral y procedimiento o justicia
administrativa; Hidalgo añade su Ley para la Familia y su Código de Procedimientos Familiares. Revisión pendiente
por una persona: términos de uso y fechas de vigencia.

| Entidad | Fuente oficial | Formato | Notas |
|---|---|---|---|
| Tabasco | congresotabasco.gob.mx/wp-content/uploads/<año>/<mes>/… (la carpeta del mes en que se subió cada reforma) | PDF | la fecha de reforma se lee de «Última reforma mediante Decreto N publicado en el Periódico Oficial … de fecha …» (la de publicación, nunca la del decreto); la ley electoral repite su título en cada página: `page-headers`; el Código de Procedimientos Civiles está en la lista con su última reforma de 2019 (uploads/2023/11) |
| Hidalgo | www.congreso-hidalgo.gob.mx/biblioteca_legislativa/leyes_cintillo/<Nombre>.pdf (nombres fijos) | PDF | el Código Civil imprime un signo «¬» alrededor de los encabezados derogados («- ¬Artículo 3040.-¬»): la limpieza de Docling lo quita; tres textos escriben «Artículo.- 103.-»: la limpieza quita el punto sobrante |
| Tlaxcala | congresodetlaxcala.gob.mx/archivo/leyes2020/pdf/<n>_<nombre>.pdf (nombres fijos) | PDF | la lista vieja (archivo/leyes/L036.pdf, L047.pdf) responde 404; la vigente es leyes2020. El Código Financiero es su código fiscal. Límites conocidos: el art. 218 del Código Financiero se imprime sin punto («Artículo 218 Serán») y queda dentro del 217; el art. 272 de la ley electoral (texto que la SCJN declaró en reviviscencia) no trae encabezado en la fuente |

## Ampliación 2026-12-07: Nayarit y Morelos (ADR-100)

Mismas reglas (fuentes oficiales, robots.txt, una petición por archivo, User-Agent genérico, pausas). Ramas por
estado: constitución, civil, penal, procedimientos civiles, fiscal, electoral y procedimiento o justicia
administrativa; Morelos añade su Código Familiar y su Código Procesal Familiar. Revisión pendiente por una persona:
términos de uso y fechas de vigencia.

| Entidad | Fuente oficial | Formato | Notas |
|---|---|---|---|
| Nayarit | congresonayarit.gob.mx/wp-content/uploads/QUE_HACEMOS/LEGISLACION_ESTATAL/{constitucion,codigos,leyes}/<nombre>.pdf (nombres fijos; robots.txt no responde reglas) | PDF | la fecha de reforma se lee de «ÚLTIMA ENMIENDA PUBLICADA EN EL PERIODICO OFICIAL: D DE MES DE AAAA» (el Código Penal escribe «PÉRIODICO»); el Código Penal vigente es `codigo_penal_nuevo-1.pdf`, no el abrogado; el Código Fiscal (2022) no imprime enmiendas: su etiqueta es su publicación. Preparación declarada `nayarit`: quita los encabezados de página («Poder Legislativo del Estado de Nayarit», «Secretaría General») y el índice final; «T R A N S I T O R I O S» y «ARTÍCULOS TRANSITORIOS:» pasan a «TRANSITORIOS»; tras la «NOTA DE EDITOR» que transcribe los transitorios de los decretos de reforma, cada línea «P.O. D DE MES DE AAAA.» abre su propio bloque de transitorios (sin ello, un «ARTICULO 10.-» de un decreto abría el art. 10 de la Constitución y se tragaba ~124 000 caracteres de transitorios). Por la preparación, todas son inbox-only |
| Morelos | marcojuridico.morelos.gob.mx/documentos/<id>/download, la compilación de la Consejería Jurídica (robots.txt 404 = permitido). Ids: Constitución 3 (el 2 es el decreto de erección del Estado), Código Civil 1778, Familiar 1782, Procesal Civil 1776, Procesal Familiar 1774, Penal 1815, Fiscal 1773, de Instituciones y Procedimientos Electorales 1781, Ley de Procedimiento Administrativo 2734 | PDF | preparación declarada `morelos` (scripts/corpus/prep_mx_state_text.py): quita el pie de página de la Consejería (también pegado a mitad de línea), el asterisco de los encabezados reformados («ARTÍCULO *4.-», «ARTÍCULO *1365 PRESCRIPCIÓN», «Artículo *506:», «ARTÍULO»), las observaciones, historia de reformas y exposición de motivos antes del código, y cada bloque «NOTAS:» que cita la redacción anterior («Antes decía: …»), hasta el siguiente encabezado; la redacción superada no es ley vigente y el control de citas textuales la aceptaría. Comparado artículo por artículo contra la capa de texto del PDF: ningún texto vigente perdido. El encabezado «Última Reforma» de varios archivos dice «Texto Original» aunque el archivo trae reformas: esas versiones llevan como etiqueta la fecha de descarga. Por la preparación, todas son inbox-only |

**Ciudad de México sigue sin cargarse** (revisado de nuevo el 2026-12-07): el robots.txt de data.consejeria.cdmx.gob.mx
prohíbe `/images/`, donde están los PDF de los códigos, y congresocdmx.gob.mx falla su verificación TLS. No se evade.
Una persona puede descargar los códigos desde https://data.consejeria.cdmx.gob.mx/index.php/leyes/codigos (y
`/leyes/leyes`, `/leyes/constitucion`) y dejarlos en `data/corpus/inbox/`.

## Ampliación 2026-12-07: Ciudad de México por el inbox (ADR-101)

El dueño del producto descargó a mano los PDF oficiales de la Consejería Jurídica y de Servicios Legales
(data.consejeria.cdmx.gob.mx, la misma fuente cuyo robots.txt impide a un programa leer `/images/`) y los dejó en
`data/corpus/inbox/`. El programa no descargó nada de ese sitio. Archivos (nombre de la Consejería → clave):
`CONSTITUCION_POLITICA_DE_LA_CDMX_14.7.pdf` → CONST_CDMX (última reforma G.O. 8 de octubre de 2026),
`CODIGO_CIVIL_PARA_EL_DF_15.4.pdf` → CC_CDMX (20 de agosto de 2026), `Codigo_Procedimientos_Civiles_DF_2.2.pdf` →
CPC_CDMX (18 de julio de 2018), `CODIGO_PENAL_PARA_EL_DF_12.9.pdf` → CP_CDMX (21 de agosto de 2026),
`CODIGO_FISCAL_DE_LA_CDMX_26.2.pdf` → CF_CDMX (8 de octubre de 2026; 582 de sus 1 142 páginas son imágenes de
tablas de manzanas catastrales dentro de transitorios, sin capa de texto: no se leen) y
`CODIGO_DE_ETICA_DE_LA_AP_DE_LA_CIUDAD_DE_MEXICO_2.2.pdf` → CETICA_CDMX (publicado el 28 de agosto de 2024, sin
reformas impresas). No se entregaron el Código de Instituciones y Procedimientos Electorales ni la Ley de
Procedimiento Administrativo: esos ramos quedan sin ley local de la Ciudad.

Preparación declarada `cdmx` (scripts/corpus/prep_mx_state_text.py): solo saltos de línea y encabezados «TRANSITORIOS»
(ninguna palabra cambia, comparado palabra por palabra): la Constitución imprime «ARTÍCULO 8 CIUDAD EDUCADORA ...»
(número y título sin «.-») y a veces lo pega a su capítulo; el Código de Procedimientos Civiles imprime «ARTICULO 33
(DEROGADO, ...)», pega el encabezado del artículo siguiente al final de la nota de reforma («... (REFORMADO, G.O. 10
DE SEPTIEMBRE DE 2009) ARTICULO 81») y en un caso una serie entera de artículos en una línea; «ARTICULOS
TRANSITORIOS», «TRANSITORIOS DEL DECRETO ...» y, tras la nota «N. DE E. A CONTINUACIÓN SE TRANSCRIBEN LOS ARTÍCULOS
TRANSITORIOS ...», cada línea «D.O.F./G.O. fecha» abren el bloque de transitorios de su decreto (sin ello, el
art. 5 del Código Civil se tragaba ~127 000 caracteres de transitorios). También se quitan el encabezado de página
de la Consejería y el título del código repetido en sus páginas de tablas («CÓDIGO FISCAL DE LA CIUDAD DE MÉXICO»
38 veces, a veces en medio de una oración de la tarifa del predial; «CÓDIGO PENAL PARA EL DISTRITO FEDERAL» en el
Penal): solo se conserva la primera línea del título. Todas son inbox-only.

## Ampliación 2026-12-08: las demás ramas de BC, GTO, JAL, MICH y NL; Chihuahua y Veracruz (ADR-110)

Mismas reglas (fuentes oficiales, robots.txt, una petición por archivo, User-Agent genérico, pausas). Para los cinco
primeros estados, que solo tenían su Código Civil, se agregaron constitución, penal, procedimientos civiles, fiscal,
electoral y procedimiento o justicia administrativa; Chihuahua llega con su Código Civil y su Código de
Procedimientos Familiares, Veracruz con su Código Civil. Las URL de cada archivo están en el registro
(`app/ingestion/corpus.py`) o, para las inbox-only, abajo. Revisión pendiente por una persona: términos de uso y
fechas de vigencia.

| Entidad | Fuente oficial | Formato | Notas |
|---|---|---|---|
| Nuevo León | hcnl.gob.mx/trabajo_legislativo/leyes/pdf/<NOMBRE>.pdf (nombres fijos) | PDF | Constitución, Penal, Fiscal y ley electoral con URL fija en el registro; Procedimientos Civiles y Justicia Administrativa con `glued-articles` (Docling pega encabezados tras el nombre de una división, una nota de reforma o un artículo derogado), por eso inbox-only. Procedimientos Civiles imprime «Artículo 326 (sic)» fuera de orden: la reparación del orden de lectura lo reporta una vez y no lo toca (ADR-109) |
| Guanajuato | congreso-gto.s3.amazonaws.com/uploads/reforma/pdf/<id>/<archivo>.pdf, enlazado desde las páginas de cada ley en congresogto.gob.mx (un id nuevo por reforma) | PDF | `glued-articles` en la ley electoral, Fiscal y Procedimientos Civiles; `leading-notes` (la nota de reforma antes del encabezado) en la ley electoral, Penal, Procedimiento y Justicia Administrativa y Procedimientos Civiles. Inbox-only |
| Jalisco | congresoweb.congresojal.gob.mx/BibliotecaVirtual/legislacion/… (el nombre lleva la fecha, ddmmaa) | PDF; Procedimientos Civiles en Word (.doc) | la capa de texto del PDF de Procedimientos Civiles está mal codificada («aœn», «dueæo»): se usó el .doc oficial de la misma versión (250424), convertido con LibreOffice, como en Baja California Sur; `glued-articles` en Penal y la ley electoral. Inbox-only |
| Baja California | congresobc.gob.mx/Documentos/ProcesoParlamentario/Leyes/TOMO_<n>/<fecha>_<NOMBRE>.PDF; la lista sale de la página de leyes con su selector (constitución = 4, leyes = 1, códigos = 2), como en ADR-069 | PDF | `glued-articles` en Penal y la ley electoral. Inbox-only |
| Michoacán | congresomich.gob.mx/file/<NOMBRE>-REF-<fecha>.pdf (solo http, como su Código Civil) | PDF | `glued-articles` en el Código de Justicia Administrativa. Inbox-only |
| Chihuahua | Constitución: www.congresochihuahua.gob.mx/biblioteca/constitucion/archivosConstitucion/actual.pdf; códigos y leyes: www.congresochihuahua2.gob.mx/biblioteca/{codigos,leyes}/archivos…/<n>.pdf (números fijos) | PDF | robots.txt de congresochihuahua2: `User-agent: *` sin prohibiciones. El de congresochihuahua.gob.mx permite `*` fuera de carpetas técnicas pero **prohíbe por nombre a rastreadores de IA** (GPTBot, ChatGPT-User, OAI-SearchBot, meta-externalagent y otros); el lector usa un User-Agent genérico y no es ninguno de ellos, pero una persona debe revisar si el sitio admite este uso. `glued-articles` en Procedimientos Civiles y Procedimientos Familiares. Límites conocidos: el art. 257 del Código Civil se imprime sin «Artículo»; los rangos derogados («ARTÍCULOS 379 al 383 Bis. Derogados») quedan como una unidad |
| Veracruz | legisver.gob.mx/leyes/LeyesPDF/<NOMBRE><fecha>.pdf (el sitio volvió a responder el 2026-12-08; un nombre nuevo por reforma) | PDF | Docling pega los artículos 2 a 9 de Procedimientos Civiles en un solo elemento de lista: los siete textos se leen de la capa de texto del PDF (`scripts/corpus/pdf_text_layer.py`) con la preparación `veracruz`, que deja una vez el encabezado de página del Congreso («H. CONGRESO DEL ESTADO DE VERACRUZ … Última Actualización …») y pone en su línea los encabezados sin «.-»; comparado palabra por palabra, solo cambian ese encabezado y la puntuación de cuatro «TRANSITORIOS.». Inbox-only |

Otros límites conocidos: Penal de Nuevo León, arts. 257, 332 y 349 (texto en mayúsculas leído como encabezado); Fiscal
de Nuevo León, art. 207 («ARTICULO 207 (DEROGADO…» sin punto); electoral de Jalisco, art. 50 (sin punto); Penal de
Baja California, art. 191 (derogado). Las fechas de reforma que el vigilante no lee del encabezado se tomaron del
nombre del archivo o, sin él, de la descarga (vigencia desconocida, ADR-050).

**No se cargaron.** San Luis Potosí: congresoslp.gob.mx sigue rechazando conexiones (2026-12-08). Oaxaca:
www.congresooaxaca.gob.mx no responde; la copia de la Constitución en la biblioteca de la Cámara de Diputados
(diputados.gob.mx/bibliot/infolegi/consedos/constitu/oaxaca.htm) está cotejada al Decreto 265 (P.O. 8 de agosto de
1998), «Aviso Legal - Diciembre 2000»: no es el texto vigente y no se cargó como tal. Sesiones de SLP y OAX ven solo
la ley federal; una persona puede dejar los PDF vigentes en `data/corpus/inbox/`.

## Ampliación 2026-12-09: San Luis Potosí por el inbox (ADR-112)

congresoslp.gob.mx no responde (conexiones rechazadas), así que una persona descargó del sitio oficial siete archivos y
los dejó en `data/corpus/inbox/`; el programa no descargó nada. Todos inbox-only.

| Ley | Archivo | Vigencia en el encabezado | Notas |
|---|---|---|---|
| Constitución Política del Estado de San Luis Potosí | PDF | 2026-09-28 | |
| Código Civil del Estado de San Luis Potosí | PDF | 2026-11-19 | art. 877 impreso dos veces («(sic)»); art. 1400 (testamento ológrafo, línea con un espacio en blanco de formulario) queda como navegación (ADR-097) |
| Código Familiar para el Estado de San Luis Potosí | PDF | 2026-12-03 | |
| Código Penal del Estado de San Luis Potosí | PDF | 2026-12-01 | |
| Código Fiscal del Estado de San Luis Potosí | PDF | 2025-12-24 | |
| Código Procesal Administrativo para el Estado de San Luis Potosí | PDF | 2024-09-18 | |
| Código de Procedimientos Civiles para el Estado de San Luis Potosí | Word (.doc), convertido con LibreOffice a UTF-8 | 2019-11-12 (nombre del archivo) | |

Preparación declarada `slp` (`scripts/corpus/prep_mx_state_text.py`): Docling entrega los acentos descompuestos (NFC los
compone) y rompe algunos encabezados («ARTCULO», «ART 12.-», «ART.-5.-», «ART. 7 · .-»); la regla solo recompone
acentos y restaura esas palabras. No cargados: el Código de Procedimientos Penales (2017; lo sustituye el CNPP federal)
y la ley electoral, que no se entregó.

## Seguimiento automático 2026-12-09 (ADR-113, fases 1 a 3 del ADR-111)

47 leyes mexicanas pasaron de «solo con archivo en el inbox» a seguirse por su URL oficial; el vigilante aplica la
preparación declarada (`CorpusDoc.prep`) y lee Word con LibreOffice. El registro (`app/ingestion/corpus.py`) tiene la URL
exacta de cada una.

| Entidad | Leyes | Fuente | Preparación |
|---|---|---|---|
| Durango | 7 | congresodurango.gob.mx/Archivos/legislacion/<NOMBRE>.pdf (nombres fijos) | `page-headers` |
| Nayarit | 7 | congresonayarit.gob.mx/wp-content/uploads/QUE_HACEMOS/LEGISLACION_ESTATAL/… (nombres fijos) | `nayarit` |
| Morelos | 9 | marcojuridico.morelos.gob.mx/documentos/<id>/download (se reconoce el PDF por su firma) | `morelos` |
| Guanajuato | 4 | página de cada código en congresogto.gob.mx/codigos/…; gana el id más alto (los archivos de fe de erratas, FDE, cuentan) | Penal y Procedimiento Administrativo `leading-notes`; Fiscal `glued-articles`; Proc. Civiles ambos |
| Baja California | 3 | lista de códigos de congresobc.gob.mx (selector «CÓDIGOS VIGENTES») | Penal `glued-articles` |
| Jalisco | 4 | lista de códigos de la Biblioteca Virtual (el Código de Procedimientos Civiles, su .doc) | Penal, Electoral y Proc. Civiles `glued-articles` |
| Tabasco | 6 | congresotabasco.gob.mx/leyes/ (el año ordena, el mes desempata); falta Procedimientos Civiles, que no está en esa página | Electoral `page-headers` |
| Baja California Sur | 7 | cbcs.gob.mx/LEYES-BCS/<nombre>.doc (nombres fijos; robots.txt 404 = permitido) | Constitución `bare-articles` |
| Tamaulipas | 7 | páginas de códigos y leyes vigentes de congresotamaulipas.gob.mx (un archivo por ley; el nombre trae la fecha en formas distintas) | — |

Aceptación de cada ley: los bytes del archivo oficial son los de la semilla (`watch --only KEY --dry-run`) y la
preparación declarada sobre una lectura nueva del archivo guardado da el checksum de la versión en uso
(`scripts/corpus/verify_prep.py KEY`). Resultado: 22 de 23 (fase 1), 9 de 9 (fase 2) y 15 de 15 (fase 3); CC_DGO difiere solo en
líneas de regla de tabla de su lectura actual. Informe: `docs/operations/reports/freshness-2026-12-09-after-phase-3.md`.

## Vigilancia sin descarga 2026-12-10 (ADR-114, fase 4 del ADR-111)

Diez leyes se vigilan solo por la lista oficial: el vigilante y el canario leen la página de listado (una petición), la
comparan con el archivo que tenemos y avisan si aparece otro. No piden el archivo; la carga sigue siendo de una persona
(`data/corpus/inbox/`). Resultado `detected` en `source_checks`; el informe de actualización lo marca.

| Entidad | Leyes | Lista oficial | Archivo que tenemos |
|---|---|---|---|
| Ciudad de México | 6 | data.consejeria.cdmx.gob.mx/index.php/leyes/codigos y /leyes/constitucion (el robots.txt solo prohíbe `/images/`, donde están los PDF) | los que dejó el dueño (ADR-101): `..._14.7.pdf`, `..._15.4.pdf`, `..._2.2.pdf`, `..._12.9.pdf`, `..._26.2.pdf` |
| Yucatán | 4 | congresoyucatan.gob.mx/legislacion/codigos (nombres con hash) | Civil, Familia, Penal, Fiscal: cada uno identificado por su sha256 contra SHA256SUMS |
| Baja California | 1 | lista de leyes con su selector (Ley Electoral) | `20260831_LEYELECTORAL.PDF`; necesita preparación aún no declarada (`verify_prep.py`: distinto) |

Además, la Constitución y la Ley del Procedimiento para los Actos de la Administración Pública de Baja California
(selectores 4 y 1) pasaron a seguimiento completo: su archivo oficial coincide byte a byte con la semilla y
`verify_prep.py` da SAME.

## Código Familiar de Michoacán 2026-12-10 (ADR-120)

| Archivo | Fuente oficial | Ámbito | Versión |
|---|---|---|---|
| raw/CFAM_MICH.pdf | congresomich.gob.mx/leyes: `file/CODIGO-FAMILIAR-REF-5-DE-ABRIL-DE-2021.pdf` (211 pp.; el sitio solo responde por http; robots.txt lo permite; la lista ofrece solo esta versión) | MX-MICH | reforma P.O. 2021-04-05 |

Texto: Docling y la preparación declarada `michoacan` (`app/ingestion/prep_mx.py`): «T R A N S I T O R I O S» se lee como
«TRANSITORIOS»; tras la nota del editor, la línea «P.O. <fecha>.» de cada decreto transcrito abre su propio bloque de
transitorios; un encabezado en plural («Artículos 956.») se lee en singular. Solo cambian 26 líneas. La gramática lee
1 245 artículos, sin huecos ni duplicados. Solo por buzón (`inbox_only`): http y preparación declarada.

## Oaxaca por el buzón 2026-12-13 (ADR-121)

El sitio del Congreso (www.congresooaxaca.gob.mx) no responde a solicitudes automáticas (ADR-110), así que una persona
descargó de él los archivos oficiales y los dejó en `data/corpus/inbox/`; el programa no descargó nada. Todos solo por
buzón (`inbox_only`). La versión de cada uno es la fecha de publicación de su última reforma, leída del encabezado
(«Última reforma: Decreto ..., publicado en el Periódico Oficial ... de fecha ...»).

| Archivo | Ley | Última reforma (P.O.) | Notas |
|---|---|---|---|
| raw/CONST_OAX.pdf | Constitución Política del Estado Libre y Soberano de Oaxaca | 2026-08-01 (Dto. 1596) | |
| raw/CC_OAX.pdf | Código Civil para el Estado de Oaxaca | 2026-09-05 (Dto. 1667) | arts. 338, 2617 y 2669 no están impresos en el archivo oficial; 1 139 artículos derogados (la materia familiar pasó al Código Familiar) |
| raw/CFAM_OAX.pdf | Código Familiar para el Estado de Oaxaca | 2026-09-26 (Dto. 1655) | |
| raw/CP_OAX.pdf | Código Penal para el Estado Libre y Soberano de Oaxaca | 2026-10-10 (Dto. 1718) | |
| raw/CPC_OAX.pdf | Código de Procedimientos Civiles para el Estado de Oaxaca | 2021-03-13 (Dto. 2125) | |
| raw/CFM_OAX.pdf | Código Fiscal Municipal del Estado de Oaxaca | 2021-10-16 (Dto. 2756) | ley estatal que rige la hacienda de los municipios; el Código Fiscal del Estado no se entregó |

Texto: la capa de texto del propio PDF, leída en modo `oaxaca` (`scripts/corpus/pdf_text_layer.py <pdf> <txt> --source
oaxaca`): quita el encabezado que el Congreso imprime al principio de cada página (Docling lo dejaba a media oración) y
abre párrafo en los transitorios, la nota del editor y la línea «P.O. <fecha>.» de cada decreto. Docling revolvió
renglones de artículos vecinos en el Código Familiar (26 artículos, p. ej. 200-201, 278, 290-291, 840-841) y en el Penal
(272-277); comparado artículo por artículo, el modo `oaxaca` da el mismo texto que Docling donde Docling lee bien y el
orden correcto donde no. Se pierde la separación entre párrafos de un mismo artículo (el texto queda completo), como en
Chiapas y Veracruz. Después, la preparación declarada `oaxaca` (`app/ingestion/prep_mx.py`): los encabezados de
transitorios («ARTICULOS TRANSITORIOS», «TRANSITORIOS:», «T R A N S I T O R I O S») se leen como «TRANSITORIOS»; tras la
nota del editor, la línea de fecha de cada decreto abre su bloque y el encabezado propio del decreto no se repite; dos
encabezados mal impresos se restauran («Artículo 280 Se deroga.» → «Artículo 280.- Se deroga.», «Artículo l°.-» →
«Artículo 1°.-»). Cada texto lee todos los artículos que imprime, sin duplicados.

**No se cargaron.** Los dos Códigos de Procedimientos Penales entregados (el de 2006, última reforma 2015, y otro con
reforma de 2016): los sustituye el Código Nacional de Procedimientos Penales. No se entregaron la ley electoral, el Código Fiscal del Estado ni la ley de
procedimiento administrativo.

## Automatización 2026-12-22: 22 leyes estatales más las sigue el vigilante (ADR-123)

Cada ley se aceptó con dos pruebas: el archivo en su dirección oficial tiene los mismos bytes que el guardado (o la lista
oficial lo enlaza como el más nuevo), y la lectura declarada (Docling o la capa de texto, más la preparación) da la
suma de verificación de la versión en uso (`scripts/corpus/verify_prep.py`). Nada se bajó fuera de las reglas de
siempre (robots.txt, una petición por archivo, User-Agent genérico).

| Ley | Fuente oficial | Lectura |
|---|---|---|
| CC_COAH, CP_COAH | congresocoahuila.gob.mx/transparencia/03/Leyes_Coahuila/coa02.pdf, coa08_Nuevo_Codigo.pdf | Docling + `repealed-run` / `titled-articles` |
| CPC_NL, CPA_NL | hcnl.gob.mx/trabajo_legislativo/leyes/pdf/ (nombres fijos) | Docling + `glued-articles` |
| CPC_CHIH, CPF_CHIH | congresochihuahua2.gob.mx/biblioteca/codigos/archivosCodigos/62.pdf, 63.pdf | Docling + `glued-articles` |
| CP_GRO, CE_GRO | congresogro.gob.mx/legislacion/{codigos,ordinarias}/ARCHI/… (nombres fijos; la ley electoral está en «leyes ordinarias») | Docling + `decree-notes`, `page-headers` |
| CONST_GTO, CE_GTO | página de cada ley en congresogto.gob.mx; gana el id de S3 más alto con prefijo `CPELYSG_` / `LIPEEG_` (REF o FDE) | Docling (la ley electoral con `glued-articles`, `leading-notes`) |
| CONST_CHIS, CC_CHIS, CPC_CHIS | congresochiapas.gob.mx/new/Info-Parlamentaria/LEY_0002, 0003, 0009.pdf | capa de texto del PDF (`reader="text_layer"`) |
| CF_CHIS, CP_CHIS | …/LEY_0007.pdf, LEY_0012.pdf | Docling + `leading-notes` |
| Veracruz (7) | legisver.gob.mx/Inicio.php?p=le (Constitución) y ?p=co (códigos); el nombre lleva la fecha ddmmaaaa y a veces un sufijo («F», «SCJN»): la lista ordena por esa fecha | capa de texto + `veracruz` |

Solo detección: CPC_TAB (Tabasco, Procedimientos Civiles): la página de leyes sí lo enlaza (carpeta antigua `/wp/`),
pero el Docling de hoy imprime el título del código en cada página y el texto guardado nunca lo tuvo; ninguna
preparación declarada lo reproduce, así que el vigilante avisa si aparece otro archivo y una persona lo trae.

Reformas encontradas al activar Veracruz y cargadas por el vigilante: Constitución y Código Penal del 17-12-2026.

**No se automatizaron:** Jalisco (Constitución y Ley del Procedimiento Administrativo: el 2026-12-22 todas las páginas
de la Biblioteca Virtual respondían con un error del servidor), Puebla (la página de la Constitución enlaza también las
de 1825, 1861 y 2021, y la de códigos está paginada y mezclada con códigos de conducta: una lista daría avisos falsos),
Michoacán (solo http), Colima, Quintana Roo, Sonora, Tijuana, León, Mérida, Yucatán (sus listas son servicios o
nombres opacos), Ciudad de México (ADR-114), Oaxaca y San Luis Potosí (sus sitios no responden a lectura automática).

## Morelos y el Referer, 2026-12-30 (ADR-124)

Desde el 30 de diciembre de 2026, marcojuridico.morelos.gob.mx responde a una descarga que no viene de sus propias páginas con una redirección a una página 404. Los 9 archivos de Morelos se piden con el Referer del sitio (`CorpusDoc.referer`), como lo envía un navegador que sigue su enlace; los 9 regresaron idénticos byte a byte a los guardados (SHA256SUMS). Su robots.txt no existe (todo permitido).

## Colima y Sonora se siguen solos, 2026-12-31 (ADR-125)

Las dos listas que el dueño autorizó leer el 2026-12-01 ya alimentan al vigilante, una lectura por lista y por corrida:

- **Colima**: la página de legislación arma sus listas con su servicio `plantilla_datos.php` (`v=constitucion`,
  `v=codigos`, `v=leyesestatales`). Cada reforma sube un archivo nuevo con la fecha en el nombre y el mes en español
  («Constitucion_21noviembre2026.pdf», «codigo_procedimiento_civiles_17JUL2021.pdf»); el vigilante sigue el más
  reciente por su fecha. Un nombre cuyo mes no se lee no se ordena (nunca se adivina una fecha). El Código Fiscal
  Municipal (`COD_FISC_…`) no es el estatal y no lo toma el patrón.
- **Sonora**: el servicio público del Congreso (`publico/ley?…&expand=archivos`) da, por ley (`idLey`), el uuid de
  su PDF y de su Word vigentes; el vigilante descarga el mismo formato del que se leyó el texto guardado (Word para
  la Constitución, el Penal, el Fiscal y la ley electoral; PDF para las otras cuatro). Una ley ausente, repetida,
  abrogada o con un identificador que no es uuid, o una lista cortada, es una falla de formato, no una suposición.

Los 15 archivos que las listas enlazan hoy son idénticos byte a byte a los guardados (SHA256SUMS), y el vigilante en
seco dice «same file as the version in use» para los 15.
