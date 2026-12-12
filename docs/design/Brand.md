# Brand.md — Source of truth for UI/Frontend (v2 · OPB style · 2026-11-08)

Rule: ALL UI/Frontend development obeys this file (PLAN.md WS6 and WS0.T05). If a case is not
covered, this file is extended first; nothing is improvised in the component. UI PRs
declare conformity with the section they apply.

> Language note: this document is in English; the interface it describes is in Spanish (es-MX) with an
> English (en-US) catalog. Text in «quotes» or "quotes" that names a button, heading or message is the
> label as it appears on screen (Spanish), and is kept as is because tests and screenshots match on it.

**Status:** v2 requested by the product owner on 2026-11-08: the **OPB** visual identity (that of
Octavio Pérez Bravo), with the structure and components of Library-RAG as a reference. It replaces D2, D3 and
the UI typography of v1 (D5–D7). The three marks (§3), accessibility (§6) and the technical rules (§7) remain
intact. Any later change of identity is made here first.

## 0. Identity decisions (closed 2026-11-07)

| # | Decision | Resolution |
|---|---|---|
| D1 | Product name and logo | Working name: "Legal AI Assistant", typographic wordmark only (no symbol) |
| D2 | Primary brand colour | Ink blue `#1F3A5F` |
| D3 | Accent | Gold `#B58A2B` (decorative; small text uses `accent-ink`) |
| D4 | Formal/informal address in es-MX | Formal impersonal ("Seleccione la jurisdicción") |
| D5 (v2) | Primary | OPB blue `#003366` (replaces D2) |
| D6 (v2) | Accent | OPB gold `#C8982A`, decorative (send button, rules, marks); small text in `accent-ink` `#8A6512` (replaces D3) |
| D7 (v2) | Typography | Headings Fraunces 300 (gold italic on the key word), UI Plus Jakarta Sans; statutes remain in Source Serif 4 and identifiers in JetBrains Mono |
| D8 (v2) | Wordmark | "Legal *AI* Assistant" in Fraunces on the blue bar, "AI" in light-gold italic |

Changing D1–D3 only touches the tokens of §1 and the wordmark; no component hardcodes a colour.

**v4 (2026-11-30, ADR-093):** §12 "Mesa del despacho" replaces the navigation (§11.1) and the start page (§11.2) and
changes the answer (§11.3); there is no verification seal.

## 1. Identity and colour

Colours live as **CSS tokens at the top** of the stylesheet; brand overrides go **at the
end** (an earlier rule with the same selector loses). Never a hex in a component.
Light and dark mode; `prefers-color-scheme` by default, with a persisted manual selector.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `#F4F6F9` | `#061A2F` | page background |
| `--surface` | `#FFFFFF` | `#0B2742` | cards, panels |
| `--surface-2` | `#EEF2F7` | `#10304F` | rails (history, sources), segmented controls |
| `--line` | `#E0EAF4` | `#173B5E` | decorative lines of cards and separators (not of controls) |
| `--text` | `#1C1C2E` | `#EAF0F7` | main text |
| `--text-muted` | `#5B6474` | `#A9C1DA` | secondary text |
| `--primary` | `#003366` | `#8DB8E6` | actions, links, headings |
| `--on-primary` | `#FFFFFF` | `#061A2F` | text on a filled `--primary` |
| `--primary-soft` | `#E0EAF4` | `#143A62` | soft backgrounds: the user's bubble, active item, scope |
| `--on-primary-soft` | `#003366` | `#D3E3F4` | text on `--primary-soft` |
| `--accent` | `#C8982A` | `#C8982A` | decorative gold and send button, NEVER small text |
| `--accent-light` | `#E8C46A` | `#E8C46A` | gold hover, italic on blue |
| `--accent-ink` | `#8A6512` | `#E8C46A` | small text in gold (labels, heading italics) |
| `--on-accent` | `#1C1C2E` | `#1C1C2E` | text on a filled gold |
| `--border` | `#7A8BA0` | `#5C7FA3` | borders of controls (≥ 3:1) |
| `--focus` | `#336699` | `#99BBDD` | focus ring |
| `--nav-bg` | `#003366` | `#021E3A` | top bar and footer |
| `--verified-fg/bg` | `#155C3A` / `#E0F7EF` | `#8EE3BD` / `#0F3A2A` | verified citation (OPB green) |
| `--reasoning-fg/bg` | `#5B2E9E` / `#F1EAFA` | `#D3BFF5` / `#2A1F45` | model reasoning (OPB purple: strategic analysis) |
| `--unsupported-fg/bg` | `#2D3A4F` / `#EAEFF5` | `#C9D3E5` / `#12304D` | unsupported content (refusal) |
| `--opponent` | `#8A2B3D` | `#F0A3B1` | the opposing counsel's voice in Argumentar (§12.6): rule and label (8.42 / 7.65 on `--surface`) |

Measured contrast (WCAG 2.1, normal text ≥ 4.5:1, controls ≥ 3:1), 2026-11-08. Light: text/background 15.46,
text/surface 16.73, muted/surface 5.97, primary/background 11.65, accent-ink/background 4.91, on-primary/primary 12.61,
verified 7.13, reasoning 7.68, unsupported 9.93, border/background 3.22, focus 5.54. Dark: text/background 15.30,
muted/surface 8.19, primary/background 8.47, accent-ink/background 10.48, verified 8.36, reasoning 9.08, unsupported 8.96,
border/background 4.20, focus 8.78. On the blue bar: white 12.61, light gold 7.53. Pure gold on a light background
measures 2.43:1 and is therefore NOT used for text; `--on-accent` goes on top of it (6.36). Every new token is added with its measurement; a contrast test reads this table (WS6.T08).

## 2. Typography (self-hosted)

| Role | Family | Licence |
|---|---|---|
| Headings (h1, h2, wordmark, card titles) | Fraunces 300/400, normal and italic | SIL OFL 1.1 |
| UI | Plus Jakarta Sans 400–700 | SIL OFL 1.1 |
| Quoted legal text | Source Serif 4 (variable) | SIL OFL 1.1 |
| Identifiers (`cite_id`) | JetBrains Mono | SIL OFL 1.1 |

- `woff2` files inside the repo at `web/public/fonts/`, with `VERSION.txt` (family, version,
  licence, source URL and date). **Forbidden:** Google Fonts, CDNs, trackers or any external
  resource: the context is privileged and an external `<link>` leaks the referrer. A test fails if
  an asset references an external URL.
- Scale (rem, 16 px base): 0.8125 · 0.875 · 1 · 1.125 · 1.25 · 1.5 · 1.875 · 2.25. Line height 1.5
  in the UI, 1.6 in legal text. Line length of legal text ≤ 75 characters.
- Text of statutes and case law: **always serif**, never italic by default, with
  `lang="es"` or `lang="en"` according to the ORIGINAL language of the source (not the interface's). A
  translation is shown in UI sans with the label "traducción no oficial".

## 3. The three marks (visually distinct and stable)

None is distinguished by colour alone: each differs in shape, icon and label.

| Mark | Means | Shape | Icon | Label |
|---|---|---|---|---|
| **Verified citation** `[cite:]` | the system checked that it exists in the sources of this query | chip with a solid border, square corners (4 px radius), mono type | ✓ shield | `citation_string` |
| **Model reasoning** `[razonamiento estratégico]` and `[análisis propio]` | added by the model, with no normative support | shaded block `--reasoning-bg`, 3 px dashed left border, italic | ◇ diamond | "Razonamiento estratégico" / "Análisis del asistente" + "sin respaldo normativo" |
| **Unsupported** `<insuficiente>` | the system cannot answer with the available sources | full card, dotted `--unsupported` border, subtle striped background | ⌕ magnifier | "Fuentes insuficientes" |

Rules: what the model adds without support **never** looks like a citation (no chip, no mono,
no ✓). A citation the validator rejected never reaches the UI. Text from the model and from the
sources is rendered **as text** (never `dangerouslySetInnerHTML`, never raw HTML).

### 3.1 Citation chip
- Content: `citation_string` (e.g. "Ley Federal del Trabajo, art. 47, fracc. X"); the full `cite_id`
  goes in the `title`/tooltip and in copy-to-clipboard, in mono.
- Action: click or Enter opens the source viewer at the exact paragraph (deep link, text highlighted
  with `--accent` at 25 % opacity). Keyboard: focus with a 2 px `--focus` ring + 2 px offset.
- States: normal · hover (a stronger `--verified-bg` background) · focus · active · **not in force**
  ("No vigente" badge in `--accent-ink` with a clock icon; the validity warning is
  mandatory, jurisdictions.md) · loading source (skeleton) · source unavailable (plain text
  of the `citation_string`, no link, with a notice).
- Several consecutive citations are grouped without an ambiguous visual separator (4 px space).

### 3.2 `Refusal` component (first class, not an error)
Fixed structure: icon + title "Fuentes insuficientes" · **What is missing** (the rule/precedent that would
have to be located, catalog text according to `reason_key`) · **What you can do** (suggested actions:
widen the jurisdiction, upload the missing document, rephrase). It never uses red or the error
alert pattern; it is never presented as a system failure. It is announced to screen readers with
`role="status"`. Each server `reason_key` (`retrieval.*`, `validation.*`) has an entry in the
catalog in both languages; the text is written by the catalog, never by the model.

### 3.3 Adversarial mode
`[razonamiento estratégico]` is shown with the reasoning mark (§3); the "Vulnerabilidades
priorizadas" panel is a numbered list of 3–5 with the missing source that would resolve each point, and
keeps both kinds of mark visible and distinguishable.

### 3.4 Section gap and paragraph label
- **Section gap** (`<insuficiente></insuficiente>` inside a grounded answer, e.g. a
  case-law section with no retrieved sources): a small form of mark 3, a paragraph with a dotted
  `--unsupported` border, the ⌕ icon and the catalog text "Sin fuentes suficientes para esta sección".
  Whatever the model wrote inside the block is discarded; it is never shown.
- **Paragraph label:** `[razonamiento estratégico]` / `[análisis propio]` alone on their line mark the
  next paragraph, up to a blank line. At the start of a line (before its first period) they mark that whole line (ADR-021). They are shown with mark 2 (shading, dashed border,
  italic, label "sin respaldo normativo").
- **Repeated chips:** each claim carries its own citation (validator rule), so an answer
  can have dozens of chips of the same source. Pending design: a compact variant for
  consecutive repetitions of the same `cite_id` (nothing is improvised in the component).

### 3.5 Source viewer
A native modal dialog (`<dialog>`: focus trapped, Esc closes). It shows the full citation, the hierarchy
(breadcrumb), document, version and validity badge ("Vigente" / "No vigente"), the identifier in mono
and the whole article with the cited passage highlighted (`--accent` at 25 %). The article is a region with
scroll reachable by keyboard (`tabindex=0`, `role=region`). The text's language (`lang`) is the source's.

## 4. Base components
- **Jurisdiction selector:** country → state → municipality in a cascade, values only from the closed
  catalog. Nonexistent options cannot be typed (select/combobox with no free text); a
  higher level without a selection disables the lower one. It always shows the effective stacked scope
  ("México · Federal + Nuevo León + Monterrey"). Changing it is a user action, never an inference.
- **Persona selector** (general, labor, criminal, corporate, corporate-financial) and **language**
  (es-MX / en-US, without a reload).
- **States:** empty (what to do first, no decorative illustrations), loading (skeleton, never an
  endless spinner), streaming (a discreet cursor; respects `prefers-reduced-motion`), network/server
  error (language distinct from the refusal, with retry).
- **Dossier:** sections I–V with a fixed typographic hierarchy; PDF export keeps citations
  (as `citation_string` + a note number with a list of sources) and the hierarchy.

## 5. Tone and microcopy
- Formal, professional, clear and unadorned; no promises of legal advice. Permanent footer:
  "Herramienta de investigación. No sustituye el criterio profesional del abogado." / "Research
  tool. It does not replace a lawyer's professional judgment."
- Concrete action verbs ("Abrir fuente", "Ampliar jurisdicción"); no exclamations, no
  humour, no anthropomorphism ("I think", "it seems to me").
- **Microcopy is a catalog** (next-intl, `es-MX` and `en-US`), keys `area.component.key`
  (e.g. `chat.refusal.title`). Key parity is verified by a test; no visible literal
  in components. Server messages (refusals, validity) arrive as **keys**, not text.

## 6. Accessibility (WCAG 2.1 AA)
- Contrast according to §1; focus always visible; everything operable by keyboard in a logical order; touch
  targets ≥ 44 px; text size scalable to 200 % without loss.
- The three marks are understandable without colour (shape + icon + label). Decorative icons are
  `aria-hidden`; meaning goes in accessible text ("Cita verificada: …").
- Streamed content: an `aria-live="polite"` region that does not re-read text already announced.
- Correct `lang` per fragment (original source vs. interface). `prefers-reduced-motion` and
  `prefers-contrast` respected.

## 7. Technical rules (verified by tests, WS6.T08)
1. No external resources (fonts, scripts, images, styles); strict CSP `default-src 'self'`.
2. Tokens at the top, brand overrides at the end.
3. Model output and legal text only as text.
4. es-MX/en-US catalog parity; no user-facing text literals outside the catalog.
5. Contrast of the §1 tokens ≥ AA, read from this table.

## 8. Workspaces: Conversar · Investigación · Argumentar (ADR-016, 2026-11-08)

Structure taken from Library-RAG; identity (colour, typography, tone) from this file, with no changes to §0–§2.

### 8.0 Use without configuration (non-technical people, 2026-11-08)
- **Start-up:** double-click `Iniciar Legal AI.cmd` (to close: `Detener Legal AI.cmd`); nothing is typed in a terminal.
- **Start page (`/`):** an `h1` as a question ("¿Qué necesita hacer hoy?"), three link cards (title `--primary`,
  what it does, "Úselo para…", call to action) and "Cómo funciona" in 4 steps, including what a refusal means.
- **Login:** remembers firm and email in that browser (never the password), "Mostrar contraseña", the cursor
  starts in the first empty field and it says whom to ask for access.
- **Defaults that work:** the scope is shown on ONE line ("Se consultará: Federal (México) ·
  General · solo normas vigentes") with a "Cambiar" button (`aria-expanded`); the selectors appear only when
  requested and each option explains its effect in plain language.
- **Examples:** each workspace offers example questions (dashed-border buttons); a click fills the composer and
  gives it focus, never sends. Argumentar offers "Cargar un caso de ejemplo".
- **Keyboard and screen reader:** every visible control is reachable with Tab (verified by a test on each page);
  opening a conversation moves focus to its title; when a turn finishes, "La respuesta está
  lista" / "No hay fuentes suficientes…" is announced once; the composer says "Ctrl + Enter para enviar".
- **One answer at a time:** if a turn is in progress in another conversation it says so ("Podrá enviar cuando
  termine"); the answer is saved in ITS conversation even if the user has changed screen.
- **Phone (≤ 40 rem):** language, theme and "Cerrar sesión" go behind the "Ajustes" button; no sideways scrolling.

### 8.1 Page frame
- **Top bar:** wordmark · navigation of the three pages · language · theme · "Cerrar sesión". The active
  page is marked with `aria-current="page"`, weight 650, colour `--primary` and a 3 px underline in `--accent`
  (decorative; the accent never colours text, §1). There is no navigation on `/login`.
- **Three-column body** (≥ 64 rem): history (17 rem, `--surface`) | content (max 56 rem) |
  sources (19 rem, `--surface`); Investigación has no sources column (each file lists its own).
  Below 64 rem: one column (history, content, sources), the history starts **closed** and the composer
  stops being fixed (it would cover the case and the answers).
- **Page header:** a single `h1` with the page name and the "Ocultar/Mostrar historial" button
  (`aria-expanded`, `aria-controls`). The main region is NOT `aria-live` (it would re-read whole answers):
  the current stage is announced with `role="status"`.

### 8.2 History
- A primary "Nueva …" button at the top, search (title and content of messages), list with the most recent first.
- Each item: title (600) and metadata (the user's **local** date and time · number of messages, 0.8125 rem,
  `--text-muted`). The open one: 3 px `--accent` left border and `--bg` background, with `aria-current="page"`.
- Empty: catalog text, no illustration. It lists only the user's own conversations.

### 8.3 Conversation
- **New:** a welcome card (`h2`, explanation, jurisdiction and profile selector). **Existing:** a bar with
  title (`h2`), "Renombrar" and "Eliminar" (inline confirmation, no native dialog) and the **fixed scope** as
  read-only chips ("Ámbito fijado al iniciar; para cambiarlo, inicie una nueva": changing it is a user
  action, never an inference, §4).
- **User turn:** a `--bg` block with a 3 px `--primary` left border, a label ("Su consulta" / "Su argumento")
  and the text as written (`white-space: pre-wrap`, as text).
- **Answer:** a compact `AnswerView` (no visible title or own source list: the panel shows them) or the
  `Refusal` card of §3.2. The marks of §3 do not change.
- **In progress:** a dashed border, the stage (`role="status"`), elapsed time (not announced) and the note on the
  local model's duration. Never an endless spinner (§4).
- **Composer:** a visible label, a character counter, Ctrl/⌘+Enter sends; if the turn fails, the text is
  kept. Fixed at the bottom on wide screens.

### 8.4 Sources panel
A numbered list of the sources cited across the whole conversation (each `cite_id` once, the most recent answer
first), with the chip of §3.1; it opens the viewer of §3.5.

### 8.5 Investigación (file)
Each question is a file (`article`): the label "Pregunta", the question (`h3`) and the full answer with its
numbered list of sources. "Exportar PDF" uses the browser's print: the bar, history, composer and
buttons are hidden; each citation keeps its `citation_string` plus a **note number** that corresponds to the list of sources
(§4, Dossier); one file per page. Exporting first loads each answer's verification receipt (ADR-081, §11.3; the button
says "Preparando las constancias…" meanwhile) and prints it at the end of its file, in small text above a thin rule,
with "Lo que el código no verifica"; a receipt that cannot be loaded prints a line saying so, never nothing.

### 8.6 Argumentar (case and rounds)
- **Case sheet:** `details` open by default, 3 px `--accent` left border; summary "Caso · {party}";
  facts and claim as text. The party comes from a closed catalog (claimant, defendant, defence, prosecution,
  interested third party). A privacy notice under the form.
- **Round:** the user's argument (8.3) and the answer with the label "Ataque de la contraparte" or "Argumento
  fortalecido". The closing "Vulnerabilidades priorizadas" / "Puntos a reforzar" is taken out of the body and shown as a
  **panel** (3 px `--primary` top border, `--bg` background, **numbered** list, §3.3), with both marks visible.
- **Composer:** "Enviar a la contraparte" (primary) and "Fortalecer mi argumento" (secondary).

## 9. Tools: Leyes · Verificar · Asuntos · Reformas (ADR-017/018/019, 2026-11-08)

The same frame as §8 (bar, tokens, typography, tone); no tool uses the model for legal content.

### 9.0 Navigation and start page
- The bar adds "Leyes", "Verificar" and "Asuntos" after the three workspaces (same style as §8.1). "Reformas" is opened
  from the start page and from the notice.
- Start page: below the three cards, an `h2` "Herramientas" with four cards of the same component. If anything in
  the user's work cites a reformed provision, a notice appears **before** the cards (`--accent-ink` border, 3 px
  `--accent` left border, ◷ icon, `h2` "Hay reformas que afectan su trabajo", number of
  citations and a "Revisar" button). With no alerts, there is no notice (never an empty notice).

### 9.1 Leyes (navigator)
- Two columns (≥ 64 rem): structure (22 rem, `--surface`, with its own scroll) | article. One column below.
- Structure: a law selector (catalog of loaded laws, with their jurisdiction), version and last recorded
  reform, "Ir al artículo" (free number: "47", "50 Bis"; if it does not exist: "Esa ley no tiene ese artículo",
  `role=status`), and the tree as nested `details`/`summary`; articles are buttons with a label (600) and their
  beginning in `--text-muted`. The open one: 3 px `--accent` left border, `--bg` background.
- Article: path (title › chapter), an `h2` with the label (receives focus on opening), **serif** text in a
  `--surface` box with the source's `lang`, "← anterior / siguiente →" and "Partes citables": each part with its
  `citation_string`, the `cite_id` in mono, "No vigente" or "◷ Reformada · fecha" badges (§3.1), "Copiar cita" and
  "Guardar en asunto".
- "Versiones": compare the current text with an earlier one. What was added goes in `<ins>` (2 px underline on
  `--verified-bg`), what was removed in `<del>` (strikethrough on `--unsupported-bg`): shape + colour, never colour alone;
  a legend in text. The URL keeps law and article (`?ley=&p=`).

### 9.2 Verificar (citations of a brief)
- A form in a card: an option group "Pegar el texto" / "Subir un PDF" (radio: one Tab stop, arrows
  inside), name of the brief, text or file, optional matter and the fixed notice **"El escrito no se guarda"**.
  "Cargar un texto de ejemplo" fills the field and does not send.
- Result (an `h2` that receives focus): a summary by status and a **numbered** list of findings. Each status has an
  icon + label + shape, never colour alone: Vigente ✓ (verified style), Derogado / No vigente ◷ (`--accent-ink`),
  No existe ⌕ (dotted `--unsupported`), Ley no cargada ○ (`--text-muted` text), Ley no identificada / ambigua ◇
  (dashed `--reasoning`, "revise"). The verbatim quotation: "coincide" / "NO coincide" / "coincide con una versión
  anterior" / "demasiado corta". A law taken from context is stated as such ("Confírmelo").
- With pasted text (or a freshly read PDF) each finding shows its fragment of the brief with the reference in `<mark>`;
  a saved report has no text (ADR-019) and does not show it. The sources open the viewer of §3.5.
- Footer: "La verificación comprueba existencia, vigencia y coincidencia textual. No juzga la interpretación."

### 9.3 Asuntos
- List: a "Nuevo asunto" form (name, client reference, description, privacy notice) and cards
  (3 px `--primary` top border; title `--primary` 650; reference · role · items · people).
- Open matter (`h2` with focus, 3 px `--accent` left border): actions of the responsible person (close /
  reopen, delete with an inline confirmation saying the conversations are NOT deleted), and `h3` sections:
  Trabajo (links "Nueva en Conversar/Investigación/Argumentar" and "Verificar un escrito", which open the page with
  the matter preselected; a list of conversations with their page, date and "de un colega"), Fuentes guardadas
  (chip §3.1 + reform badge + "Abrir la versión vigente"), Notas, Personas con acceso (add a colleague from the
  firm from a closed list; only the responsible person administers).
- In the three workspaces: an optional "Asunto" selector on creation; in the bar of one's own conversation, a
  compact selector to move it; a colleague's conversation is shown without "Renombrar/Eliminar" and with the note
  "compartida por el asunto". "Guardar en asunto" lives in the source viewer and in Leyes.

### 9.4 Reformas
- `h2` "Su trabajo afectado": each alert with a ◷ badge (change · date), the citation, where it is (conversation,
  saved source, verification; link) and "Abrir lo citado" / "Abrir la versión vigente".
- "Reformas registradas": law, versions, publication date, counts by type of change and "Ver qué cambió".
- "Última revisión de cada fuente": a table (law, checked, result in words). If a source rejects the automatic
  download it says "La fuente rechazó la descarga" (it is not insisted on, ADR-017).
- The source viewer (§3.5) shows, where it applies, "Esta disposición cambió después de citarse (…)" in
  `--accent-ink` with the current version in mono.

### 9.8 Noticias (ADR-027, 2026-11-17)
- A "Noticias" entry at the end of the sidebar tools (§11.1), with a newspaper icon.
- An `h1` header "Noticias", the explanation of how items are chosen (fixed rules, never the model) and "Actualizado: …".
- **Country first** (ADR-082): a group "País" of two buttons with `aria-pressed`, "México (n)" and "Estados Unidos
  (n)", the chosen one a filled primary button with a 3 px underline, the other a quiet button
  (two filled buttons did not say which was chosen); México by default; the choice
  is kept in the link (`?pais=us`). Under it, one muted line saying what that country's feed holds. The kind filters,
  the items and the "Fuentes" table show only the chosen country. United States titles and excerpts stay in English,
  the source's own words, marked `lang="en"`; the counts in the buttons use the button's own text colour (a muted
  count failed contrast).
- Filters as buttons with `aria-pressed` (Todas · Cambios a la legislación · Tribunales · Prensa). The active one is
  marked with a border and an `--accent-ink` underline, never with pure `--accent` (§6).
- Each item is a card (`--surface`, `--line` border, `--radius`):
  - first line: a neutral badge of the type, a "Fuente oficial" badge in `--accent-ink` if applicable, outlet and date;
    with no date from the source it says "vista el …", one is never invented;
  - an `h2` title as a link: an external one opens in a new tab with `rel="noreferrer noopener"`, an internal one
    (`/reformas`) navigates within the app;
  - the source's own excerpt, as text; the counts of a reform; "Por qué aparece: …" with the terms.
- No verification colour (§3) is used in news: an item is not a verified citation.
- At the end, an `h2` "Fuentes": a table (source, read, result in words). A source that rejects the reading says
  "La fuente rechazó la lectura" and is not insisted on.

### 9.9 Key-points sheet (ADR-028, 2026-11-17)
- In the matter, an `h3` "Hoja de puntos clave" after "Trabajo del asunto": the explanation (it cites only what the
  matter has already cited; the questions and topics are the assistant's reasoning), the compact model selector (§9.6) and the
  "Generar hoja de puntos clave" button. While it runs, the stage in words (`role="status"`).
- "Última hoja": date · author · status, and "Abrir para imprimir o guardar en PDF". A rejected sheet shows no
  model text: it says why in the system's words (no sources in the matter / could not be verified).
- The sheet (`/asuntos/hoja`) is a letter-size page: the label "HOJA DE PUNTOS CLAVE" in `--accent-ink`, the matter's title,
  "Generada el … por … · modelo …"; a two-column body with the four sections (Puntos clave, Riesgos, Preguntas
  para el cliente, Temas a revisar); citations as superscript `[n]` numbers; reasoning lines in
  italic with ◇ (never looking like a citation); at the foot, numbered "Fuentes citadas", the verification legend and
  "no sustituye el criterio profesional".
- When printing: no sidebar or buttons, white background, 9 pt, 12 mm margins. The browser test generates the
  PDF and requires ONE page.

### 9.6 Model of a conversation (ADR-024, 2026-11-09)
- On creation (Conversar, Investigación, Argumentar): a "Modelo" `fieldset` with one radio card per USABLE model
  (configured on the server and allowed by the firm); hidden if there is only one. Each card: name,
  a location badge ("En este equipo" green §3; "Externo · Anthropic" in `--accent-ink`), "predeterminado"
  if applicable, a line on what it is for and the measurement line: "Medido (fecha, N casos): respondió X de las
  preguntas con fuente · rechazó Y de las que no la tienen · citas válidas · segundos típicos (casos aún sin
  revisión de abogado)" or "Sin medir". Retrieval recall is not shown (it is the same for every model).
  Never "recommended" or stars: the measurement speaks. Chosen card: `--primary` border, `--primary-soft` background.
- An external model shows, BEFORE anything is sent, a notice with a 3 px `--accent` left border: what leaves the
  machine (question, history, fragments; in Argumentar also facts and arguments) and to whom. The case's privacy
  note changes to its "external" version; it never says "no sale de este equipo" if it does leave.
- Open conversation: a "Modelo: …" chip next to the scope (fixed, like jurisdiction and profile); the external one in
  `--accent-ink` with "· externo".
- Ajustes › "Modelos externos": a checkbox "Permitir que el despacho use Claude (Anthropic)" with its explanation;
  only an administrator changes it (others see it disabled with "Solo un administrador…"); if the server
  has no key, it says Claude is unavailable even if allowed.
- Errors in words: "El despacho no permite modelos externos…", "Ese modelo no está configurado…", "El
  proveedor del modelo externo rechazó la solicitud…".

### 9.7 The firm's documents (ADR-025, 2026-11-14)
- An entry in the rail, under Herramientas, after Leyes. A tool page (§9): an upload form
  at the top, the list below.
- Form: file, name (as it appears in citations), type (closed list, in `optgroup`s by area of practice: General,
  Laboral, Familiar y estado civil, Penal, Mercantil, Otros; ADR-084), language, matter (if any) and
  scope (closed catalog; by default the last scope used). Two sentences that are never omitted: who will see it
  (the whole firm / only the matter's members) and what is stored ("El archivo original no se guarda…").
  The button stays disabled without a file.
- List: one card per document with name, a status badge with shape + icon + text (◷ Procesando ·
  ✓ Listo · N partes citables · ⌕ No se pudo procesar; tones of §9.2, never colour alone), type, matter or
  "Todo el despacho", date and who uploaded it. A failure states the cause in plain language and what to do (e.g.
  scanned PDF → OCR or Word); never an internal key.
- "Ver el texto extraído": the citable parts in order, in the statute typography (§2), with the warning
  to review it before trusting it; each name opens the viewer. "Preguntar sobre este documento" opens Conversar
  in its matter. "Eliminar" (only the uploader or an admin) asks for confirmation on the same card and says
  what is lost.
- Viewer (§11.4) for a firm document: a "Documento del despacho" badge instead of
  Vigente/No vigente and "Sección completa" instead of "Artículo completo".
- While something is processing the list updates itself and the end is announced (`role=status`).
- OCR (ADR-030, 2026-11-26): under the file field, the checkbox "El texto del PDF está dañado: leerlo como
  escaneado" with one sentence of help (when to tick it, and that it is slower). A ready card read by OCR says
  "Páginas leídas por OCR: … (confianza media N %)" as a plain small line; pages left out use the notice style of
  §11.4 (`reform-notice`, ⌕ icon, `role=note`): which pages, that the assistant will not see or cite them, and to
  rescan at 300 ppp or more. The viewer adds the same notice above the text for a firm document read by OCR
  ("compárelo con el original antes de citarlo"). Never a colour alone, never a confidence number without words.

### 9.7.1 Amounts that disagree (ADR-038 D, 2026-11-28)
- A ready document whose amounts disagree between figure and words (code-checked, "$15,000.00 (QUINCE MIL PESOS
  00/100 M.N.)") shows one `reform-notice` line (⚠ icon, `role=note`) in the documents list: how many passages, that it
  may be a reading error or one in the original, and to check the document before citing. Never a refusal, never an
  automatic correction, never colour alone.

### 9.8 Regime of a citation (ADR-031, 2026-11-26)
- A matter may declare its labour regime (closed list, a select under the description; "Sin indicar" by default),
  with one sentence saying what it is for and that the warning does not replace the lawyer's review.
- A source card of a special-regime LFT article says so in a small muted line ("Régimen especial de la LFT: …").
- When the article's regime contradicts the matter's, the card shows the notice style of §11.4 instead (`reform-notice`,
  ⚠ icon, `role=note`): which regime, that it differs from the matter's, and to check that it applies. Never a refusal,
  never colour alone; the regime name is the law's own chapter title.
- The same notice, with its own text, marks a federal-matters-only code cited in a state session (ADR-054; in the US,
  Title 18 and the Federal Rules, ADR-095, with its own text) and a
  cited transitorio of a reform decree (ADR-077: it may set deadlines already passed). One notice per card: a regime
  mismatch first, then federal scope, then transitorio.

### 9.10 Law as of a date (ADR-050, 2026-11-28)
- The scope panel of a NEW conversation offers one optional date field, "Derecho vigente a la fecha (opcional)", a
  native `input type=date` (`max` today, the `.field` pattern of §4) with one sentence under it saying what it does
  and that the system says so when no dated version covers the date. Setting it disables "Incluir versiones
  anteriores (no vigentes)" (they exclude each other); the one-line scope then reads "Derecho vigente al {fecha}".
- An existing conversation shows the date as one more `scope-chip` ("Derecho al {fecha}"), fixed like the rest.
- A dated turn that finds no version is the ordinary `Refusal` of §3.2 with its own reason text, never an error.
- The date is per conversation and is not remembered between conversations (the date of the facts belongs to
  each case).

### 9.11 Comparar (ADR-057, 2026-11-28)
- A tool in the side rail ("Comparar", two-column icon), page `/comparar`. A form in a card: the question (the
  `.field` textarea of §4), the profile (persona select), and the jurisdictions as checkboxes grouped by country
  (`fieldset` + `legend` per country; only catalog rows that have laws of their own loaded, with one sentence saying
  so: a state without its own laws would be answered from federal law alone, which misleads a comparison; never
  free text). Between 2 and the
  configured maximum may be chosen (the federal row compares federal law itself); a line under the group counts them ("2 de 4 seleccionadas") and says why
  "Comparar" is disabled when the count is outside the range. A fixed sentence before the button: each jurisdiction
  is answered separately, only with its own sources, and it takes about 40 s per jurisdiction.
- While it runs (ADR-061: in the background; the page polls and keeps `?run=<id>` in the address, so a reload or a
  closed tab loses nothing): the question as asked, then one row per jurisdiction with its state as text and icon,
  never colour alone: "En cola", "En espera", "Buscando", "Redactando", "Lista ✓", "Sin respaldo ⌕", "No se
  ejecutó"; the row being worked on is announced (`role=status`) and the elapsed time is shown, not announced
  (§11.3's running note). A fixed sentence says the page may be left or reloaded. Columns already verified appear
  below as they finish. "Cancelar comparación" (quiet button) stops it before the next jurisdiction; the line
  then says the one in progress finishes and the others are not run.
- A run that ended early opens its result with a quiet notice: cancelled, or interrupted by a server restart
  (finished columns kept, "compare again for the others"); a column never run says why in its own notice.
- "Comparaciones recientes" under the page: the user's own runs, newest first, each with its question, date,
  jurisdictions and state as text; "Abrir" and "Eliminar" (inline confirmation, §9.7's pattern: "¿Eliminar esta
  comparación?" · Eliminar · Conservar); the open run is marked with `aria-current` and the primary left rule.
- Result: an `h2` that receives focus, then ONE summary line written by code from the cells: "Con respaldo: A, B ·
  Sin respaldo: C · No se ejecutó: D". Then the columns (side by side from 64 rem, up to 4; one column below), each an
  `h3` with the jurisdiction's stacked scope and either the answer of §11.3 with its own numbered sources, or the
  Refusal of §3.2, or a quiet notice saying why it did not run (time limit, request limit, service down). The
  citation notices of §9.8 and ADR-054 apply per column. A column answered ONLY with a federal-matters-only code
  (ADR-054) opens with the same notice style saying it cites none of the jurisdiction's own code, and the summary
  lists it apart ("Solo con código federal: …"), never under "Con respaldo".
- Footer, fixed: "Cada columna se verificó por separado con las fuentes de su jurisdicción. El sistema no redacta
  la comparación: compare las columnas." Nothing in the page states a difference the code did not compute.

### 9.12 Debate automático en Argumentar (ADR-058, 2026-11-28)
- Same argument box as the rounds (§9.3's Composer): after "Atacar" and "Fortalecer", a quiet "Debatir" button with a
  labelled rounds selector ("Número de rondas", 1 to the configured maximum). One sentence under the box says what it
  does: per round, the opposing counsel's attack and then the strengthened argument that answers it; each step is
  verified against its own sources; it stops when a step has no support or the argument repeats; about a minute per
  round. Nothing else in the composer changes.
- The user's argument appears ONCE as their turn. Every step is an assistant answer whose label says its round:
  "Ronda 1 · Ataque de la contraparte", "Ronda 1 · Argumento fortalecido", and from round 2 "Ronda 2 · Ataque al
  argumento fortalecido de la ronda 1", so the reader always knows whose text is being attacked.
- While it runs (in the background: the page may be left or reloaded): the running note of §11.3 with "Debate: ronda
  k de n · <paso>" announced (`role=status`), one sentence saying the page may be left, and "Detener debate" (quiet
  button); once pressed: "Deteniendo: el paso en curso termina y los demás no se ejecutan." The composer is disabled
  meanwhile, and a turn sent from elsewhere is refused with a plain message.
- When it ends early, one quiet notice (§9.8 style) says after how many complete rounds and why, in the system's words:
  which round and step had no support ("el sistema no completa ese paso con otro texto"), a repetition, a stop by the
  user, a limit, or a restart. Nothing judges who "won".

### 9.13 Notas de impacto de reformas (ADR-059, 2026-11-28)
- On the Reformas page, an alert that belongs to a matter gets a quiet "Redactar nota de impacto" button next to
  "abrir lo citado / lo vigente". While it runs, one status line ("Redactando la nota de impacto…"); when it ends,
  "Nota de impacto lista. Verla en el asunto" (a link), or the reason it could not be drafted, in plain words.
- On the matter page, under the key-points sheet, the section "Notas de impacto de reformas" appears only when the
  matter has notes. Each note: the change badge of §9.4 with its date, who asked and when, then a notice in §9.8
  style: "Borrador del asistente: cada cambio cita el texto que lo muestra, pero la valoración para el asunto es
  del abogado." Then the note as an answer (§11.3, its headings and numbered sources) or the Refusal of §3.2 with
  the system's reason: only editorial notes changed, the text moved to another provision, or the cited text cannot
  be shown. Delete asks inline (§9.7).

### 9.14 Vínculos con la ley y búsqueda en el asunto (ADR-085/086, 2026-11-30)
- **Buscar en el asunto**, near the top of the matter page (`h3`, a `form role="search"`): one search field with a
  visually hidden label that says everything it searches, a quiet "Buscar" button, and one muted sentence saying it
  searches by words, without the model. Results in a numbered list of cards (§9.8 card style): a neutral badge of
  the kind (Documento, Nota, Vínculo, Ley guardada o vinculada, Conversación), the title, the source's own words with
  the matched words as `<mark>` in light gold (`--accent` at 22 % over `--surface`, like §11.4), and one action:
  "Abrir el texto" (source viewer) or "Abrir la conversación". The count and "sin resultados" are announced
  (`role=status`). Nothing in the results is generated.
- **Vínculos con la ley**, after the saved sources (`h3`): one sentence saying what a link is and that it is the
  lawyer's own (the assistant neither proposes nor validates it). Each link is a card: the document's unit as a chip,
  "↔" (hidden from screen readers, which hear "vinculado con"), the law's unit as a verified chip (✓), the note, who
  linked it and "Quitar". A law unit amended or repealed since shows the reform badge of §9.4 and "Ver el texto
  vigente"; a deleted document says "Documento eliminado".
- **The form** ("Vincular un documento con la ley", a quiet button that opens it in place): two `fieldset`s with
  legends, "Del documento" (document, then its clause or paragraph, both selects from the matter's ready documents)
  and "Con la ley" (law, article number with "Buscar artículo", then the article or fracción found), an optional note
  (≤ 2 000 characters), "Guardar vínculo" (disabled until both units are chosen) and "Cancelar". A matter without
  ready documents says so and links to Documentos. Errors are sentences in `role=alert`.

- **Buscar en todos mis asuntos** (ADR-090), on the Asuntos list above the list (`h2`): the same search, over every
  matter the user created or belongs to; each hit says "en «{asunto}»" and offers "Abrir el asunto".

### 9.15 Dispositivos en la red local (ADR-088, 2026-11-30)
- Reached from "Ajustes" › "Administración del despacho" (the administrator only). A tool page: `h1`, one sentence
  on what pairing is and that each person still signs in.
- "Estado": "Modo red local encendido. Dirección en la red: `http://…`" or, off, one muted sentence with the command
  that turns it on. "Emparejar un dispositivo" (primary, disabled when off) shows the QR as an image (alt text says
  what it is) on its own white quiet zone in both themes, the link as text and "Sirve una sola vez, hasta …".
- "Dispositivos emparejados": name, seen, expires, "Quitar", which asks first in words ("Pierde el acceso al
  instante") with "Quitar" / "Conservar". One muted line: plain HTTP, private network only.
- Opened from a phone, the page says it only works on the PC (notice style), and the API refuses it anyway.
- ADR-117, "Acceso por internet" (`h2`, after "Estado"): "Modo remoto encendido. Dirección pública: `https://…`" or,
  off, one muted sentence with the command that turns it on. "Crear enlace de acceso" (primary, disabled when off) shows
  the link as text, "Envíe este enlace a una sola persona", and "Sirve una sola vez, hasta …" (no QR: it is sent, not
  scanned). One muted line: demos and tests only, one answer at a time, no real client documents. In the device list a
  device paired this way carries the badge "por internet".

### 9.16 Usuarios del despacho (ADR-089, 2026-11-30)
- Reached from "Ajustes" › "Administración del despacho". `h1`, one sentence: the administrator adds members, only
  the provider changes the administrator. One line with the plan and seats ("2 de 10 lugares ocupados") or "sin
  límite de lugares".
- Each user: name, email, a role badge (Administrador / Miembro), "Deshabilitado" in the warning badge when so; a
  member offers "Deshabilitar" or "Habilitar" and "Nueva contraseña"; the administrator's row offers nothing.
- "Dar de alta un miembro": name, email, language; disabled when no seat is left (said in words).
- A new password is shown ONCE in a notice box (`role=status`) with "Cópiela ahora y entréguela en persona: no se
  vuelve a mostrar ni se envía por correo". Errors are sentences (no seats, email taken).

### 9.17 Aviso de privacidad del periodo de prueba (ADR-119) and the sign-in lockout (ADR-118), 2026-12-10
- `/privacidad`, public (readable before signing in), linked from the sign-in card and the footer. The `tool-page`
  layout: `h1`, one intro sentence, the version in small muted text, then one `section` per topic with an `h2`
  and a plain paragraph (who runs it, what is kept, where, who sees it, what leaves the computer, what it is used
  for, how long, fictional cases only, rights, the legal notice still to come). Plain words, no legal jargon.
- A visitor from the internet who has not accepted sees a notice box at the top ("primero acepte este aviso al
  final de la página") and, at the end, a checkbox ("Leí este aviso y usaré solo casos ficticios") that enables
  the primary button "Aceptar y continuar". Once accepted: one status line with the date. Errors are sentences.
- The sign-in card's error line gains one message: too many failed attempts, wait about 15 minutes. It never
  says whether the account exists.

## 10. OPB style (v2, 2026-11-08): how it is applied

Structure reference: Library-RAG (the same product family). Everything lives in section 4 of `globals.css`.
- **Top bar:** a `--nav-bg` band with a 3 px top line in a blue → gold gradient; wordmark in white
  Fraunces with "AI" in `--accent-light` italic; the pages are pills (active: white background at 14 % and
  a 2 px gold underline); **language, theme and "Cerrar sesión" go in the "Ajustes" panel** (a native side dialog,
  gold top border), at any screen width.
- **Headings:** h1/h2 in Fraunces 300 colour `--primary`; the key word in `--accent-ink` italic. Labels
  ("eyebrow"): 11 px, uppercase, wide tracking, `--accent-ink`, preceded by a 24 px gold rule.
- **Start page:** a blue hero with a 48 px grid texture and a gold glow, label, title with italic and
  `#D3E3F4` text; white cards with a `--primary` top border (hover: gold) and a Fraunces title; "Cómo
  funciona" as numbered steps in blue circles.
- **Workspaces:** history and sources in `--surface-2` rails; the active item in `--primary-soft`.
  The user's turn is a **bubble on the right** (`--primary-soft`, 16/4 px corners); the answer reads
  like a document on the left. The composer is a rounded box with a soft shadow and the main button in
  **gold** with `--on-accent` text; the examples are pills.
- **Cards:** `--surface`, `--line` border, 14 px radius, soft shadow; action cards carry a 3 px top border
  (`--primary` or `--accent`). Tables: a blue header with uppercase labels and alternating rows.
- **Footer:** a `--nav-bg` strip, text `#B8C7D8`.
- **Answers (2026-11-09):** the assistant's text is in Plus Jakarta Sans (1 rem, line height 1.7, ≤ 72 ch);
  the serif is kept ONLY for statute text (source viewer, Leyes). This distinguishes at a glance "what
  the law says" from "what the assistant explains".
- **Inline citations:** inside an answer, the citation is a compact sans pill (0.8125 rem, weight 600, ✓,
  `--verified`), without breaking the line (the WCAG 2.5.8 exception for inline targets); in the sources panel
  it keeps the full touch size. The mono `cite_id` stays in the tooltip and in the viewer (§3.1).
- **Dates:** always in the interface language and the user's time zone ("8 nov 2026, 19:31").
- **Matter selector:** appears only if the user has open matters; in the conversation bar it goes in
  one row (label + selector).
- The marks of §3 keep their shape, icon and label; only their colours change to the OPB palette (verified green,
  reasoning purple, unsupported slate).

## 11. Single desk + Studio (v3, 2026-11-13, chosen by the product owner)

Proposals compared on the "Legal AI · Propuestas de UI" canvas (A Estudio, B Expediente, C Mesa única).
Decision: **C for the start page and navigation, A for the answer view**; from B, the verification strip and the
highlighted passage in the viewer. The full B remains as a future "verify answer" mode. It replaces §8.0
(start page), §8.1 (top bar), §8.4 (sources panel) and the parts of §10 that speak of the top bar,
the start page and inline citations; the rest of §8–§10 remains in force.

### 11.1 Side navigation
- A `--nav-bg` rail on the left (16 rem; ≤ 64 rem it moves to the top as a band that wraps). At the top the wordmark;
  then **Inicio**, the "Trabajo" group (Conversar · Investigación · Argumentar, indented, they open their history) and
  the tools (Leyes · Verificar · Asuntos · Reformas); at the foot, "Ajustes" (the dialog of §10).
- Each link ≥ 44 px, a stroke icon + text; active: white background at 12 %, weight 600, `aria-current="page"`.
  There is no rail on `/login`: only the band with the wordmark and "Ajustes".

### 11.2 Start page = a single box
- A blue hero with a 48 px grid: label, an `h1` "¿Qué necesita *resolver* hoy?" and a white card with:
  mode (a radio group as pills: **Preguntar · Investigar a fondo · Argumentar un caso**), the text (its
  label changes with the mode: question / research question / facts of the case), the scope on one line with
  "Cambiar" (§8.0), the matter (if any) and the model in its compact form (selector + the notice of §9.6 if
  external), and the gold button "Preguntar → / Investigar → / Preparar el caso →".
- Sending opens the workspace of that mode and the turn runs **there** (Preguntar, Investigar) or the case form
  is preloaded with the facts (Argumentar: the party is missing, which is chosen there). The text travels in `sessionStorage`,
  once, never in the URL.
- Below: the reform notice (§9.4) and "Continuar donde se quedó": up to 6 cards of recent work of the
  three kinds, each with its label (Pregunta / Investigación / Caso, blue / gold / purple top border),
  title and "N mensajes · fecha".

### 11.3 Answer (Studio)
- A centred reading column (≤ 46 rem); the answer in sans 1.0625 rem, line height 1.75. The user's turn
  stays a bubble on the right (§10).
- **Inline citations = numbers**: a small superscript button (`--accent-ink` on light gold, accessible name
  "Fuente N: {cita}, verificada") that opens the viewer. The number is that of the source in the whole conversation
  (order of first appearance), the same as the panel's. In the file's PDF the citation and its note remain (§8.5).
- **Verification strip** above each answer: "✓ N citas comprobadas contra el texto de la ley" (verified
  green) and, if there are marks of §3, "· M párrafos de análisis propio, sin respaldo normativo". It counts only what
  the system verified; never "N of M claims" (the system does not know how many claims there are).
- Actions under the answer: "Copiar con citas" (text + a numbered list of sources).
- **Verification receipt** (ADR-081), under a stored answer: a quiet disclosure button "Cómo se verificó esta
  respuesta" (`aria-expanded`), loaded when opened, in a panel with the verified-green left rule. Four short headed
  lists, always in this order: what was checked when it answered (model, attempts, fragments retrieved, validated
  by code); what code re-checks now ("✓ N de N citas existen en el corpus", "✓ N de N citas textuales aparecen
  literalmente en el artículo citado"; ⚠ and no green when a count falls short); the status today of each cited
  source (a source no longer in force uses the notice style of §11.4 and says what happened and where it leads);
  and **"Lo que el código no verifica"** (faithfulness of paraphrase, applicability, completeness), shown every time,
  never collapsed or omitted. "Copiar constancia" copies the same text. Never a score, a percentage or "verified
  answer": the receipt states checks, not a verdict on the answer.
- **Sources panel:** numbered cards (number in light gold, citation in `--primary` 600, an excerpt of the text in
  the legal serif, max 4 lines, and "Abrir texto completo"). Investigación keeps its list per file.

### 11.4 Source viewer (from B)
- The cited passage is highlighted with a light-gold background (`--accent` at 22 % over `--surface`) inside the whole article and the viewer
  scrolls to it when opened.

## 12. Mesa del despacho (v4, 2026-11-30, ADR-093, chosen by the product owner)

The final proposal combines A (the matter as a case file), B (the answer as a memorandum with its sources in the
margin, the bulletin, the command bar) and C (plain-language situations, "¿Por qué confiar?"). There is **no
verification seal**: the strip of §12.4 carries verification. It replaces §11.1 (navigation) and §11.2 (start page);
§11.3 changes as §12.4 says; everything else in §3-§11 stays (marks, refusal, viewer, notices, tools).

### 12.1 Entry (`/login`)
- Two columns from 56 rem (one below): a `--nav-bg` panel with the 48 px grid, the wordmark, an `h2` "Investigación
  jurídica que *se puede comprobar*." (the key words in light-gold italic) and three proofs with a stroke icon each:
  every citation checked against the law; law in force, checked every night, alerts when a reform touches what was
  cited; the files never leave the firm (the local model). A muted line with what the corpus covers. Then the form of
  §8.0 (firm, email, password, "Mostrar contraseña", whom to ask) on `--surface`.

### 12.2 Navigation
- The rail of §11.1 keeps its look but holds five entries plus settings: **Inicio**, **Mis asuntos** (`/asuntos`),
  **Boletín** (`/boletin`, with the number of reform alerts in a gold badge, hidden at zero), **Biblioteca** (`/leyes`,
  `/documentos`, `/comparar`), **Revisar un escrito** (`/verificar`); "Ajustes" at the foot. The rail is as tall as the
  page (no white band under it). The three workspaces keep their pages and are active under "Inicio" (they are
  reached from the start page, a matter and the bar).
- A **command bar** at the top of every signed-in page: a search field "Buscar en sus asuntos, abrir una ley o
  preguntar" with `Ctrl K`, and "Nueva consulta" (to the start page). Ctrl/⌘+K focuses it. Look (2026-12-10, the owner
  found the first version heavy): the field is a soft pill (page background, hairline border, at most 44 rem wide,
  46 px tall), the `Ctrl K` hint a small pill inside it; the button is a compact primary pill of the same height with
  a "+" icon, never gold (gold stays for the one CTA of a page, Brand.md 3). Typing lists, in
  groups: laws by name or "art 47 LFT" (opens Leyes at that article), the user's matters by title, and the actions
  (ask this text, upload a document, review a brief, the bulletin, compare). Arrows move, Enter opens, Esc closes;
  the list is a `listbox` tied to the field (`aria-activedescendant`). Nothing is sent by typing.
- `/boletin`, `/leyes`, `/documentos`, `/comparar` open with a tab row (links with `aria-current`): Boletín has
  "Reformas" and "Noticias" (the existing pages, `/reformas` and `/noticias`, stay reachable); Biblioteca has "Leyes",
  "Documentos del despacho", "Comparar estados".
- Phone (≤ 56 rem): the rail becomes a top band that scrolls sideways without cutting labels (each entry keeps one
  line).

### 12.3 Start page
- `h1` "¿Qué necesita *resolver* hoy?" on the blue hero (§10). The one box of §11.2 with the modes renamed
  **Respuesta breve · Investigación a fondo · Preparar un caso**. Under the text, ONE line "Se consultará: …" with
  the scope summary and a quiet "Más opciones" disclosure (`aria-expanded`) that holds scope, matter and model; the
  gold button to the right. Nothing else is visible by default.
- Under the hero: the reform notice (§9.0) when there are alerts; "O elija la situación": six cards (title + one
  line, stroke icon) that open the right place: a law question (Conversar), a complete memorandum (Investigación),
  prepare a case (Argumentar), review a brief (Verificar), analyse a client document (Documentos), compare states
  (Comparar). Then "Mis asuntos" (up to 6 open matters as folder cards: a tab on the top-left edge, title in Fraunces,
  reference and counts) and "Continuar donde se quedó" (§11.2).

### 12.4 Answer (memorandum)
- Each stored answer is a white sheet: the answer on the left (sans, §10) and, from 64 rem, a **margin** column on the
  right with the sources cited IN THAT ANSWER, in its own numbering order (the conversation-wide numbers of §11.3):
  number, citation in `--primary` 600, excerpt in the legal serif (max 4 lines), the notices of §9.8 (regime, federal
  scope, transitorio) and "Abrir texto completo". The margin starts with a 2 px gold rule. Hovering or focusing a
  number marks its note (light-gold background) and back. Below 64 rem the margin goes under the answer.
- The strip above the answer becomes ONE disclosure button: "✓ N de N citas comprobadas · ¿Por qué confiar?"
  (verified green), plus "· M párrafos de análisis propio" when present; it opens the receipt of §11.3 (same content,
  same order, "Lo que el código no verifica" always shown). Never a seal, a score or "respuesta verificada".
- The conversation-wide sources panel of §11.3 stays only on screens ≥ 90 rem; the margin is the primary place.
- The composer sits after the thread in the page flow (it never floats over answers).
- The conversation bar: the title, then the quiet buttons of §8.3 (Renombrar, Eliminar) and the matter selector, which
  never exceeds its column (`max-width: 100%`, ellipsis).

### 12.5 The matter as a case file
- `/asuntos`: the user's matters first (folder cards), the search across matters (§9.14), and "Nuevo asunto" as a
  quiet button that opens the creation form in place.
- An open matter: a **cover** (title `h2` Fraunces, reference · party/role · regime · status, badges: verified
  sources count, people, "Privado") with "Hoja de puntos clave" and "Preguntar sobre este asunto" (gold). Then
  **divider tabs** (`role=tablist`, gold 3 px top rule on the selected tab, arrows move between tabs): **Trabajo**
  (search in the matter + its conversations and new work links), **Ley citada y vínculos** (saved sources + links of
  §9.14), **Notas**, **Hoja clave e impacto** (§9.9, §9.13), **Personas** (members, then "Ajustes del asunto" for the
  responsible person: labour regime, close/reopen, delete). Every section of §9.3/§9.14 keeps its content; only its
  place changes. The tab buttons use a roving tabindex: Tab reaches the selected one, the arrows move between them.
- `/documentos` (§9.7): the list first; "+ Subir un documento" opens the form in place (it opens by itself when the
  firm has no document yet, or when a matter sent the user to upload one).
- Boletín (§9.4): the reforms show their publication date, never the raw version labels (kept in the tooltip); the
  operator's detail (each source's last check, the official indexes) folds under "Detalle técnico de las fuentes".

### 12.6 Preparar un caso (Argumentar)
- The opposing counsel's answers carry a 4 px top rule in claret `--opponent` (`#8A2B3D` light, `#F0A3B1` dark,
  contrast measured ≥ 4.5:1 on `--surface` as text) and the label in that colour; the strengthened argument a
  `--primary` rule. Shape and label differ too (never colour alone): "Ataque de la contraparte" / "Argumento
  fortalecido". A running debate shows its rounds as a row of chips (done ✓ / in progress / pending) next to "Detener
  debate".

### 12.7 Plain words
- Model names on screen: "Preciso · en este equipo" (gemma), "Rápido · en este equipo" (qwen), "Claude · externo"
  (claude). The measurement line of §9.6 moves to Ajustes › "Motores de IA"; the picker says one plain sentence per
  model. The trace and audit keep the real ids.
- A law's version is shown by its date ("vigente desde 13 nov 2026"), never by its raw label; the label stays in
  tooltips and the viewer's identifier line. A version whose start date is unknown says so ("La fuente no indica desde cuándo rige
  esta versión"), never the label instead.

### 12.8 A lawyer grades an answer (ADR-094, 2026-11-30)
- Under each stored answer, after "Copiar con citas", a quiet button "Calificar esta respuesta" (`aria-expanded`). An
  answer of the random sample shows, above it, one line in the notice style with a ◆: "Le pedimos calificar esta
  respuesta: es parte de una muestra al azar…". Once graded the button says "Cambiar mi calificación" and a muted
  "Usted ya la calificó."
- The form: one sentence on privacy, three `fieldset`s with a `legend` (the question) and three radio pills each
  ("Sí", "En parte", "No": text, never colour alone; the chosen pill in `--primary-soft`), an optional note
  (≤ 2 000), one sentence saying the grade changes neither the answer nor the checks, "Guardar calificación"
  (disabled until the three questions are answered) and "Cancelar". "Calificación guardada." is announced
  (`role=status`).
- Never a score, stars or a percentage on the answer: the grades are evidence for measurement, not a rating shown
  to others.
- Ajustes › "Sus calificaciones": one sentence and "Descargar mis calificaciones" (a JSON file named
  `calificaciones-<fecha>.json`); "Aún no ha calificado ninguna respuesta." when there is none.
