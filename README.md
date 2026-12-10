# Legal AI Assistant

[![CI](https://github.com/OctavioPB/Legal_AI_Assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/OctavioPB/Legal_AI_Assistant/actions/workflows/ci.yml)
[![ETL canary](https://github.com/OctavioPB/Legal_AI_Assistant/actions/workflows/etl-canary.yml/badge.svg)](https://github.com/OctavioPB/Legal_AI_Assistant/actions/workflows/etl-canary.yml)
[![License: proprietary](https://img.shields.io/badge/license-proprietary-lightgrey)](LICENSE)
[![Academic review](https://img.shields.io/badge/review-3rd%20edition%20PDF-C8982A)](docs/research/thesis/Thesis-v3.pdf)
[![Architecture decisions](https://img.shields.io/badge/ADRs-94-003366)](docs/engineering/architecture.md)

[![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](app/main.py)
[![PostgreSQL 16 + pgvector](https://img.shields.io/badge/PostgreSQL%2016-pgvector%200.8-4169E1?logo=postgresql&logoColor=white)](docker-compose.yml)
[![Next.js 16](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)](web/package.json)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)](web/tsconfig.json)
[![Ollama: local models](https://img.shields.io/badge/models-local%20%28Ollama%29-1C1C2E?logo=ollama&logoColor=white)](docs/operations/LOCAL_DEMO.md)
[![uv](https://img.shields.io/badge/deps-uv-DE5FE9?logo=uv&logoColor=white)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/badge/lint-ruff-D7FF64?logo=ruff&logoColor=black)](https://docs.astral.sh/ruff/)
[![mypy strict](https://img.shields.io/badge/types-mypy%20strict-2A6DB2)](pyproject.toml)
[![Languages: es-MX, en-US](https://img.shields.io/badge/i18n-es--MX%20%C2%B7%20en--US-27B97C)](web/src)

A legal research assistant for law firms in Mexico and the United States that is built so it
cannot assert law it did not retrieve. Every legal claim in an answer carries a citation that
code has checked against the retrieved text. When the sources do not support an answer, the
system refuses, and the refusal is written by the system, not by the model.

It is multi-tenant (one database, isolation enforced by PostgreSQL row-level security),
bilingual (es-MX / en-US), and the demo runs entirely on one machine with local models.

![A conversation with three citations checked against the statute text](docs/img/conversar.png)

*Every screenshot in this README comes from the running app with sample data: the fictional labor
case E2E-LAB-01 ([docs/evaluation/EVALUACION-E2E.md](docs/evaluation/EVALUACION-E2E.md)) under the Mexican Ley Federal del
Trabajo. The interface is shown in Spanish (es-MX); English (en-US) is one click away in "Ajustes".
Each numbered citation opens the source with the cited passage highlighted.*

**Academic review.** The third edition (31 pages, 30 Nov 2026) covers the 94 decisions with their evidence, the corpus
grown to 33 laws in eight branches, seven evaluation suites with exact intervals, the verification receipt, the interface
rebuilt for lawyers, grading by lawyers inside the product and what none of it proves:
[Thesis-v3.pdf](docs/research/thesis/Thesis-v3.pdf) (English) · [Thesis-v3-esp.pdf](docs/research/thesis/Thesis-v3-esp.pdf) (español); sources in [docs/research/thesis/](docs/research/thesis/).
Earlier editions: second (28 Nov 2026, 64 decisions) [Thesis-v2.pdf](docs/research/thesis/Thesis-v2.pdf) · [Thesis-v2-esp.pdf](docs/research/thesis/Thesis-v2-esp.pdf);
first (18 Nov 2026, 29 decisions) [Thesis.pdf](docs/research/thesis/Thesis.pdf) · [Thesis-esp.pdf](docs/research/thesis/Thesis-esp.pdf).

## Contents

[The contract](#the-contract) · [A tour of the app](#a-tour-of-the-app) · [What is loaded](#what-is-loaded) ·
[Architecture](#architecture) · [Measured results](#measured-results) · [Run it](#run-it) · [Tests](#tests) ·
[Documentation](#documentation) · [Repository map](#repository-map) · [Known limits](#known-limits)

## The contract

| Rule | How it is enforced |
|---|---|
| A legal claim needs a citation to a retrieved fragment | A validator parses every `[cite: ID]` and rejects ids that were not shown to the model in this query. One regeneration, then refusal. |
| Quoted statute text must be verbatim | Quotations are compared with the cited fragment after folding accents, case and whitespace. |
| No answer without evidence | A calibrated threshold on the rerank score refuses before any model call. |
| The model never verifies itself | Refusal text, citation existence, quotation checks and coverage are code. |
| One firm never sees another firm's data | Row-level security with `FORCE`, fail-closed policies, and a test that seeds two firms with overlapping content. |
| A jurisdiction never leaks into another | A SQL pre-filter built in one function from a closed catalog. Selecting a municipality adds its state and the federation, never a sibling. |

## A tour of the app

The side rail has five entries: **Inicio**, **Mis asuntos**, **Boletín** (reforms and news, with a count of the
reform alerts that touch the user's work), **Biblioteca** (laws, the firm's documents, comparisons across states)
and **Revisar un escrito**, plus **Ajustes**. A search-or-ask bar sits at the top of every page. The three
workspaces (**Conversar**, **Investigación**, **Argumentar**) are reached from the start page, a matter or the bar.
The design rules are in [docs/design/Brand.md](docs/design/Brand.md) (v4, ADR-093).

### Entry page

![The entry page: what is checked, beside the sign-in form](docs/img/entrada.png)

Before asking for a password, the page says what the product proves: every citation is checked against the text of
the law before it is shown, the law in force is checked every night, and the client's files do not leave the firm.

### Start page

![The start page: one box with three modes](docs/img/home.png)

One box with three modes: **Respuesta breve** (a short answer with sources, follow-ups allowed),
**Investigación a fondo** (a research file) and **Preparar un caso** (sparring). Under the box, the
scope is stated in one line before anything is sent ("Federal (México) · General · solo normas
vigentes"); "Cambiar" unfolds the jurisdiction, profile and vigencia selectors, which come from a
closed catalog, never from free text. Matter and model are folded under "Más opciones". Below, six
situations in plain words ("Tengo una pregunta de ley", "Revisar un escrito antes de presentarlo"...), the
user's matters as folders and recent work.

### The Ctrl K bar

![The bar: "art 47 lft" offers the article itself](docs/img/comando.png)

Typing a law and an article ("art 47 lft") opens it in the navigator; matters and actions are found by typing too,
and anything else becomes a question.

### Conversar

![The source dialog, open on the cited passage](docs/img/source-viewer.png)

Questions with follow-ups, kept in a history on the left. An answer reads as a memorandum with its own
sources in the margin (number, citation, excerpt and any notice), and a strip says how many of its
citations were checked against the statute text ("✓ 3 de 3 citas comprobadas contra el texto de la ley ·
¿Por qué confiar?"). "Abrir texto completo" or a numbered mark opens the source dialog above: the breadcrumb, the document, the version and whether it is in
force, the stable identifier (`MX-FED-LFT-ART51-v2026.11`), and the full article with the cited
passage highlighted. "Guardar en asunto" files it in a matter.

Rules that shape it: every message is searched as written, and earlier citations are carried forward
only into the remaining context budget (ADR-009, ADR-016). Jurisdiction, profile and model are fixed
when the conversation starts; changing them is a new conversation, never an inference.

### The verification receipt

![The receipt of an answer: what was checked, what is re-checked now, and what code does not verify](docs/img/constancia.png)

"¿Por qué confiar?" opens the answer's receipt (ADR-081): what was checked when it answered (model, attempts,
fragments), what code re-checks **now** (every citation still resolves; every quotation appears verbatim in the whole
cited article), the status today of each source (in force, or amended and where it leads), and, always, what code does
**not** verify: that a paraphrase says what its source says, that the law applies to the facts, that nothing is missing.
It never shows a score. "Copiar constancia" copies it, and a research file prints it with the PDF.

### Lawyers grade answers

![The grading form under an answer: three closed questions and a note](docs/img/calificar.png)

Under each stored answer a lawyer can answer the three questions code cannot (yes / partly / no) and add a note
(ADR-094). One answer in five is invited, the same ones for every reviewer, so agreement between two lawyers can be
measured. Grades are as private as their conversation; each lawyer downloads their own from "Ajustes" and hands the file
over, and `evals.reviews` turns the files into rates with exact intervals, Cohen's kappa and candidate golden cases in
the lawyer's own words.

### Investigación

![A research file with a verified answer](docs/img/investigacion.png)

A structured research file for a question: *Planteamiento*, *Marco normativo*, *Criterios*,
*Análisis* and *Fuentes citadas*, exportable to PDF. Sentences the model adds that the sources do not
support are not hidden and are not styled as citations: they appear in a purple block, "Análisis del
asistente — sin respaldo normativo", and the header counts them next to the verified citations.

### Argumentar

![Argumentar: the case, the user's argument and the strengthened version with checked citations](docs/img/argumentar.png)

Sparring against opposing counsel. A case holds the facts, the side the user represents (a closed
list: actora, demandada, defensa, acusación, tercero interesado) and the claim. Each round, the user
writes an argument and chooses **Enviar a la contraparte** (the opposing counsel's attack) or
**Fortalecer mi argumento** (the same argument reinforced with the sources). The screenshot shows a
strengthened round: three citations checked against the text, and the strategy section set apart in
purple as reasoning without normative support. Legal assertions need a citation; strategic reasoning must
be marked `[razonamiento estratégico]`, and an unmarked uncited sentence fails validation (ADR-016,
ADR-021). The opposing counsel speaks in its own voice and colour, so it never reads like the user's argument.
**Debatir** runs up to three automatic rounds (attack, then strengthen), each validated like any answer and shown as
it finishes; a refused step or a repeated argument stops the debate by code (ADR-058).

### Biblioteca: Leyes, Documentos del despacho, Comparar estados

![The navigator, open on article 47 of the Ley Federal del Trabajo](docs/img/leyes.png)

Browse each loaded law by its structure (título, capítulo, artículo), jump to an article by number,
and read it as published. Versions can be compared: what an amendment added and removed is marked
with text, not colour alone. The model is not involved; browsing a law is an explicit choice of that
law and never widens a conversation's scope. "Comparar estados" answers one question once per chosen
jurisdiction, each column with its own retrieval and validation, so no column can cite another state (ADR-057, 061).

### Revisar un escrito

![The verifier: each citation of a brief with its status](docs/img/verificar.png)

Paste a brief or upload a PDF and get one finding per citation: does the article exist, is it in
force (*Vigente* / *No vigente* / *Ley no cargada*), and does the quoted text match the law verbatim
(*La cita textual coincide* / *NO coincide*). A law taken from context instead of being named next to
the reference is flagged for the lawyer to confirm. The checks are code, with no model judge. The
brief is processed in memory and **not stored**: only the report is kept, with references and
statuses but not the brief's text (ADR-019). The page above is the stored report of the E2E case's
complaint, which has errors seeded on purpose.

### Asuntos (matters)

![A matter as a case file: its cover and divider tabs](docs/img/asuntos.png)

A matter gathers the work of one client file: conversations from the three workspaces, verified
briefs, the firm's documents, saved sources and notes. It is visible only to its owner and the
members the owner adds from the firm, and that rule is enforced in the database by row-level security,
not only in the interface (ADR-018). The matter reads as a case file: a cover with the facts, and divider tabs
(*Trabajo*, *Ley citada y vínculos*, *Notas*, *Hoja clave e impacto*, *Personas*). Starting a conversation from the
matter keeps it inside the matter.

**Vínculos con la ley and search.** A member can tie a clause of one of the matter's documents (the employment
contract, the dismissal letter) to an article or fracción, with a note; the link is the lawyer's statement, never the
model's, and a reform of the linked unit raises an alert (ADR-084, 085). "Buscar en el asunto", and "Buscar en todos mis
asuntos" on the list, find words across documents, notes, links, saved law and delivered answers with PostgreSQL full
text, without the model (ADR-086, 090).

**Hoja de puntos clave (key-points sheet).** From the matter's page the model writes a one-page sheet
for a hearing or trial, with four sections: *Puntos clave*, *Riesgos*, *Preguntas para el cliente* and
*Temas a revisar*. `/asuntos/hoja` prints it on one letter page ("Guardar como PDF"). It is verified like
an answer: it can cite only sources the matter already cited, every legal point is checked against its
text, and the questions for the client and the topics to review are marked as the assistant's own
reasoning, without normative support. If a point cannot be verified, the system refuses instead of
delivering a sheet, as in the screenshot above ("Sin hoja: el sistema la rechazó"). That is the
contract working, and it also means the sheet is refused often with the local model (ADR-028). No
screenshot of a delivered sheet is included for that reason.

### Documentos (the firm's own documents)

![The firm's documents: upload form and a ready contract](docs/img/documentos.png)

Upload a contract, a dismissal letter, a ruling or a law that is not loaded, typed from a closed catalog of 20
kinds across labour, family, criminal and commercial practice (ADR-084), (PDF with a text layer, Word or
plain text, up to 25 MB; scanned pages are read by OCR) and it becomes citable like any statute. The original file is never stored:
it is read in memory and only its text is kept, split into citable parts ("Listo · 11 partes
citables"). A document filed under a matter is invisible to colleagues outside it. It is filed under
a jurisdiction from the same closed catalog, and "Preguntar sobre este documento" opens a
conversation in its matter (ADR-025).

### Boletín: Reformas and Noticias

![Reform watcher: affected work and the registered reforms](docs/img/reformas.png)

A scheduled job reads the official sources, loads a changed law as a **new version** (the old one is
kept, never deleted) and records what changed per citable unit. *Reformas* shows the user's work that
cites amended text, the registered reforms dated by their publication, and the last check of every source, including
one that refused the automatic download (it is noted and never evaded). Laws found in official indexes that are not
loaded yet are listed too; loading one is an operator decision (ADR-017, ADR-026). A read-only canary on GitHub checks
every source daily (ADR-029).

![A reform opened on what changed, unit by unit](docs/img/reforma-cambio.png)

"Ver qué cambió" lists each unit the reform amended, added or repealed, with a link to the version in force.

![The legal news feed, split by country](docs/img/noticias.png)

*Noticias*: up to 30 items per country (México, Estados Unidos) about legislative changes, Supreme Court releases and
press notes. Items are chosen by fixed rules (official source first, legal terms from a closed catalog, recency), not by
the model, and each one is shown in its source's own words with a "Por qué aparece" line and a link to the source. Press
is labelled as press and is never a source of an answer (ADR-027, ADR-082).

### The firm's users and the office network

![The firm administrator's users page](docs/img/usuarios.png)

The operator creates each firm with one administrator and the seats of its plan (ADR-071-074). The administrator adds
members, disables them (their sessions end at once, their work is kept) and issues a new password shown once to hand
over in person. LAN mode (off by default) lets paired phones and tablets on the office network use the app through a
separate gateway; the API, the database and the models stay on loopback, and pairing is done at the PC only (ADR-083,
088).

### Dark theme and phone

<table>
  <tr>
    <td><img src="docs/img/conversar-dark.png" alt="Conversar in the dark theme"></td>
    <td width="260"><img src="docs/img/phone-home.png" alt="The start page on a phone"></td>
  </tr>
</table>

Light and dark themes, and a layout that works at phone width. The browser checks (accessibility with
axe in both themes, keyboard operation, content security policy, es-MX and en-US) run in CI.

## What is loaded

The demo corpus is statutes, each loaded with its legal structure: 345 laws in force (259 Mexican, 86 US). The first eight laws came with the
demo; seven state codes were added on 2026-11-28 ([ADR-053](docs/engineering/architecture.md)); five federal codes
(ADR-076) and thirteen federal laws of four more branches (ADR-092) on 2026-11-29 and 30; on 2026-12-01 six more Mexican
states, Yucatán and Mérida by branch, and US federal and state law for every branch the Mexican corpus covers (ADR-095);
on 2026-12-02 five more Mexican states, Tijuana and León, and Illinois, Washington and New Mexico, with Arizona's
selection by branch (ADR-096); on 2026-12-06 Durango, Quintana Roo, Colima, Campeche, Guerrero and Puebla by branch
(ADR-097); on 2026-12-07 Tabasco, Hidalgo and Tlaxcala (ADR-098), and Nayarit and Morelos (ADR-100), by branch, and
Mexico City's Constitution and five codes, brought through the inbox by a person (ADR-101); on 2026-12-09 the
remaining branches of Nuevo León, Baja California, Michoacán, Guanajuato and Jalisco, and Chihuahua and Veracruz
(ADR-110), and San Luis Potosí, brought through the inbox (ADR-112).
Sources without a fixed official file are brought through the inbox ([data/corpus/MANIFEST.md](data/corpus/MANIFEST.md)).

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
state ([docs/engineering/jurisdictions.md](docs/engineering/jurisdictions.md)). Case law is not loaded.

## Architecture

```mermaid
flowchart TD
    UI[Next.js web app] -->|JWT| API[FastAPI]
    API --> ANCHOR[Transaction anchor:<br/>tenant + user]
    ANCHOR --> PRED[Jurisdiction and matter<br/>predicate, SQL]
    PRED --> SEARCH[Hybrid search:<br/>vectors + full text, RRF]
    SEARCH --> RERANK[Rerank]
    RERANK --> GATE{Score above<br/>threshold?}
    GATE -->|no| REFUSE[System refusal]
    GATE -->|yes| CTX[Expand to article,<br/>list citable units]
    CTX --> PROMPT[Versioned prompt layers]
    PROMPT --> LLM[Model profile:<br/>local or remote opt-in]
    LLM --> VAL{Citation validator}
    VAL -->|fails twice| REFUSE
    VAL -->|passes| ANSWER[Answer with citations]
    REFUSE --> AUDIT[(Audit log)]
    ANSWER --> AUDIT
    PG[(PostgreSQL 16:<br/>rows, pgvector, tsvector,<br/>one RLS perimeter)] --- SEARCH
    PG --- CTX
```

The order is fixed: the predicate runs before vector search, the validator after generation.

| Decision | Reason | Record |
|---|---|---|
| One PostgreSQL holds rows, vectors and full text | A second store is a second isolation boundary to keep in sync | ADR-001 |
| Chunks follow legal structure, not token windows | The citation unit (fracción) and the context unit (article) are different on purpose | `docs/engineering/rag.md` |
| Hybrid search | "art. 123 apartado B" is a lexical signal that embeddings blur | ADR-022 |
| Refusal is a system action | Asked to decline in its own words, a model explains and then answers anyway | ADR-007 |
| The demo is fully local | Privileged material does not leave the machine | ADR-014 |
| Strict citation coverage | An uncited legal sentence does not reach the user, at the cost of some refusals | ADR-015 |
| The model is chosen per conversation from a closed catalog | Gemma (default) and Qwen run locally; Claude is remote and a firm opt-in | ADR-024 |
| A re-chunked corpus is built aside and switched in | Vectors and chunks of different versions are never mixed; a switch and a rollback are one transaction each | ADR-006 |
| A citation to a decree must match what the decree's list says | A real decree can be cited for a change it did not make; code reads its list of reformed, added and repealed articles | ADR-051 |

All 94 decisions, with the options considered and the measurements behind them, are in
[docs/engineering/architecture.md](docs/engineering/architecture.md). The full design is in
[docs/architecture/LegalAI-System-Architecture.md](docs/architecture/LegalAI-System-Architecture.md), which opens with
a table of where the build departs from it.

## Measured results

Seventeen golden suites, local models (the three columns below; the state suites are reported in their ADRs); the run records are in `evals/runs/`. In brackets, the exact 95 %
(Clopper-Pearson) interval: `uv run python -m evals.run --intervals <run>` (ADR-032).

| Metric | Main suite, Gemma 4 26B (default), 2026-12-09 | Branches suite (amparo, administrative, immigration, tax, electoral), 2026-11-30 | Main suite, Qwen 3 4B, 2026-11-09 |
|---|---|---|---|
| Recall (gold in the context) | 22 of 22 [85–100 %] | 16 of 19 [60–97 %] | 20 of 20 [83–100 %] |
| Jurisdiction leakage | 0 of 25 [0–14 %] | 0 of 21 [0–16 %] | 0 of 25 [0–14 %] |
| Citation precision | 57 of 57 [94–100 %] | 67 of 67 [95–100 %] | 4 of 4 [40–100 %] |
| Correct refusals | 3 of 3 [29–100 %] | 2 of 2 [16–100 %] | 5 of 5 [48–100 %] |
| False refusals | 1 of 22 [0–23 %] | 1 of 19 [0–26 %] | 17 of 20 [62–97 %] |
| Median time per answered case | 66 s | 20 s | 19 s |

The main-suite column is `golden-20261209T044547Z-adr109-golden_v2-full`, the configuration in production: index
generation 8 (ADR-006, 102), `conversar@v2` (ADR-109), typed records with `dossier_builder_typed@v2` (ADR-033), five
fragments of context (ADR-042) and the state's own law first (ADR-054 B). It has 22 answer cases since gd2-018 (income
tax, ADR-092) and gd2-019 (California privacy, ADR-095) became answerable as their laws were loaded. Its median time is
twice the 31 s of 2026-11-30 and its median retrieval was 7.8 s, against the 0.6 s measured in ADR-041: that run looks
slowed by the models being swapped in and out of memory, and it has not been re-measured. The branches column is
`golden-20261201T005918Z-adr092-branches-full`. The states suite answered 21 of 21 with 0
leakage before the corpus grew on 2026-12-01 and 19 of 21 after it (ADR-095), the federal-codes suite 8 of 9 with 26 of 26 valid citations, and the temporal track 4 of 4. The Qwen column was
measured on an earlier index and free text, and has not been re-run.

Read these with their limits:

- **The cases were drafted with AI and no lawyer has reviewed them.** Until that review, no
  release gate counts. A set written from the corpus inherits its vocabulary and overstates
  performance.
- **One case moves a rate by 4 to 5 points, and the intervals are wide.** "0 leaks in 25 cases" only bounds the
  leakage rate below 14 %; bounding it below 1 % from tests alone takes about 300 cases with none. `--compare`
  calls a change an improvement only when an exact McNemar test on the flipped cases gives p < 0.05.
- **Citation precision is 1.00 by construction** (the validator rejects everything else). It
  proves provenance, not that a paraphrase is faithful. That check is still human.
- The remote Claude profile has not been measured.
- **Lawyers can now grade answers inside the product** (ADR-094), which is how these rates are meant to move from
  "drafted by AI" to "graded by lawyers"; no grade exists yet.

**End-to-end case for lawyer review** ([docs/evaluation/EVALUACION-E2E.md](docs/evaluation/EVALUACION-E2E.md)). A fictional
labor case under Mexican law (a pregnant worker dismissed verbally, without written notice) run through
every tool with the local model, then packaged for a practising lawyer to grade each answer against the
full text of every cited article. First run, 2026-11-17: 8 of 9 answers delivered; the brief verifier
caught every seeded error and one the team made by accident; the key-points sheet was refused (the
model cited units it was not shown). Reading the answers showed several citations to real articles that
do not apply to the case (for example a two-year limitation period where the law gives two months).
The validator cannot catch these: it proves provenance, not legal fit. The lawyer's review is pending.

Two changes worth reading as examples of the method:

- **ADR-022.** Explicit references are resolved by a citation grammar instead of ranked.
  Recall@8 went from 0.90 to 1.00 with no case worse. Two plausible alternatives were measured
  and rejected.
- **ADR-023.** Found by reading a review sheet, not by a metric: an answer cited the right id
  and paraphrased the neighbouring section. The context unit became the apartado.
- **ADR-052.** A parsing fix made one question ("¿qué establece actualmente el artículo 15-C?") go from
  answered to refused. Sending the model its real prompt with one thing changed at a time showed why: the
  correct fragment opened with a long multi-law decree title. Decree headings became hidden units, the decree's
  date moved into the citation, and the question was answered 4 of 4 times with no other case worse.

## Run it

Requirements: Docker, [uv](https://docs.astral.sh/uv/), Node 22 and
[Ollama](https://ollama.com) with `bge-m3`, `gemma4:26b-a4b-it-qat` and
`qwen3:4b-instruct-2507-q4_K_M`.

On Windows, one command installs what is missing (it asks first), migrates, seeds the
corpus, creates a demo user and opens the app:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev-up.ps1
```

By hand, on any system:

```bash
docker compose up -d postgres redis
uv sync
uv run alembic upgrade head
uv run python -m app.ingestion.seed        # about 9 minutes on CPU
uv run python -m app.demo                  # prints the demo password once
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
cd web && npm install && npm run build && npx next start -H 127.0.0.1 -p 3100
```

Everything binds to `127.0.0.1`. Details and troubleshooting:
[docs/operations/LOCAL_DEMO.md](docs/operations/LOCAL_DEMO.md).

**Regenerate the screenshots** with the app running and the demo account created:
`cd web && node e2e/readme-shots.mjs ../docs/img` (it reads `.demo-credentials`, which is never committed,
makes no model call, and fills in the grading form without saving it).

## Tests

```bash
uv run pytest                                  # needs Postgres; an unreachable database fails, never skips
uv run pytest tests/tenancy/test_tenant_isolation.py   # the cross-tenant leak test
uv run ruff check && uv run mypy app
uv run python -m app.doctor                    # invariants as checks: roles, RLS, extensions, pinned models
uv run python -m evals.run --suite golden      # required before any prompt, chunker or retrieval change
cd web && npm test && npx tsc --noEmit
```

Tests run with network sockets disabled except loopback; the model, embedder and reranker
are fakes. Row-level security is tested against a real PostgreSQL built by the real
migrations, with the production roles. CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs
lint, types, the whole backend suite on a real PostgreSQL, the web guards, a production build and the
browser checks on every pull request. A daily read-only canary
([.github/workflows/etl-canary.yml](.github/workflows/etl-canary.yml)) checks every official and news source.

## Documentation

An index of every document, by topic, is in [docs/README.md](docs/README.md). How to set up, test and
contribute: [CONTRIBUTING.md](CONTRIBUTING.md).

| Document | What it is |
|---|---|
| [docs/research/thesis/Thesis-v3.pdf](docs/research/thesis/Thesis-v3.pdf) | Academic review, third edition (31 pages): 94 decisions, 33 laws in eight branches, seven suites with exact intervals, the verification receipt, the interface rebuilt for lawyers, grading by lawyers, a gateway defect the tests could not see, threats to validity |
| [docs/research/thesis/Thesis-v3-esp.pdf](docs/research/thesis/Thesis-v3-esp.pdf) | The third edition in Spanish |
| [docs/research/thesis/Thesis-v2.pdf](docs/research/thesis/Thesis-v2.pdf) | Academic review, second edition (27 pages): 64 decisions, 15 laws, five suites with exact intervals, agent features, a live data defect traced and fixed, threats to validity |
| [docs/research/thesis/Thesis-v2-esp.pdf](docs/research/thesis/Thesis-v2-esp.pdf) | The second edition in Spanish |
| [docs/research/thesis/Thesis.pdf](docs/research/thesis/Thesis.pdf) | Academic review, first edition (22 pages): context, business value, engineering, the 29 decisions and their evidence, evaluation, an end-to-end case and an honest conclusion on the project's value |
| [docs/research/thesis/Thesis-esp.pdf](docs/research/thesis/Thesis-esp.pdf) | The first edition in Spanish |
| [docs/product/PITCH.md](docs/product/PITCH.md) | The problem, the solution, why it can be trusted, the engineering spec and the current state |
| [docs/architecture/LegalAI-System-Architecture.md](docs/architecture/LegalAI-System-Architecture.md) | The full design blueprint: data model, multi-tenancy, retrieval, prompts, validation. Opens with where the build departs from it |
| [docs/engineering/architecture.md](docs/engineering/architecture.md) | Component map and the append-only log of the 94 architecture decisions (ADR) |
| [docs/engineering/DEVELOPMENT.md](docs/engineering/DEVELOPMENT.md) | The non-negotiable invariants, every command, and the per-session workflow |
| [docs/engineering/rag.md](docs/engineering/rag.md) | Chunker rules, retrieval defaults, and the citation validator specification |
| [docs/engineering/multi-tenancy.md](docs/engineering/multi-tenancy.md) | Row-level-security policies, roles, anchors and the tenant isolation test |
| [docs/engineering/jurisdictions.md](docs/engineering/jurisdictions.md) | Jurisdiction catalog semantics and the predicate builder contract |
| [docs/engineering/prompts.md](docs/engineering/prompts.md) | Prompt layers, versioning, pinning and injection rules |
| [docs/engineering/style.md](docs/engineering/style.md) | Code, test and i18n conventions |
| [docs/planning/PLAN.md](docs/planning/PLAN.md) | Workstreams and tasks from zero to demo, with a dated log of what was done |
| [docs/evaluation/EVALUACION-E2E.md](docs/evaluation/EVALUACION-E2E.md) | The end-to-end labor case and how a lawyer reviews it |
| [evals/e2e/README.md](evals/e2e/README.md) | How to run an end-to-end case and build the review packet |
| [evals/golden/README.md](evals/golden/README.md) | The golden set: schema, status and commands |
| [docs/operations/LOCAL_DEMO.md](docs/operations/LOCAL_DEMO.md) | Running the demo on one machine, with troubleshooting |
| [docs/design/Brand.md](docs/design/Brand.md) | The source of truth for the interface: colour, type, components, screens |
| [docs/research/RESEARCH.md](docs/research/RESEARCH.md) | Techniques proposed to close the review's weaknesses (applicability, faithfulness, calibrated refusal, statistics, retrieval, value study) to improve speed and precision, and to retrieve the law as of a date, with sources and ADR-031 to ADR-050 |
| [docs/planning/ROADMAP.md](docs/planning/ROADMAP.md) | Future work in three horizons, and the anti-roadmap of what will not be built |
| [docs/research/lessons-from-library-rag.md](docs/research/lessons-from-library-rag.md) | Lessons imported from the sibling project, and what was deliberately not imported |
| [docs/engineering/procedures/](docs/engineering/procedures/) | Working procedures: eval runner, prompt lab, decision records, legal chunking, onboarding a jurisdiction, running the golden suite |
| [LICENSE](LICENSE) | Proprietary, all rights reserved |

The engineering rules, the decision log and the procedures live in `docs/engineering/`. A coding agent's own
`.claude/` folder is local and not versioned; `python scripts/sync_agent_docs.py` copies these files into it
(`--check` reports a stale copy).

All documents are in English, except the Spanish edition of the review. Spanish legal terms of art (artículo, fracción, apartado, asunto, tesis), the
labels of the interface and the text of the fictional case are kept in Spanish, because that is what the product
and the law use.

## Repository map

```text
app/                    the backend (Python 3.12, FastAPI); run from the repo root, never installed
  api/                  thin routers: auth, session validation, delegation (no business logic)
  rag/                  jurisdiction predicate, hybrid search, fusion, rerank, tau gate, context assembly
  validation/           citation parser, verbatim / coverage / decree-list checks, typed records, regeneration loop
  prompts/              versioned prompt layers (core, workflow, persona, session), pinned by hash in manifest.yaml
  orchestration/        model profiles, pinned model ids, LLM clients behind task aliases
  chat/                 the conversation turn, key-points sheet, impact notes, verification receipt
  agents/               code-orchestrated pipelines: comparisons, background runs, debates, planner (off)
  ingestion/            parser, legal grammars, chunker, embedder, reform watcher, canary, firm documents
  corpus/               reading the corpus without a model: reform lineage, the brief verifier's grammar, regimes
  news/                 the legal news feed: sources, fixed-rule scoring, pipeline
  db/                   SQLAlchemy models, RLS policy templates, Alembic migrations
  tenancy/              firms, seats and accounts; the registry of tenant data stores (offboarding)
  lan/                  LAN mode: the gateway and paired devices
  observability/ ops/   traces; ADR tripwires as alerts
  storage/              object storage keyed by tenant
  main.py settings.py   the API app; typed settings validated at startup
  doctor.py             executable invariants (python -m app.doctor)
  accounts.py demo.py   operator commands: firms and users; the demo account
tests/                  pytest, one package per area of app/ (api, rag, validation, ingestion, reforms, db,
                        tenancy, ...) plus shared fakes and fixtures; see CONTRIBUTING.md
evals/                  golden suites, probe sets, tau calibration, replay, review sheets, end-to-end cases;
  runs/                 run records cited by the decision log (most runs are scratch and ignored)
web/                    Next.js app: src/, unit guards (tests/), browser checks and screenshot script (e2e/)
docs/                   documentation by topic; index in docs/README.md
  engineering/          the rules, the decision log (ADR) and the procedures: the tracked source of the
                        agent's local .claude/ copy (scripts/sync_agent_docs.py)
scripts/                developer tools (dev-up.ps1, sync_agent_docs.py, mutation_check.py);
  corpus/               extraction and declared preparation of official texts; see scripts/README.md
  embed_adapt/          the embedder-adaptation experiment of ADR-046 (rejected, kept to re-test)
config/                 pinned models, measurements, the calibrated tau
data/corpus/            MANIFEST.md and SHA256SUMS of the official sources (the texts themselves are not committed)
docker/initdb/          database roles and extensions created at first start
docker-compose.yml      PostgreSQL 16 + pgvector and Redis, loopback only
Iniciar / Detener Legal AI.cmd   double-click launchers for non-technical users (wrap scripts/dev-up.ps1)
```

## Known limits

- Scanned PDF pages are read by OCR (Tesseract, on the machine). A page read with low confidence is left out and
  reported, never cited; OCR text can still contain a misread word, and the source viewer says the text came from OCR.
  The brief verifier does not read scans yet.
- Case law is not loaded; the corpus is statutes (regulations only for four municipalities). 164 of the 345 laws are
  updated only when a person brings the new file (see "Keeping it current"); Oaxaca has no law of its own loaded.
- An answer takes half a minute to a minute with the local 26B model on an 8 GB GPU: 20-31 s median over the
  answered cases of the golden runs of 2026-11-30, 66 s in the main run of 2026-12-09 (see Measured results),
  28 s on four short cases with `OLLAMA_MAX_LOADED_MODELS=3` (ADR-041; 61 s without it), longer when it regenerates.
- The refusal threshold was calibrated on statute text with AI-drafted probe sets; a question about a
  firm's own contract fell just under it in the end-to-end case. The same threshold gives the same rates on
  the current index (ADR-007), and requiring a second fragment above it separates worse.
- A citation can be real and verified yet point to an article that does not govern the case. Only a
  lawyer's review catches that today ([docs/evaluation/EVALUACION-E2E.md](docs/evaluation/EVALUACION-E2E.md)). Code catches two
  narrow cases: an LFT article from a special or collective regime cited for an ordinary relationship
  (ADR-031, a warning), and a decree credited with a change its own list does not make (ADR-051).
- Rebuilding the index after a chunker change takes about an hour on this machine for ~376 000 chunks, reusing
  the vectors of unchanged text (ADR-006, 102); on Windows the embedder can run out of local sockets, and the
  rebuild waits and retries.
- A conversation can read the law as of the date of the facts (ADR-050), but only 109 of the 345 laws have a known
  start of validity (read from each file's reform header), and older versions are rarely loaded, so most dated
  questions are refused with that reason rather than answered from today's text.
- The key-points sheet is refused some of the time: it only delivers when every point verifies against
  the matter's sources.
- Designed but not built: Celery workers, a deployed LiteLLM proxy, tracing, an NLI judge, billing and per-plan features.
- LAN mode is plain HTTP: acceptable on a private office network, not on a shared one.

This is a research tool for lawyers. It does not replace professional judgment.

## Author

Octavio Pérez Bravo, Data & AI Strategy Architect.

## License

Proprietary, all rights reserved ([LICENSE](LICENSE)). Any use of the application and any copy of the
code, in whole or in part, needs the author's prior written approval. The software is provided as is,
without warranty, and its output is not legal advice.
