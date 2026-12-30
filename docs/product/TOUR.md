# A tour of the app

> Technical reference for [Legal AI Assistant](../../README.md).

## A tour of the app

The side rail has five entries: **Inicio**, **Mis asuntos**, **Boletín** (reforms and news, with a count of the
reform alerts that touch the user's work), **Biblioteca** (laws, the firm's documents, comparisons across states)
and **Revisar un escrito**, plus **Ajustes**. A search-or-ask bar sits at the top of every page. The three
workspaces (**Conversar**, **Investigación**, **Argumentar**) are reached from the start page, a matter or the bar.
The design rules are in [docs/design/Brand.md](../../docs/design/Brand.md) (v4, ADR-093).

### Entry page

![The entry page: what is checked, beside the sign-in form](../../docs/img/entrada.png)

Before asking for a password, the page says what the product proves: every citation is checked against the text of
the law before it is shown, the law in force is checked every night, and the client's files do not leave the firm.

### Start page

![The start page: one box with three modes](../../docs/img/home.png)

One box with three modes: **Respuesta breve** (a short answer with sources, follow-ups allowed),
**Investigación a fondo** (a research file) and **Preparar un caso** (sparring). Under the box, the
scope is stated in one line before anything is sent ("Federal (México) · General · solo normas
vigentes"); "Cambiar" unfolds the jurisdiction, profile and vigencia selectors, which come from a
closed catalog, never from free text. Matter and model are folded under "Más opciones". Below, six
situations in plain words ("Tengo una pregunta de ley", "Revisar un escrito antes de presentarlo"...), the
user's matters as folders and recent work.

### The Ctrl K bar

![The bar: "art 47 lft" offers the article itself](../../docs/img/comando.png)

Typing a law and an article ("art 47 lft") opens it in the navigator; matters and actions are found by typing too,
and anything else becomes a question.

### Conversar

![The source dialog, open on the cited passage](../../docs/img/source-viewer.png)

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

![The receipt of an answer: what was checked, what is re-checked now, and what code does not verify](../../docs/img/constancia.png)

"¿Por qué confiar?" opens the answer's receipt (ADR-081): what was checked when it answered (model, attempts,
fragments), what code re-checks **now** (every citation still resolves; every quotation appears verbatim in the whole
cited article), the status today of each source (in force, or amended and where it leads), and, always, what code does
**not** verify: that a paraphrase says what its source says, that the law applies to the facts, that nothing is missing.
It never shows a score. "Copiar constancia" copies it, and a research file prints it with the PDF.

### Lawyers grade answers

![The grading form under an answer: three closed questions and a note](../../docs/img/calificar.png)

Under each stored answer a lawyer can answer the three questions code cannot (yes / partly / no) and add a note
(ADR-094). One answer in five is invited, the same ones for every reviewer, so agreement between two lawyers can be
measured. Grades are as private as their conversation; each lawyer downloads their own from "Ajustes" and hands the file
over, and `evals.reviews` turns the files into rates with exact intervals, Cohen's kappa and candidate golden cases in
the lawyer's own words.

### Investigación

![A research file with a verified answer](../../docs/img/investigacion.png)

A structured research file for a question: *Planteamiento*, *Marco normativo*, *Criterios*,
*Análisis* and *Fuentes citadas*, exportable to PDF. Sentences the model adds that the sources do not
support are not hidden and are not styled as citations: they appear in a purple block, "Análisis del
asistente — sin respaldo normativo", and the header counts them next to the verified citations.

### Argumentar

![Argumentar: the case, the user's argument and the strengthened version with checked citations](../../docs/img/argumentar.png)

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

![The navigator, open on article 47 of the Ley Federal del Trabajo](../../docs/img/leyes.png)

Browse each loaded law by its structure (título, capítulo, artículo), jump to an article by number,
and read it as published. Versions can be compared: what an amendment added and removed is marked
with text, not colour alone. The model is not involved; browsing a law is an explicit choice of that
law and never widens a conversation's scope. "Comparar estados" answers one question once per chosen
jurisdiction, each column with its own retrieval and validation, so no column can cite another state (ADR-057, 061).

### Revisar un escrito

![The verifier: each citation of a brief with its status](../../docs/img/verificar.png)

Paste a brief or upload a PDF and get one finding per citation: does the article exist, is it in
force (*Vigente* / *No vigente* / *Ley no cargada*), and does the quoted text match the law verbatim
(*La cita textual coincide* / *NO coincide*). A law taken from context instead of being named next to
the reference is flagged for the lawyer to confirm. The checks are code, with no model judge. The
brief is processed in memory and **not stored**: only the report is kept, with references and
statuses but not the brief's text (ADR-019). The page above is the stored report of the E2E case's
complaint, which has errors seeded on purpose.

### Asuntos (matters)

![A matter as a case file: its cover and divider tabs](../../docs/img/asuntos.png)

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

![The firm's documents: upload form and a ready contract](../../docs/img/documentos.png)

Upload a contract, a dismissal letter, a ruling or a law that is not loaded, typed from a closed catalog of 20
kinds across labour, family, criminal and commercial practice (ADR-084), (PDF with a text layer, Word or
plain text, up to 25 MB; scanned pages are read by OCR) and it becomes citable like any statute. The original file is never stored:
it is read in memory and only its text is kept, split into citable parts ("Listo · 11 partes
citables"). A document filed under a matter is invisible to colleagues outside it. It is filed under
a jurisdiction from the same closed catalog, and "Preguntar sobre este documento" opens a
conversation in its matter (ADR-025).

### Boletín: Reformas and Noticias

![Reform watcher: affected work and the registered reforms](../../docs/img/reformas.png)

A scheduled job reads the official sources, loads a changed law as a **new version** (the old one is
kept, never deleted) and records what changed per citable unit. *Reformas* shows the user's work that
cites amended text, the registered reforms dated by their publication, and the last check of every source, including
one that refused the automatic download (it is noted and never evaded). Laws found in official indexes that are not
loaded yet are listed too; loading one is an operator decision (ADR-017, ADR-026). A read-only canary on GitHub checks
every source daily (ADR-029).

![A reform opened on what changed, unit by unit](../../docs/img/reforma-cambio.png)

"Ver qué cambió" lists each unit the reform amended, added or repealed, with a link to the version in force.

![The legal news feed, split by country](../../docs/img/noticias.png)

*Noticias*: up to 30 items per country (México, Estados Unidos) about legislative changes, Supreme Court releases and
press notes. Items are chosen by fixed rules (official source first, legal terms from a closed catalog, recency), not by
the model, and each one is shown in its source's own words with a "Por qué aparece" line and a link to the source. Press
is labelled as press and is never a source of an answer (ADR-027, ADR-082).

### The firm's users and the office network

![The firm administrator's users page](../../docs/img/usuarios.png)

The operator creates each firm with one administrator and the seats of its plan (ADR-071-074). The administrator adds
members, disables them (their sessions end at once, their work is kept) and issues a new password shown once to hand
over in person. LAN mode (off by default) lets paired phones and tablets on the office network use the app through a
separate gateway; the API, the database and the models stay on loopback, and pairing is done at the PC only (ADR-083,
088).

### Dark theme and phone

<table>
  <tr>
    <td><img src="../../docs/img/conversar-dark.png" alt="Conversar in the dark theme"></td>
    <td width="260"><img src="../../docs/img/phone-home.png" alt="The start page on a phone"></td>
  </tr>
</table>

Light and dark themes, and a layout that works at phone width. The browser checks (accessibility with
axe in both themes, keyboard operation, content security policy, es-MX and en-US) run in CI.
