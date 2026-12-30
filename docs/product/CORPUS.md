# What is loaded: corpus and coverage

> Technical reference for [Legal AI Assistant](../../README.md).

## What is loaded

The demo corpus is statutes, each loaded with its legal structure: 345 laws in force (259 Mexican, 86 US). The first eight laws came with the
demo; seven state codes were added on 2026-11-28 ([ADR-053](../../docs/engineering/architecture.md)); five federal codes
(ADR-076) and thirteen federal laws of four more branches (ADR-092) on 2026-11-29 and 30; on 2026-12-01 six more Mexican
states, Yucatán and Mérida by branch, and US federal and state law for every branch the Mexican corpus covers (ADR-095);
on 2026-12-02 five more Mexican states, Tijuana and León, and Illinois, Washington and New Mexico, with Arizona's
selection by branch (ADR-096); on 2026-12-06 Durango, Quintana Roo, Colima, Campeche, Guerrero and Puebla by branch
(ADR-097); on 2026-12-07 Tabasco, Hidalgo and Tlaxcala (ADR-098), and Nayarit and Morelos (ADR-100), by branch, and
Mexico City's Constitution and five codes, brought through the inbox by a person (ADR-101); on 2026-12-09 the
remaining branches of Nuevo León, Baja California, Michoacán, Guanajuato and Jalisco, and Chihuahua and Veracruz
(ADR-110), and San Luis Potosí, brought through the inbox (ADR-112).
Sources without a fixed official file are brought through the inbox ([data/corpus/MANIFEST.md](../../data/corpus/MANIFEST.md)).

**Keeping it current.** The reform watcher runs daily (03:00) and follows 170 laws by itself: 122 from a fixed official
URL, 29 from an official listing page that names each new file, 18 approved from the Cámara de Diputados index and
California's bulk archive (ADR-017, 066, 113). Eleven more are watched through a listing whose files may not be fetched
(Mexico City, Yucatán) or need a person: the report says a different file is listed, and a person brings it (ADR-114).
The other 164 move when a person drops the new file in the inbox. `python -m app.ingestion.freshness` lists every law
with its mode and last check, and the doctor warns when a followed law fails or goes unchecked (ADR-111, 115).

| Jurisdiction | Laws |
|---|---|
| Mexico, federal: constitutional, labour, civil, criminal | Constitución Política, Ley Federal del Trabajo, Código Civil Federal, Código Penal Federal |
| Mexico, federal: commercial | Código de Comercio, Ley General de Sociedades Mercantiles, Ley General de Títulos y Operaciones de Crédito |
| Mexico, federal: procedure | Código Nacional de Procedimientos Penales, Código Nacional de Procedimientos Civiles y Familiares, Ley de Amparo, Ley Federal de Procedimiento Contencioso Administrativo, Ley Federal de Procedimiento Administrativo |
| Mexico, federal: immigration | Ley de Migración, Ley sobre Refugiados, Protección Complementaria y Asilo Político, Ley de Nacionalidad |
| Mexico, federal: tax | Código Fiscal de la Federación, Ley del Impuesto sobre la Renta, Ley del Impuesto al Valor Agregado |
| Mexico, federal: electoral | LGIPE, Ley General del Sistema de Medios de Impugnación en Materia Electoral, Ley General de Partidos Políticos, Ley General en Materia de Delitos Electorales |
| Mexico, Aguascalientes / Estado de México / Querétaro / Baja California Sur / Zacatecas / Yucatán (states) | each state's Constitución, Código Civil (and Código Familiar in Zacatecas and Yucatán), Código Penal, Código de Procedimientos Civiles, Código Fiscal (Financiero in the State of Mexico), electoral code or law and, except Aguascalientes, its administrative procedure code or law |
| Mexico, Durango / Quintana Roo / Colima / Campeche / Guerrero / Puebla (states) | each state's Constitución, Código Civil, Código Penal, Código de Procedimientos Civiles (except Quintana Roo, where it was abrogated), Código Fiscal, electoral code or law and its administrative procedure or justice code or law |
| Mexico, Tabasco / Hidalgo / Tlaxcala (states) | each state's Constitución, Código Civil (and Ley para la Familia in Hidalgo), Código Penal, Código de Procedimientos Civiles (and Familiares in Hidalgo), Código Fiscal (Financiero in Tlaxcala), electoral code or law and its administrative procedure or justice law |
| Mexico, Nayarit / Morelos (states) | each state's Constitución, Código Civil (and Código Familiar in Morelos), Código Penal, Código de Procedimientos Civiles / Procesal Civil (and Procesal Familiar in Morelos), Código Fiscal, electoral law or code, and administrative procedure law |
| Mexico, Coahuila / Sinaloa / Chiapas / Sonora / Tamaulipas (states) | each state's Constitución (not Tamaulipas': no link on its Congress' site), Código Civil, family code or law, Código Penal, civil procedure (and family procedure in Coahuila and Sinaloa), Código Fiscal, electoral law and administrative procedure law |
| Mexico, Nuevo León / Baja California / Michoacán / Guanajuato / Jalisco (states) | each state's Constitución, Código Civil, Código Penal, Código de Procedimientos Civiles, Código Fiscal, electoral code or law and administrative procedure or justice code or law |
| Mexico, Chihuahua / Veracruz (states) | each state's Constitución, Código Civil, Código Penal, Código de Procedimientos Civiles (and Familiares in Chihuahua), Código Fiscal, electoral law and administrative procedure code or law |
| Mexico, San Luis Potosí (state) | Constitución, Códigos Civil, Familiar, Penal, de Procedimientos Civiles, Fiscal and Procesal Administrativo, brought through the inbox by a person (its Congress' site refuses connections; ADR-112) |
| Mexico, Oaxaca (state) | nothing: its Congress' site does not answer, and the only reachable copy of its Constitution is a 1998 compilation, not law in force (ADR-110); a session sees federal law only |
| Mexico, Monterrey (municipal) | Reglamento de la Administración Pública Municipal, Reglamento de Justicia Cívica |
| Mexico, Mérida (municipal) | Bando de Policía y Gobierno, Reglamento de Construcciones |
| Mexico, Tijuana (municipal) | Bando de Policía y Gobierno, Reglamento de la Ley de Edificaciones, Reglamento de Justicia |
| Mexico, León (municipal) | Reglamento de Policía y Vialidad, Reglamento de Justicia Cívica, Código Reglamentario de Desarrollo Urbano |
| Mexico, Guadalajara / Pénjamo / La Piedad (municipal) | nothing: Guadalajara's transparency portal answers 404/500, Pénjamo's domain does not resolve, La Piedad's site publishes no regulations |
| Mexico, Ciudad de México | Constitución Política, Códigos Civil, de Procedimientos Civiles, Penal y Fiscal, Código de Ética de la Administración Pública, from the Consejería Jurídica's PDFs, brought through the inbox by a person (its sites refuse automation: robots.txt, TLS; ADR-101) |
| United States, federal | Constitution; U.S. Code Title 8 ch. 12 (immigration), Title 18 Part I (crimes), Title 26 Subtitle A (income taxes), Title 29 (NLRA, FLSA), Title 42 ch. 21 (§§ 1981-1996, Title VII), Title 52 (elections), APA (5 U.S.C. §§ 551-559, 701-706); Federal Rules of Civil and Criminal Procedure and of Evidence |
| United States, California | Constitution; Civil, Family, Penal, Civil Procedure, Commercial, Elections and Labor codes; Revenue and Taxation Code (sales and use, personal income, corporation taxes); Government Code's APA |
| United States, Texas | Constitution; Penal, Family, Civil Practice and Remedies, Business and Commerce, Election and Tax codes; Code of Criminal Procedure; Labor Code Title 2 |
| United States, Florida | Constitution; Florida Statutes by branch: civil, family, crimes, criminal procedure, civil procedure and evidence, commercial, taxation, elections, administrative procedure, immigration enforcement, labor |
| United States, Arizona | Constitution art. II; Arizona Revised Statutes 23-350 to 23-381 (wages) and selected sections of titles 12, 13, 16, 25, 41, 42, 43, 47 and immigration enforcement (the robots.txt asks 120 s per page) |
| United States, Washington | Constitution; Revised Code of Washington title 9A (crimes) and chapters of titles 4, 10, 26, 29A, 34, 49, 62A, 64 and 82 |
| United States, Illinois | Constitution; ILCS: Marriage and Dissolution of Marriage Act, Criminal Code (selected articles), Code of Criminal Procedure, Code of Civil Procedure art. XIII, UCC art. 2, Income Tax Act art. 2, Election Code, Administrative Procedure Act, Minimum Wage Law, Wage Payment and Collection Act, Human Rights Act |
| United States, New Mexico | Constitution; NMSA 1978 chapters 1, 7, 12, 28, 30, 31, 37, 40, 50 and 55 |
| United States, Nevada | nothing: the official site refuses automated downloads (403); a Nevada session is refused |

Selecting Monterrey searches Monterrey, Nuevo León and the federation, and nothing from any other
state ([docs/engineering/jurisdictions.md](../../docs/engineering/jurisdictions.md)). Case law is not loaded.
