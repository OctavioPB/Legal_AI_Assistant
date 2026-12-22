# RAG Rules

## Chunker
- Retrieval unit: deepest self-contained node (fraccion/parrafo MX; subsection US).
- Merge-up nodes < 80 tokens; split nodes > 800 tokens by paragraph (same parent node_id).
- Prepend hierarchy breadcrumb to `content` BEFORE embedding:
  `[Ley › Título › Capítulo › Artículo N › Fracción X]`.
- Never cut mid-node. Never chunk across node boundaries.
- Count tokens with the EMBEDDER's tokenizer, not characters or the LLM's. `max_tokens` (800) must
  not exceed the embedder's input window: text past it is silently ignored by the vector arm.
  Verify Cohere embed-v3's limit (and `truncate` setting) in WS2.T05; if lower, lower the split
  threshold or split by párrafo earlier. Log every oversized chunk; never assume it is fine.
- Chunk `text` is an EXACT slice of the normalized source (store char offsets / page+bbox for the
  deep-link). The breadcrumb is metadata + embedding prefix, never stored inside `text`, so the
  verbatim-quote check and the citation string stay honest.
- Lead-ins travel with what they introduce: a fracción embedded without its caput
  ("Son causas de rescisión de la relación de trabajo, sin responsabilidad para el patrón:")
  is meaningless. Glue the caput lead-in (sentence ending in `:`) to each fracción's embedded
  text — measured and REJECTED on the embedded text (ADR-104: 4 cases better, 3 worse, the motivating amparo case
  unchanged); not glued. A re-test belongs on lawyer-written cases, or on the lexical arm alone.
- Derogated/“(Se deroga)” nodes, bis/ter/A-B articles, transitorios and reform notes are real
  node types, not noise; derogated text is stored with `is_current=false`, never dropped.
- A reform decree's heading inside the transitorios ("DECRETO por el que ..." / "Publicado en el Diario Oficial de
  la Federación el ...") is publication data, not law: it is its own navigation unit (ADR-052), and every
  transitorio unit after it carries the decree's date in its label ("..., decreto DOF 23-04-2021"). Measured: a
  fragment opening with a multi-law decree title made the drafting model decline a question it answers otherwise.
- Docling clean-up (ADR-053): an upper-case article heading with its ".-" never starts mid-line (a line is broken
  before it); Docling's list markers before a heading ("- Art. 1.", "8. Art. 25.") are dropped; a heading after a
  sentence end starts its own line. A code's printed reform history ("ARTÍCULO 498.- Fue reformado por Decreto
  ...") is one hidden unit, never articles. Each such rule is checked to leave every loaded text's parse identical.
- Reading order (ADR-063): where Docling's article numbers go backwards AND an article's fracciones do not run I,
  II, III... (text read under the wrong heading), the window is reordered by the PDF's own text layer; nothing is
  added or removed, and a document in order is returned byte for byte.
- US states other than California are converted to the California dump format by `scripts/corpus/extract_us_statutes.py`,
  which puts on their own line only the subdivision levels the US grammar types correctly (Texas nests like
  California; Florida's (1)/(a)/1. keeps only (1) as a unit; Arizona's sections are whole units).
- ADR-095: the United States Code (USLM XML) is converted by `scripts/corpus/extract_uscode.py` (subsection, paragraph,
  subparagraph and clause on their own line; deeper levels joined; notes dropped); the US grammar also reads
  "§ 2000e-2", "Rule 4.", "Art. 1.01." (Texas Code of Criminal Procedure) and constitutions as "Art. I, § 8." /
  "Amend. XIV, § 1." / "Art. V." (a section number repeats in every article, so it carries its article). The MX grammar
  reads book-numbered articles, "Artículo 2.345.-" (State of Mexico). Per-source preparation that only removes front
  matter or restores a heading word lives in `scripts/corpus/prep_mx_state_text.py` (Baja California Sur, Yucatán, Querétaro)
  and is listed in MANIFEST.md; every rule was checked to leave every loaded text's parse identical.
- ADR-096: the MX grammar reads "Art. 1º El ..." (ordinal "º" then a capital opens the article's text; the degree
  sign "°" does not, Zacatecas' transitorios print it that way). The US token rule keeps the hyphens of a number with
  two or more of them as "H" ("§ 12-1-11" -> SEC12H1H11, New Mexico), so "12-1-11" and "12-11-1" never share an id;
  one hyphen drops as before ("23-363" -> SEC23363). More declared preparation rules (`repealed-run`,
  `titled-articles`, `leading-notes`), and `scripts/corpus/pdf_text_layer.py` for PDFs whose lines Docling mixed (Chiapas):
  the PDF's own text layer, line breaks inside a paragraph joined, no word changed. Washington, Illinois and New Mexico
  are converted by `extract_us_statutes.py wa|wa-const|il|nm|nm-const`. A node with no text is no chunk (it would
  fail `chunks_span_ck`; no loaded text had one).
- ADR-097: an article line that holds a form's blank ("el señor ....................") is an article, not an index
  entry: the nav rule for an article line now needs it to be short (<= 300 characters; headings keep the old rule).
  Found loaded: the holographic-will article (CCF 1555, CC_NL 1452, CC_BCS 1470, CC_QRO 1448), CONST_COAH 184 and
  CPC_SIN 466 are stored hidden as navigation; they become citable with each document's next version or the next
  index rebuild (the text checksum refuses re-ingesting identical text). The Docling clean-up drops a list marker or
  a quotation mark before a CAPITAL heading with its ".-" (Colima). Declared preparation rules `decree-notes`,
  `plural-headings`, `dotted-index`, `page-headers` and `ojp-front` (Puebla's reform table, index and footnote
  marks); each was checked to leave every loaded text's parse identical.
- ADR-098: the Docling clean-up drops the "¬" glyph Hidalgo prints around headings (no other loaded text has it), a
  stray period after "Artículo" at the start of a line ("Artículo.- 103.-", "Artículo. 179.") and a dash glued to a
  CAPITAL heading ("-ARTÍCULO 220.-"). Re-cleaning all 148 stored Docling outputs changes exactly those lines; the
  stray period also sits in CC_COL, CC_JAL, CC_QRO, CC_YUC and CE_CHIS (one line each), which get it with their next
  version (their stored text is not rewritten: live chunks, ADR-006). `page-headers` also drops Tabasco's electoral
  law title on every page.
- ADR-100: declared preparation `morelos` for the Consejería Jurídica of Morelos: page footer (also glued mid-line),
  heading asterisks ("ARTÍCULO *4.-", "ARTÍCULO *1365 PRESCRIPCIÓN", "Artículo *506:"), front matter, and every
  "NOTAS:" block, which quotes the article's superseded wording ("Antes decía: ..."): superseded text is never stored
  inside the article in force (a quotation of it would pass the verbatim check). Compared article by article with the
  PDF's text layer: no text in force lost. The watcher reads Nayarit's "ÚLTIMA ENMIENDA PUBLICADA EN EL PERIÓDICO
  OFICIAL: ..." date; no stored text's date changes. Declared preparation `nayarit`: page headers and the trailing
  index dropped, "T R A N S I T O R I O S" read as "TRANSITORIOS", and after the editor's note each later decree's
  "P.O. <date>." line opens its own transitorios block (otherwise a decree's numbered "ARTICULO 10.-" became the
  Constitution's art. 10 and swallowed ~124 000 characters).
- ADR-101: declared preparation `cdmx` (Mexico City, from the inbox): the Consejería's page header and a code's title
  printed again on its table pages dropped; headings without ".-" or glued to a division, a reform note or the
  previous sentence put on their own line; every transcribed decree's transitorios opened as their own block.
- Vigencia (ADR-102, chunker v5): a node is repealed by its OWN text only: the rest of its opening line ("ARTICULO
  152.- (DEROGADO, G.O. ...)", "II. Se deroga.", "§ 2. Repealed.", "(c), (d) Repealed by Acts ..."), or its first
  line while it has no text yet. A derogation or repeal note AFTER a node's text ("Párrafo tercero. Se deroga.",
  "(DEROGADO ÚLTIMO PÁRRAFO, ...)", the SCJN compilations' note that announces the NEXT item, a sentence that
  mentions "repealed") no longer repeals the node. Texas' "Repealed by Acts ..., eff. <date>" line after a section
  repeals that section from its date (`parse(..., today=)`).
- ADR-106: the MX grammar reads compound suffixes ("Bis 1.-", "Bis A.", "-Quinquies", Sextus, Septies, Septimus, Octies,
  Octavus, Nonies, Decies, Undecies, Duodecies; the misprints "BlS", "Cuarter", "Quinquiés"), a heading with no period
  only before sentence text of four words or more ("Artículo 13 El Gobierno ..."; never a suffix word or a table cell),
  "Artículo. 520.-", and Nuevo León's "(SE SUSPENDE LA VIGENCIA, ...)" (not in force) / "(DEROGADA LA SUSPENSIÓN ...)"
  (in force) notes. A grammar fix reaches a live law as a NEW version (`watch --reparse KEY`, the version in use's own
  source in the inbox), never by rewriting the text behind a cite_id; a new version reuses the vectors of unchanged
  embedded text.
- ADR-107: a hyphenated article number ("ARTÍCULO 449-1.-", "Art. 426-6.-", LFPCA "58-10") is its own article,
  token `ART449H1` (the hyphen as "H", as US "12-1-11"); only digits after the hyphen and only before the heading's
  ".-" ("15-A" stays a letter suffix). Before, each was a `-DUPn` duplicate of the base article. The citation grammar
  reads "artículo 449-1" too.
- ADR-108: a US Code line "[(4) Repealed. ...]" / "[(b) Transferred]" is its own unit, not current (it was text of the
  unit before it). Texas: "Sec. 20A.02." (a chapter with a letter) is a section like "Sec. 20.02."
  (`extract_us_statutes.py`), and inside a Code of Criminal Procedure article "Sec. 2." opens a `parrafo` division
  ("Art. 11.071, Sec. 2"), so its subsections no longer collide as `-DUPn`.
- ADR-109: a list marker before a fracción's own shape ("- XIV Bis. La falta de ...") is dropped so the fracción is its
  own unit (never before a letter suffix: "- I I. ." is fake bold); lower-case "bis"/"ter" and "Quáter" are fracción
  suffixes; "VIII.- DEROGADA. P.O. ..." repeals its own line; live closing paragraphs after a repealed LAST item stay
  visible. The sentence splitter does not cut at "U.S.", "U.S.C.", "Fed.", "Civ." and the closed list of US citation
  abbreviations. Typed records repeat a law record's citations after each of its sentences. `conversar@v2` (adopted).
- ADR-110: declared preparations `glued-articles` (a heading Docling glued after a division name, a reform note or a
  repealed article starts its own line, never after a word that introduces a cross-reference) and `veracruz` (the
  Congress' page header kept once, headings without ".-" on their own line; read from the PDF's text layer). Every
  rule was checked to change only line breaks, the header and punctuation of four headings.
- ADR-112: declared preparation `slp` (San Luis Potosí, from the inbox): Docling's decomposed accents are NFC-composed and
  the mangled headings ("ARTCULO", "ART 12.-", "ART.-5.-", "ART. 7 · .-") restored; nothing else changes.
- ADR-121: Oaxaca is read from the PDF's text layer in its own mode (`pdf_text_layer.py --source oaxaca`: the page
  header dropped where it is printed, transitorio items and decree dates open paragraphs, a wrapped cross-reference
  never does), because Docling mixed lines of neighbouring articles; then the declared preparation `oaxaca`
  (transitorios headings, one block per transcribed decree, two broken headings). The default text-layer reading is
  unchanged.
- ADR-113: the declared preparations live in `app/ingestion/prep_mx.py` and a source names them in `CorpusDoc.prep`; the watcher
  applies them after Docling (or, for Word, LibreOffice: `app/ingestion/word.py`), so a reform of a prepared law is read like its seed.
- ADR-123: `CorpusDoc.reader = "text_layer"` makes the watcher read a PDF from its own text layer (`app/ingestion/pdf_text.py`,
  as Chiapas and Veracruz were loaded); a listing ranks names with a day-month-year date (groups `d`, `m`, `y`).
- Embedder window (ADR-095, 2026-12-01): Ollama serves bge-m3 with a 2 048-token physical batch by default, so an
  input over it failed with 413 although the model and `embedder_window` take 8 192. Every embedding request now asks
  `num_batch` = `num_ctx` = 8 192 (`app/ingestion/embedders.py`), and `OLLAMA_CONTEXT_LENGTH=8192` is set where Ollama
  starts. Not a threshold change: vectors of stored chunks (up to 1 987 tokens) were checked bit-identical. An input
  over 8 192 still fails loudly, never truncated.
- Navigation chunks (índice, tabla de contenidos, lists of articles) get `is_navigation=true` and
  are excluded at query time. They list every heading of the code and out-rank the articles they
  point to.
- A reform retires the previous version at the new version's `valid_from` when it is known (ADR-050), never at the
  day the reform was detected; `python -m app.ingestion.validity [--apply]` corrects stored overlaps (dates only).
- Byte-identical text across versions is expected (a reform touches art. 47, not art. 48). The
  eval treats identical text as equally valid gold only within the session's vigencia scope.
- Every parsing bug becomes a fixture first, then the fix. Required pathological fixtures: DOF
  multi-column page, article without fracciones, nested inciso a)/b), fracción with sub-párrafos,
  “Artículo Xº Bis”, derogated article, transitorios, duplicate headings across books,
  empty node, unclosed quote/table. Property tests: no chunk crosses a node; concatenated chunk
  text covers each article with no loss or duplication; every `cite_id` unique and parseable.

- Documents that are not statutes (ADR-025, `normalizer_generic.py`): a section (clause opener, heading line,
  or a bounded group of loose paragraphs) is typed `articulo` = the context unit; its paragraphs are `parrafo`
  = the retrieval unit; a bare heading travels with the paragraph it introduces; a block over 4 000 characters
  is cut at sentence ends. Shape only, nothing inferred. Citations use the document's own section names.

## Versioning (DEVELOPMENT.md invariant 5, ADR-006)
- Chunk rows carry `embedding_model`, `embedding_revision`, `chunker_version` and the chunk
  thresholds. Query embeddings must use the same model+revision as the rows they search.
- Re-embed / re-chunk builds a new generation aside and flips it atomically; failure leaves the
  live generation untouched. Incremental ingestion is by content checksum, one transaction per
  document.
- Implementation (ADR-006, migration 0015): `doc_nodes.generation` / `chunks.generation`, one `active` row in
  `index_generations`, a RESTRICTIVE `generation_scoped` policy (every role under RLS sees and writes only the active
  generation, so no query names it), `cite_id` unique per tenant AND generation. Procedure for a chunker or embedder
  change: bump `CHUNKER_VERSION` (ingestion then refuses to write into the old live set), `rebuild build`, run the
  golden suite with the new generation active (`rebuild activate N`), keep it only if no case is worse, otherwise
  `rebuild rollback` and revert the code. A law is rebuilt only if its source still hashes to the stored checksum; a
  firm document (original never stored) from its own tree, and only if every unit keeps its id and text.

## Retrieval defaults (tune only via eval evidence)
- Semantic arm: top 40, cosine, prefiltered. Lexical arm: top 40, websearch_to_tsquery, prefiltered.
- Fusion: RRF k=60 → top 20. Rerank: dense cosine → top 5 (ADR-042 D, 2026-11-28; was 8: same golden outcomes,
  4x fewer regenerations, p90 answer 72 s -> 49 s). The rerank scores breadcrumb + text, as the chunk was embedded
  (ADR-122, `rerank_breadcrumb`, 2026-12-21: τ 0.60 recalibrated on it; answer cases refused by the gate 24 -> 2).
- Determinism: RRF and every sort break ties by a stable secondary key (`cite_id`), never by
  insertion or DB order, so a run is reproducible and `--compare` diffs are real. Property test:
  same inputs → same ranking, and fusion depends only on ranks (never on raw scores).
- The lexical arm folds accents and case per language (`unaccent` + the `spanish`/`english`
  tsvector config; “articulo 47” must match “artículo 47”, “regresion”-style misses are bugs).
  Do not emulate stemming with hacks; the semantic arm covers morphology. Covered by a test that
  runs in `doctor` too.
- Refusal threshold τ: rerank score; if max < τ → structured refusal, NO LLM call (ADR-005, 007).
- Parent expansion via ltree ancestors; dedupe by parent node_id; context budget 12k tokens.
  Fewer good fragments beat many mediocre ones (more context degrades weaker models): measure
  top-8 vs top-5 expansion on faithfulness before raising any budget.
- Hard filters: tenant (RLS), country/level/state/municipality, is_current. Soft boost: legal_domain.
- State law first (ADR-054 B, `retrieval_local_first`): in an MX state/municipal session the session's own units
  that clear tau rank ahead of the federal-matters-only codes (CCF, CPF); nothing is dropped.
- Lexical breadcrumb weight (`setweight` A/B on the title/hierarchy vs body) is a tunable, not a
  constant of nature: sweep it (e.g. 0.1…4) and keep the value that improves without sinking any
  category. Library-RAG chose 0.5; heavy title weight favors large codes.
- Baselines before optimization: record semantic-only, lexical-only, RRF and RRF+rerank as
  separate runs. Recorded 2026-11-29 (ADR-065, `retrieval_arms`, `retrieval_rerank_order`): on the AI-drafted
  suites the semantic arm alone equals hybrid and the rerank only lowers distractors; re-run on lawyer cases. A piece that does not improve the metrics is removed (Library-RAG: reranker +0.12
  recall@8, but a CPU-reranker fallback was 20× slower for no recall gain).
- Query translation / follow-up rewrite (ADR-009): the original query keeps its top-N ranks;
  translated/rewritten searches only fill remaining slots. No equal-weight fusion. Translation
  applies to the lexical arm only (WS3.T06) and never touches the jurisdiction predicate.
- Calibrating τ (ADR-007): hand-built probe sets first (covered vs absent topics, several
  wordings each), then the golden suite. Report the per-topic best score; synonyms can differ by
  0.7+. Store τ and the probe-set run id with every release.

## Citation validator
- Extract all `[cite: X]`. Each X must be in THIS query's retrieved set (= the ids actually rendered
  into the context; a hit dropped by the budget was never shown and is not citable) — else regenerate once
  with explicit feedback; if it persists → refusal. Log every verdict to audit_log.
- The validator is a pure function returning a frozen result
  (`cited`, `invalid`, `placeholders`, `refused`, `grounded`); `grounded` = not refused, ≥ 1 valid
  cite, zero invalid, zero placeholders. The parser accepts grouped ids (`[cite: A; B]`,
  `[cite: A, B]`), tolerates case/whitespace variants, and dedupes in order of first appearance.
- Refusal detection: the exact `<insuficiente>…</insuficiente>` block is the contract. Prose that
  reads as a refusal without the block ("no encontré…", "I could not find…") is a format
  violation: the system discards it and emits the real block (it never reaches the UI as an
  answer, and it is logged as a verdict).
- Reject orphan placeholders: a literal `[cite: X]`, `[cite: CITE_ID]` or any example marker copied
  from a prompt is a failure, not a citation. Prompt examples use obviously fake ids that the
  validator denylists.
- Verbatim quotes: any text the answer puts in quotation marks as statute/case text must appear in
  the cited fragment after folding accents, case and whitespace, with a minimum run of N
  consecutive words (config) so a trivial match does not pass. Non-matching quote → same
  regenerate-once-then-refuse path.
- Sentence units: a period after an abbreviation + number ("art. 47"), an inline enumerator after `;` `:` `, y`
  ("…; II. Si…") or an ordinal before a lower-case word ("artículo 1°. de la…") does not end a unit; a numeral at a
  real sentence end ("…fracción II. El patrón…") still does (tests/validation/test_unit_splits.py).
- Coverage: every sentence asserting legal content needs a cite or a `[razonamiento estratégico]`
  tag (adversarial workflow only).
- Regeneration feedback for a non-verbatim quotation includes the closest EXACT passage of the cited fragment
  (code-found, `closest_passage`, ratio >= 0.8; none when nothing is close): the model gets the source's words to
  copy or must drop the quotation marks. The verbatim rule itself is unchanged.
- Refusal text is produced by the system, from the fixed `<insuficiente>` structure; the validator
  never asks the model to write it.
- Grouped ids (ADR-064): `A; B`, `A, B`, and `A B` when every space-separated token is a whole cite_id; a group
  mixing ids and words stays one (invalid) token. The page's `splitIds` reads groups the same way.
- Bare brackets (ADR-075): `[A; B]` with the `cite:` marker omitted is read as `[cite: A; B]` only when every token
  is a whole cite_id; normalized before every check and in the delivered text (`validator_bare_cites`).
- The validator proves provenance, not faithfulness: right cite + inverted summary passes. The
  NLI/judge tier is a net, and its agreement with lawyer grading is measured and logged
  (`eval-runner` skill) before it is allowed to gate anything.
- cite_id format: `{COUNTRY}-{SCOPE}-{CODE}-{NODE}-v{VERSION}` e.g. `MX-FED-LFT-ART47-FRACII-v2025.06`.
  Client-file chunks use the disjoint namespace `CF-{FILE}-{NODE}` (DB CHECK, ADR-010); a cite_id
  is unique per tenant, and the validator only ever resolves ids inside THIS query's retrieved set.
- Vector queries set `hnsw.iterative_scan = 'relaxed_order'` per transaction (ADR-011). A selective
  jurisdiction filter is answered by the prefilter index with exact ranking; HNSW serves the
  unselective case. Do not "fix" the former into an ANN scan.
- Citable units (ADR-020): an expanded article lists in `also` every citable unit rendered inside it (same
  document version, no navigation chunks, current only unless historical), not just the hits; the UI names
  them from `Fragment.unit_names`. Switch: `context_citable_units`.
- Context assembly (WS3.T05): hits that share a parent article are deduped into ONE `<fragmento
  cite_id="FIRST" also="OTHER ..." cita="...">`; every id in `cite_id`/`also` is in the retrieved set
  the validator checks. The budget is measured on the RENDERED context (tags included); an article
  that does not fit falls back to the chunk text, then assembly stops. `<fragmento` inside statute
  text is neutralized (`&lt;`); everything else stays verbatim.
- `refusal_tau` defaults to None and the gate refuses to run on it: tau is calibrated (ADR-007).
- Validator implementation (WS5.T01/T02): `app/validation/`. The verbatim check runs against the fragment
  cited IN THE SAME SENTENCE (a quote that exists in a different retrieved fragment still fails); sentence
  terminators inside quotation marks never split a unit. Only the exact `<insuficiente>` block is a model
  refusal, and even then its content is discarded: the system emits `<insuficiente>{reason_key}</insuficiente>`.
- Decree lists (ADR-051, `app/validation/decrees.py`): a sentence that cites a transitorio (`-TRANS`) whose text is a
  reform decree's list, and says article X was repealed / reformed / added, must find X under one of its verbs in a
  cited decree's list; otherwise `decree_mismatches` -> regenerate once -> refusal. Numbers before a chunk's first
  verb are `unknown` and defer to the expanded article's own list.
- Typed records (ADR-033, adopted 2026-11-28 for Dossier Builder on schema-capable local clients; `typed_records_workflows`, `()` turns it off): the model
  answers `{"records": [{section, kind, text, cites}]}` under a JSON schema (Ollama `format`); code renders them into
  the workflow's text, writes section (V) from the cited ids, and validates the rendered text with the SAME checks.
  `law` needs a citation; `analysis` is rendered with `[análisis propio]`; `framing` is the only uncited, untagged
  kind and is accepted only if it opens with a closed list of transition phrases, uses no normative verb, names no
  law, article, legal term or date, has no quotes, fits a word limit, and all framing stays under a share cap
  (`records.framing_problem`). Failures go to `record_problems`. A label alone never makes a sentence framing.
