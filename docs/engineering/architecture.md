# Architecture Rules

## Service boundaries
- `app/api/` — FastAPI routers. Thin: auth, SessionContext validation, delegation. No business logic.
- `app/rag/` — query analysis, jurisdiction predicate, hybrid search, rerank, parent expansion.
- `app/prompts/` — versioned templates (jinja), loaded read-only. Layer composer in `composer.py`.
- `app/orchestration/` — LiteLLM client, task-alias routing table, fallbacks.
- `app/validation/` — citation parser, existence/coverage checks, regeneration loop; `decrees.py` reads a reform
  decree's list of reformed/added/repealed articles (ADR-051); `records.py` parses, checks and renders typed records
  (ADR-033, Dossier Builder on local clients, `typed_records_workflows`).
- `app/ingestion/` — Docling wrapper, legal normalizer grammars, chunker, embedder (Celery tasks only).
- `app/db/` — SQLAlchemy models, RLS session middleware, migrations (alembic).
- `app/api/files.py` + `app/ingestion/extract.py` + `normalizer_generic.py` (+ `pdf_read.py`, `ocr.py` for scanned
  pages, ADR-030) — the firm's own documents
  (ADR-025): upload, text extraction in memory, one background thread, status in `client_files`.
- `app/corpus/` — reading the corpus without a model: reform lineage (`lineage.py`, ADR-017) and the brief
  verifier's grammar (`verify.py`, ADR-019). `app/ingestion/watch.py` + `reform.py`: the reform watcher, the only
  network-using component (official URLs of `corpus.py`).
- `app/agents/` — multi-step pipelines (ADR-055): code-orchestrated steps, budgets from settings; `compare.py`
  answers one question per chosen jurisdiction through `answer_query` (ADR-057); `runs.py` runs it in the
  background with its cells persisted in `pipeline_runs` (ADR-061, `/compare/runs`); `debate.py` runs automatic
  sparring rounds of a case (ADR-058, `/conversations/{id}/debate`).
- `app/ingestion/rebuild.py` — index generations (ADR-006): builds the next generation of doc_nodes/chunks aside as
  the superuser, switches it in or back in one transaction, prunes a retired one. `doctor` checks that exactly one
  generation is active and that it was cut by the code's chunker.

## Interfaces and config
- The pieces most likely to change are `Protocol`s injected from settings, never imported
  concretely: `Embedder`, `Reranker`, `LLMClient` (LiteLLM-backed), `ObjectStore`.
- No magic values in code: τ, k values, RRF k, context budget, chunk thresholds, validator retries
  and model aliases live in typed settings (pydantic-settings), overridable per environment.
  A threshold that changes chunks/vectors is also stored with the data (DEVELOPMENT.md invariant 5).
- Settings are validated at startup, not at first use: for each alias, `context_budget +
  max_answer_tokens ≤ model context window`; every LLM call has its own `*_max_tokens`
  (validator regeneration, utility tasks, translation); `rerank_top ≤ rrf_top ≤ arm_top`.
  An invalid combination refuses to boot.
- Pin, don't trust memory: each alias resolves to an exact provider model id (dated snapshot
  where offered), recorded in settings with the date it was verified against the provider's own
  documentation (never from training knowledge). Every eval run stores the resolved ids; a change
  of resolved id is a model change and requires a golden run (invariant 2). Embedder and reranker
  are pinned by name + revision/version the same way.
- Domain objects (`Chunk`, `Hit`, `Verdict`, `SessionContext`, `Answer`) are frozen typed models;
  layers never exchange loose dicts. `mypy --strict` over `app/`.
- Every ADR that names a tripwire ("revisit at >N") registers it as an ops alert (PLAN WS7.T05).

## ADR log (append-only; new decisions go here with date + rationale)
States: **Proposed** · **Accepted** · **Superseded by ADR-NNN** · **Rejected**. An accepted ADR is
never edited except its state; a change is a NEW ADR that supersedes it. A decision that rests on
missing data stays Proposed with a "Pending: <exact datum that closes it>" line. A measured
decision cites the numbers and the run id (`evals/runs/...`). New ADRs use the full format
(Context · Options · Decision · Consequences) from the `decision-record` skill; ADR-001–005
below are the original one-liners and are Accepted.

- ADR-001: Postgres as single perimeter (relational+vector+FTS under one RLS). Revisit at >50M chunks.
- ADR-002: Pooled multi-tenancy + PUBLIC_CORPUS synthetic tenant. Migration path: schema-per-tenant for enterprise tier.
- ADR-003: LiteLLM proxy self-hosted; task aliases, provider-agnostic app code.
- ADR-004: Docling for parsing; custom legal normalizer owns node typing. Docling gives typography, we give legal semantics.
- ADR-005: Refusal threshold τ applied post-rerank; refusal short-circuits before LLM call.
- ADR-006 (Accepted 2026-11-26, generation column chosen by the product owner): Version guards. Chunks store `embedding_model`, `embedding_revision`,
  `chunker_version` and the chunk thresholds; retrieval filters on the active embedding version;
  re-embeds are built aside (shadow generation) and swapped atomically, never in place; a
  thresholds-only override that changes chunks without bumping `chunker_version` is the failure it
  prevents. Source: Library-RAG rule 6 / ADR-003, 004. Pending: choose generation-flip mechanism
  (`index_generation` column vs shadow table) in WS2.T08.
  Implemented 2026-11-26 (migration 0015, `app/ingestion/rebuild.py`): a `generation` column on doc_nodes and
  chunks, not a shadow table; `index_generations` holds one `active` row, `app_generation()` is the default of
  every new row, and a RESTRICTIVE `generation_scoped` policy shows and lets every role under RLS write only the
  active generation, so no existing query changed. `documents` are not versioned (lineage, firm files and alerts
  keep their rows). The rebuild runs as the superuser (an explicit step), writes generation N+1 aside and stops
  instead of writing a different corpus: a law's source must hash to its stored checksum, a firm document (whose
  original is never stored, ADR-025) is rebuilt from the text of its tree and must keep the same ids with the same
  text. `activate` (refused while a live document has no tree in N: `fill`) and `rollback` are one transaction;
  `prune` never touches the active generation. `doctor` checks one active generation, none half-built, and that
  the live index was cut by the code's chunker (otherwise ingestion refuses, invariant 5). Evidence: 8 tests in
  `tests/test_index_generations.py`; on the real corpus (20 473 chunks, 10 documents including one firm contract)
  generation 2 was built in ~15 min with bge-m3 on CPU+GPU, activated, measured and rolled back (ADR-049). Found
  while building it: the migrator is under FORCE RLS, so generation 1's model and chunker are recorded by the
  first rebuild, not by the migration; ltree orders labels as text (`s10` before `s2`), so a document's
  sections are read by `ordinal` (the rebuild's own unit check caught it before anything was written).
- ADR-007 (Accepted 2026-11-27, chosen by the product owner; (c) measured and rejected): The refusal is a system action, and τ is calibrated, not guessed.
  (a) The `<insuficiente>` block is emitted by code on τ-miss and on validator failure; the LLM is
  never asked to "decline in its own words" (measured: it explains that nothing was found and
  still fills layers). (b) τ is set from two hand-built probe sets (covered / absent topics, ≥ 20
  each, several wordings per topic) before the golden suite, and stored with the run. (c) Evaluate
  whether the gate should require ≥ m fragments above τ instead of max ≥ τ (Library-RAG gate:
  ≥ 2 sections ≥ 0.4). Pending: probe-set scores on the seeded corpus (WS3.T04). Does NOT change
  invariant 4.
  Closed 2026-11-27. (a) and (b) are in the code (system-written `<insuficiente>`; τ = 0.58 from the probe sets,
  `tau-20261107T212422Z`). (c) measured on index generation 4 (`tau-20261127T210329Z`, 81 covered / 66 absent
  AI-drafted wordings): gating on the m-th best score separates worse, AUC 0.935 (m = 1), 0.923 (m = 2), 0.913
  (m = 3); to refuse >= 95 % of absent wordings m = 1 needs τ 0.61 and answers 73 % of covered, m = 2 needs 0.605
  and answers 65 %, m = 3 needs 0.595 and answers 58 %. At τ = 0.58, m = 2 would answer 76.5 % (vs 87.7 %) and refuse
  90.9 % (vs 80.3 %), which m = 1 beats at τ = 0.60 (78 % / 91 %): m = 1 is better at every operating point, so
  `refusal_min_fragments` stays 1. τ = 0.58 re-confirmed on generation 4: identical rates to generation 1 (87.7 %
  covered answered, 80.3 % absent refused). `evals.calibrate_tau` now reports the m sweep, the τ in force and the
  index generation with every run. Pending: lawyer review of the probe sets (they are AI-drafted).
- ADR-008 (Accepted 2026-11-27, confirmed by the product owner): Multi-source synthesis stays direct generation over the
  expanded context. No map-reduce / per-document summarization as default in Dossier Builder or
  Adversarial. Evidence (Library-RAG ADR-017): fidelity 0.87 → 0.58, correct abstention 2/3 → 0/3,
  4× latency. Reopen only with a golden-suite run that beats direct on faithfulness AND refusal
  accuracy.
  Closed 2026-11-27: the code synthesises by direct generation only (no per-document summarisation exists); the
  reopen condition stands.
- ADR-009 (Accepted 2026-11-27 as a standing rule, confirmed by the product owner): Rewritten, translated and follow-up queries never replace the
  user's own query. The original query's top-N keep their ranks; secondary searches only fill the
  remaining slots; equal-weight RRF across variants is not used. First messages are searched as
  written. A rewrite can never alter jurisdiction/tenant (those come only from SessionContext).
  Evidence (Library-RAG ADR-038, 052): equal weight cost 6 pts recall@8 on the original set and
  synthesis recall 0.54 → 0.43–0.48. Pending: measure on the bilingual golden category (WS3.T06).
  Closed 2026-11-27: no query rewriting or translation exists today, and follow-ups are searched as written
  (ADR-016 c); the rule binds whichever is built first. The bilingual measurement stays pending until then.

- ADR-010 (Accepted 2026-11-27, (a) and (d) confirmed by the product owner): Deviations from the blueprint's DDL made while building WS1.
  Context: the blueprint's `chunks.cite_id UNIQUE` is a cross-tenant existence oracle (tenant A
  inserting a cite_id learns from the conflict that B holds it), its policies let a session
  anchored on PUBLIC_CORPUS write it, and `current_setting('app.tenant_id')` raises (or, once
  set, falls back to public rows) instead of failing closed. Decision: (a) `UNIQUE (tenant_id,
  cite_id)` plus disjoint namespaces — client-file ids start `CF-`, public ids never do (CHECK);
  (b) policies are fail-closed: no `app.tenant_id` ⇒ zero rows, public corpus included; (c) the
  app role can never write PUBLIC_CORPUS, only `corpus_ingestor` (insert/update, no delete);
  (d) a fourth role `legalai_provisioner` is the only writer of `tenants`; (e) product tables
  (users, sessions, dossiers, audit_log) are tenant-private — the "own tenant OR PUBLIC_CORPUS"
  read rule applies only to documents, doc_nodes and chunks; (f) every child row references its
  parent through a composite FK that includes `tenant_id`; (g) `chunks.country/level/state_code/
  municipality/doc_type/language/legal_domain/jurisdiction_id` are derived by trigger from the
  document and the catalog; (h) the anchor is `set_config('app.tenant_id', :t, true)` because
  `SET LOCAL` cannot take bind parameters. Consequence: citations to client files need the
  `CF-` prefix (rag.md); client-file cite_ids may repeat across tenants. Pending: user
  confirmation of (a) and (d), the two that change contracts other workstreams consume.
  Closed 2026-11-27: every point is in the schema and covered by tests/test_tenant_isolation.py and
  tests/test_schema.py; the owner confirmed (a) and (d).
- ADR-011 (Accepted 2026-11-27, confirmed by the product owner): Retrieval plan shapes under RLS, measured on 3 000 chunks
  (tests/test_schema.py). A selective jurisdiction filter is served by `chunks_prefilter_idx`
  and the survivors are ranked exactly (no ANN); an unselective query uses HNSW with the RLS
  predicate as a scan filter, so every vector query sets `hnsw.iterative_scan` per transaction
  (else a filtered top-k can come back short). Consequence for WS3: do not force HNSW for
  selective sessions (a municipal session is exact search, by design). Pending: re-measure at
  corpus scale (WS2.T07 seed) and at 50M-chunk tripwire (ADR-001).
  Closed 2026-11-27: `hnsw.iterative_scan` is set on every vector query (app/rag/search.py). Measured the same day
  (tests/test_schema.py): a filter keeping 12.5 % of 3 000 rows sits on a cost tie between the two plans and flipped
  with the HNSW index's size statistics; at 3 % the prefilter plan wins clearly. Caveat: a real state or municipal
  session also stacks federal law, so it is rarely selective in this sense; "a municipal session is exact search"
  is not guaranteed, but results are correct either way (iterative scan). Re-measuring at corpus scale and at the
  ADR-001 tripwire stays open.
- ADR-012 (Superseded by ADR-014 for the embedder window, 2026-11-07): Chunk size vs the embedder window. Context: Cohere
  embed-multilingual-v3.0 accepts 512 tokens (1024 dims) and `truncate` defaults to `END`, i.e.
  text past the window is dropped silently (docs.cohere.com/docs/cohere-embed and /reference/embed,
  read 2026-11-06). rag.md's `max_tokens` 800 would be truncated by the vector arm. Options:
  (A) keep embed-v3, lower `max_tokens` to 400 so breadcrumb + text fit in 512, always send
  `truncate=NONE` so an overflow fails loudly; (B) embed-v4.0 (128k window) — its default is 1536
  dims, 1024 is selectable, and it changes the model pinned in ADR-006; (C) keep 800 and accept
  truncation (rejected: violates the zero-silent-loss rule). Decision (provisional): A, implemented
  as `ChunkThresholds(max_tokens=400, embedder_window=512)`, refusing any max > window; thresholds
  are stored per chunk. Consequence: more, smaller chunks (re-measure parent expansion budget);
  token counts use `ApproxCounter` (x1.3 words) until the Cohere tokenizer is wired in WS2.T06.
  Pending: golden run comparing A vs B once WS5.T04 exists; user choice A/B.
- ADR-013 (Accepted 2026-11-27 for the default, confirmed by the product owner; retention length pending): Tenant offboarding and the audit log. Context: `audit_log` is
  append-only for every role (privileges + trigger, ADR-010) and holds `query_text`/`output_text`, i.e.
  client content; offboarding must "leave no trace" (WS7.T06) yet a firm may owe a retention period.
  Options: (A) erase it with the rest, as an explicit superuser step that bypasses the trigger in one
  transaction; (B) retain it for a contractual period, then erase; (C) retain forever (rejected: client
  content outlives the contract). Decision (provisional): the code supports A and B; the DEFAULT is
  retain (`PostgresStore(audit="retain")`), erasure must be asked for explicitly, and the tenant row is
  tombstoned (`status='suspended'`), never deleted. Consequence: offboarding is only "zero traces" once
  the retention period is chosen. Pending: user/legal choice of A vs B and the retention length.
  Closed 2026-11-27 for the mechanism: both options exist (app/tenancy/stores.py), retain is the default, erasure is
  explicit. The retention length is a legal decision per firm and stays pending; until it exists, nothing is erased
  without an explicit request.
- ADR-014 (Accepted 2026-11-07, chosen by the product owner): The demo runs 100% locally. No provider,
  API key or network call is involved. Stack: Ollama on loopback serves (a) the embedder `bge-m3`
  (1024 dimensions = the existing column, multilingual es/en, 8192-token window; revision = model
  digest `790764642607`), (b) `gemma4:26b-a4b-it-qat` for drafting/adversarial/heavy and
  `qwen3:4b-instruct-2507-q4_K_M` for utility/fallback. Pins (digest, context length, date, source) are
  generated from the runtime into `config/models.local.yaml` and checked for drift. Consequences:
  (1) ADR-012 is superseded for the window: chunk thresholds return to rag.md's 80/800 tokens, counted
  with the REAL bge-m3 tokenizer (about 1.4 tokens per word; the old x1.3 approximation under-counted
  ~8%); the real corpus now has 0 chunks over the window and 46-90% fewer sub-minimum chunks;
  (2) Cohere embed-v3 is not used, so its 512-token window and `truncate=END` hazard disappear;
  (3) changing embedder or thresholds is a new generation (ADR-006), built aside; the first real
  ingestion defines the baseline, so there is no golden "before" for this switch;
  (4) the installed torch is CPU-only (no CUDA): a cross-encoder runs on CPU. Rerank = dense cosine
  (baseline) vs bge-reranker-v2-m3 cross-encoder is decided by `evals.calibrate_tau` (AUC and the
  false-refusal cost), not by assumption. Pending: lawyer review of the AI-drafted probe sets; golden
  suite before/after for any later change of model, prompt or threshold.
- ADR-015 (Accepted 2026-11-07, chosen by the product owner): Coverage stays STRICT. Context: with the real
  local model (gemma4:26b), 7 of 12 long-form queries were answered (baseline and after the verification
  fixes, identical: 1-2 cases of difference is noise). Every one of the 10 failing attempts inspected failed
  ONLY on coverage: correct closing sentences ("Asimismo, existe una figura de intereses moratorios...") with
  no citation; zero invented ids, zero non-verbatim quotations after the fixes. Options: (A) keep strict,
  (B) demote an uncited sentence to a shaded "Assistant analysis - no normative support" and deliver the
  answer, (C) allow a second regeneration. Decision: A. The contract "no uncited legal assertion reaches the
  user" is not relaxed; the answer rate is improved only by instructions (workflow prompt versions) and by
  verification bugs fixed, each measured. Consequence: long enumerations (art. 47 has 15 fracciones) are
  refused some of the time; the refusal is a first-class output, never an error. Revisit with a golden run
  (WS5.T04) and lawyer-reviewed cases before reconsidering B. Evidence: PLAN.md log 2026-11-07, runs in
  `evals/runs/`.
- ADR-016 (Accepted 2026-11-08, chosen by the product owner): Three workspaces (Conversar, Investigación,
  Argumentar) with persisted conversations. Context: the single-query page became three pages modeled on the
  Library-RAG layout (top navigation, history sidebar, composer, sources panel). Decisions: (a) structure from
  Library-RAG, identity from Brand.md v1 (no colour/type change); (b) conversations and cases persist in
  Postgres (`conversations`, `messages`): tenant-private RLS template, listed per user, in the isolation
  registry and the offboarding erase order; a user may delete a conversation (the audit log keeps its own
  copy per ADR-013); (c) follow-ups: every message is searched AS WRITTEN (ADR-009); the ids already cited
  in the same conversation are carried, loaded under the same jurisdiction predicate and embedding
  generation, placed AFTER the current hits and only into the remaining context budget; the tau gate looks
  at the current query's hits only (invariant 4); jurisdiction, persona and language are fixed when the
  conversation is created (changing them is a new conversation, never an inference); the model sees the
  last N exchanges in the USER turn, clipped (free text never enters the system prompt); (d) sparring: a
  case holds facts, the user's side (closed list) and claim; each round the user writes an argument and
  asks either for the opposing counsel's attack (`adversarial@v1`) or to strengthen it (`argumentar@v1`);
  the retrieval query is the argument as written. Consequences: two new workflow prompts
  (`conversar@v1`, `argumentar@v1`) measured with ad-hoc real-model runs until the golden suite exists
  (WS5.T04); N, the history clip and the carry limit live in settings. Pending: golden before/after for
  both prompts; lawyer review of the side catalog.
- ADR-017 (Accepted 2026-11-08, chosen by the product owner): Scheduled reform watcher (ETL) with network
  egress confined to ingestion. Context: ADR-014 says the demo makes no network call; the product owner chose
  a scheduled download of official sources over a local inbox only or a manual button. Options: (A) local
  inbox only (ADR-014 untouched; a change is detected only if someone brings the file), (B) inbox + explicit
  download button, (C) scheduled download. Decision: C, amending ADR-014 for ingestion ONLY: (a) the query
  path (retrieval, models, validator, UI) still makes no external call; only `app.ingestion.watch` does, from
  a registry of official URLs in `app/ingestion/corpus.py` (closed list, never a user-supplied URL);
  (b) conditional GET (ETag / Last-Modified, then sha256); a 401/403/429 or a robots/bot block is recorded
  and the source is skipped, never evaded; generic User-Agent, one request per source per run; (c) a changed
  file is parsed by the same Docling path as the seed and ingested as a NEW document version through
  `ingest_document` (same embedding generation, invariant 5; the old version is retired, never deleted,
  invariant 3); (d) the change is diffed per citable unit (`cite_id` without its version suffix) into
  `corpus_changes` + `cite_lineage` (unchanged / amended / derogated / removed / added); (e) the processes
  adapt from the lineage, not from guesses: carried ids of a conversation follow `unchanged` successors,
  every conversation, matter source and verification that cites an amended/derogated/removed id raises an
  alert, the navigator shows the version history, and `doctor` warns when tau was calibrated on an older
  corpus; (f) a local inbox (`data/corpus/inbox/`) is also read, for sources without an official URL.
  Consequences: the machine needs internet for that job only; a reform re-embeds the whole law (minutes on
  CPU; reusing vectors of unchanged text is an optimization left open); the golden set and probe sets cite
  versioned ids and must be re-pointed after a reform (alert, not silent). Pending: per-source robots/terms
  review by a person; reuse of unchanged vectors measured.
- ADR-018 (Accepted 2026-11-08, chosen by the product owner): Matters (asuntos) with per-matter membership,
  enforced by RLS. Context: conversations were private to their author by an application filter only.
  Decision: (a) a second anchor `app.user_id` (set with `app.tenant_id` in the same `set_config` call,
  fail-closed: unset = NULL) and SQL helper `app_user_id()`; (b) `matters` is visible to its creator and its
  members (`matter_members`); notes and saved sources inherit the matter's visibility; (c) conversations and
  verification reports gain an optional `matter_id` and a RESTRICTIVE policy: visible to their author OR to
  the members of their matter; `messages` inherit their conversation's visibility; (d) `matter_members` stays
  tenant-private (a policy on it that read `matters` would recurse): it holds only ids, and the API lists
  members only of matters the caller can see; (e) only the matter owner adds/removes members, renames or
  deletes it (application rule over the RLS floor). Consequences: every product query on these tables must
  anchor the user; an unanchored transaction sees none of them (tested). The isolation registry lists more
  than one policy kind per table.
- ADR-019 (Accepted 2026-11-08, chosen by the product owner): Citation verifier for external documents keeps
  the report, never the document. Context: a brief can hold privileged client content. Decision: the text or
  PDF is processed in memory (a PDF goes through a temporary file deleted in `finally`); citations are
  extracted by deterministic code against a closed catalog of law names and resolved to `cite_id`s; checks
  are code only (exists, is current, quoted text matches verbatim after folding, with the same
  `min_quote_words` as the validator); no LLM judge (anti-roadmap). The stored report holds normalized
  references, statuses and cite ids, NOT the brief's text nor its quotations; the audit row records counts
  only. Consequences: a quotation that does not match cannot be shown later (only that it did not match);
  references to laws outside the corpus are reported as such, never guessed.
- ADR-020 (Accepted 2026-11-08, option A chosen by the product owner): Every citable unit rendered inside an
  expanded article is citable. Context: Argumentar answered 0/4 with the local model; the audit log showed the
  whole art. 47 rendered (parent expansion) while only the retrieved fracciones were in `also`, so a correct
  citation to fracción II, whose text the model had read, was rejected as invalid; the core already says "use
  only the ids of cite_id and also", so the model was guessing a real id that was not offered. Options: (A) list
  the units of an expanded article in `also` and make them citable (verbatim check against the article text, as
  for any `also` id); (B) a v2 of the case prompts against unmarked framing sentences; (C) both. Decision: A
  first, alone (B only if coverage failures remain), behind `context_citable_units` (default on). It aligns the
  code with rag.md ("retrieved set = the ids actually rendered into the context"); provenance is unchanged: no id
  is citable whose text was not shown. Units: same stored document version, no navigation chunks, non-current
  only when the session asked for historical text. Consequences: more ids in `also` (tokens counted in the
  budget); the gate still looks only at the query's own hits. Measured (ad hoc, 10 turns x 2 reps, gemma4:26b,
  `evals/runs/adr020-{before,after}-20261108.jsonl`): attempts with invalid citations 7/20 -> 0/20; answered
  Conversar 4/4 -> 4/4, Investigación 0/2 -> 0/2, Argumentar 0/4 -> 0/4 (no regression, no gain in outcomes:
  2 reps is noise-level). Every remaining failure is coverage: unmarked framing/strategy sentences in the case
  workflows (B's target) and, in research, list items split off a cited sentence; plus quotations of the USER's
  own argument flagged as non-verbatim statute text. Pending: golden suite (WS5.T04).
- ADR-021 (Accepted 2026-11-08, authorized by the product owner): A tag at the start of a line labels that line.
  Context: in Argumentar the real model writes "* **[razonamiento estratégico] Falacia:** Usted da por sentado...
  No obstante, ..."; only the first sentence counted as tagged, the rest as uncited legal assertions. Decision: a
  `[razonamiento estratégico]` (strategic workflows only) or `[análisis propio]` written before the line's first
  sentence terminator labels every sentence of THAT line (a tag alone on its line keeps labelling the paragraph,
  as before). Also closed a pre-existing hole: a tag written after a period used to stay inside the PREVIOUS
  sentence's unit (the splitter never cut before "["); now it starts the next unit (it never cuts before
  `[cite:`). Trade-off, accepted knowingly: this relaxes ADR-015's strict coverage for tagged lines; a legal
  claim inside a tagged line is shown as model reasoning (Brand.md §3, "sin respaldo normativo"), never as a
  citation, and any `[cite:]` in it is still validated. Evidence: re-validating the 16 stored attempts of the
  last real-model run with the same outputs: 0 accepted -> rejected; Argumentar's uncovered sentences drop
  (e.g. 14 -> 11) but no attempt passes: what remains is untagged framing, "Fuente faltante:" lines and action
  lists (option B). No live run was made for this rule alone.
- ADR-022 (Accepted 2026-11-08, option C chosen by the product owner): Explicit references are resolved, not
  ranked. Context: golden gd2-009 ("artículo 123, apartado B, fracción XIII de la Constitución") and gd2-025
  ("¿Qué decía el artículo 525 de la LFT?", historical session) were lost: the dense reranker cannot tell
  "art. 123 fracc. XIII CPF" from "art. 123-B-XIII CPEUM" (gold at rerank position 8-9 either way) and it scored
  the bare text, without the breadcrumb that names the unit; and a short unit stays under tau. Measured
  alternatives (retrieval-only, `evals/runs/golden-*-retrieval-{before,A,B,AB}`): (A) OR the lexemes of the
  lexical arm (websearch_to_tsquery ANDs them and returned 0 rows for natural questions): fixed gd2-009 by one
  rank position (noise), flooded the arm with long transitorios; (B) rerank breadcrumb + text: fixed gd2-025,
  changes the score scale (tau must be recalibrated); A+B lost gd2-009 again. Decision: (C) the citation grammar
  of the brief verifier (ADR-019) resolves references whose law is NAMED in the query to `cite_id` stems; the
  units come from `hits_by_stem` under the SAME jurisdiction predicate, embedding generation and vigencia
  filter (a named law outside the session is never pinned), go first, and an existing named unit passes the
  tau gate (the validator still checks every citation and quotation). "la Constitución" alone now names the
  CPEUM (not a state constitution). Retrieval-only result: recall@8 0.90 -> 1.00, 0 cases worse, leakage 0,
  gate refusals on refuse cases unchanged. A and B stay off (`lexical_match`, `rerank_breadcrumb`), measured
  and recorded; B is a separate experiment with tau recalibration. Full run (`golden-20261109T065813Z-after-
  explicit-reference` vs `golden-20261109T061348Z-baseline`, gemma4:26b): 0 cases worse; recall@8 0.90 -> 1.00;
  false refusal 5/20 -> 3/20 (gd2-011 "§ 203" now answered; gd2-009 answered); leakage 0; refusal accuracy 5/5
  unchanged (gd2-017/024 flips are the corrected cases, not this change). On by default
  (`retrieval_explicit_reference`). FOUND BY READING, NOT BY ANY METRIC: gd2-009 cites the right id (123-B-XIII)
  but paraphrases the text of 123-A-XIII: parent expansion renders the whole art. 123 (both apartados) as one
  fragment, so the validator (provenance, not faithfulness) accepts it. Pending: context unit = apartado when
  the unit is inside one (measured), lawyer review of the ai-draft golden set.
- ADR-023 (Accepted 2026-11-08, authorized by the product owner): The context unit of a unit inside an apartado is
  that apartado. Context: found by READING the review sheet of the ADR-022 run, not by any metric: gd2-009 cited
  123-B-XIII but paraphrased 123-A-XIII ("capacitación"), because parent expansion rendered all of art. 123
  (~34k characters, both apartados) as one fragment and the validator proves provenance, not faithfulness.
  Decision: with `context_unit_apartado` (default on) a unit under an "Apartado X" node (typed `parrafo` in the
  tree) expands to that apartado; a unit sitting directly in an article split into apartados (its caput) is its
  own context, so the whole article never comes back through it; the citable units of ADR-020 follow the same
  parent (apartado B never offers apartado A's ids). Affects 15 articles of the corpus (CPEUM 2, 6, 20, 26, 30,
  37, 72, 102, 122, 123; LFT 872, 968; three in the CPF). No re-chunking (context only). Measured (full run,
  `golden-20261109T073336Z-after-context-apartado` vs `golden-20261109T065813Z-after-explicit-reference`): gd2-009 now states the
  text of 123-B-XIII (no "capacitación"); 0 cases worse; false refusal 3/20 -> 2/20 (gd2-006 is not under an
  apartado: model variance, noise); recall, leakage and refusal accuracy unchanged. The harness gained
  `must_not_contain` (a narrow alarm on known confusions, not a faithfulness metric).
- ADR-024 (Accepted 2026-11-09, chosen by the product owner): The model is chosen per conversation from a closed
  catalog of profiles; the remote one is a firm opt-in. Amends ADR-014 for the `claude` profile ONLY.
  Context: the product owner asked to switch between Qwen, Gemma and Claude. Options considered for each axis:
  scope (per conversation / per user / per firm), remote access (forbidden / firm opt-in / free choice),
  default (measured before it becomes a default / by preference). Decision: (a) profiles `gemma` (default, local),
  `qwen` (local, every alias on the small model, no fallbacks) and `claude` (remote, `claude-opus-5-5` pinned from
  platform.claude.com/docs/en/about-claude/models/overview.md read 2026-11-09, all aliases, NO fallbacks: a
  failure or a provider decline never hands the conversation to another model); (b) `conversations.model_profile`
  is fixed at creation like jurisdiction and persona, recorded in the trace session and in every audit verdict;
  (c) `claude` is served only when `ANTHROPIC_API_KEY` is in `.env` (never the repo) AND the SDK is installed by
  whoever enables it (`uv add anthropic`; the local demo has no new dependency), and usable by a firm only after
  its admin opts in (`tenant_model_policy`, tenant-private RLS, in the isolation registry and the erase order;
  `tenants` stays provisioner-only); the opt-in is checked at creation AND before every message (withdrawing it
  stops remote conversations); (d) the same prompts, validator, refusal gate and citation rules apply to every
  profile (the system verifies the model, invariant 6); sampling parameters are not sent to Claude (not accepted),
  depth is `anthropic_effort`, and thinking headroom is added to the answer cap because thinking counts toward
  max_tokens; (e) the UI labels each profile "Medido" with the golden run that backs it
  (`config/model_measurements.yaml`, copied from the run report) or "Sin medir", and shows what leaves the machine
  before a remote conversation starts; the default changes only with a measurement. Consequences: with `claude`
  the question, history, case facts and retrieved fragments go to Anthropic (the query path is no longer local for
  that conversation; ADR-014 still holds for gemma/qwen and for retrieval, embeddings and the validator); a
  remote run of the golden suite costs money and needs the key, so `claude` stays "Sin medir" until then.
  `evals.run --model-profile` records the profile and its resolved ids. Measured (golden_v2, 25 ai-draft cases,
  same retrieval, so recall@8 1.00 and leakage 0 for both): gemma `golden-20261109T084417Z-after-quote-fixes`
  false refusal 1/20, refusal accuracy 5/5, p50 35 s; qwen `golden-20261109T170221Z-profile-qwen` false refusal
  17/20 (16 rejected by the validator, regeneration rate 0.72; the 3 answers had valid citations), refusal
  accuracy 5/5, p50 19 s. Qwen is safe (it refuses, it does not invent) but rarely useful for drafting; gemma
  stays the default. Pending: the Claude golden run; lawyer
  review of the golden set before any profile becomes the default; per-firm data-processing terms with Anthropic
  (legal, not code).

- ADR-025 (Accepted 2026-11-28 for (1), (3) and (7), confirmed by Claude under the owner's delegation of 2026-11-28; implemented 2026-11-14 under the product owner's instruction "desarrolla los módulos
  faltantes"; the choices below await confirmation): The firm's own documents (client files), scoped to a matter.
  Context: the demo's exit criterion includes "upload de expediente" (WS6.T07, WS2.T01) and nothing let a lawyer
  work on their own contract, brief or ruling; the schema already reserved `doc_type='client_file'` and the `CF-`
  namespace (ADR-010). Options and choices: (1) processing: Celery worker (WS2.T01 as planned) vs ONE in-process
  background thread with the status in a table. Chosen: the thread (`WorkerJobs`), because the demo is one machine
  and parsing/embedding are CPU-bound; a job interrupted by a restart is reported as such after
  `client_file_stale_minutes`, nothing half-written exists (one transaction per document). Celery stays the path
  for a multi-process deployment. (2) what is kept: the ORIGINAL file is never stored (read in memory; a PDF goes
  through a temporary file deleted in `finally`, like ADR-019); the extracted text is stored in doc_nodes/chunks,
  which is what a citation needs. Consequence: no page deep-link for firm documents, only the text. (3) visibility:
  firm-wide only vs per matter. Chosen: optional `documents.matter_id`; `doc_nodes.matter_id`/`chunks.matter_id`
  derived by trigger and immutable; a RESTRICTIVE template `matter_scoped` (`matter_id IS NULL OR
  app_matter_visible(matter_id)`) on documents, doc_nodes, chunks and client_files, so a file of a matter is
  invisible to a colleague outside it and to any transaction without the user anchor (ADR-018). Deleting a matter
  CASCADES to its files: SET NULL would publish a privileged file to the whole firm. (4) retrieval scope: RLS
  alone would let a lawyer who belongs to two matters get client A's contract in client B's conversation.
  Chosen: `SessionContext.matter_id` and one more clause in `build_jurisdiction_predicate()` (the only place scope
  is decided): chunks without a matter, or of the conversation's matter; never another matter's. The hard
  jurisdiction rule is unchanged: a file is filed under a catalog jurisdiction and stacks like any other source.
  (5) grammar: statutes keep their grammars; any other document uses `normalizer_generic` (sections opened by
  clause openers or heading lines, typed `articulo` so they are the context unit; paragraphs typed `parrafo`;
  loose text grouped into "Parte n"; no schema change, no meaning inferred). A file declared as a law uses the
  statute grammar only if that grammar finds >= `client_file_min_articles` articles. Citations of a generic
  document name its own sections ("«Contrato», CUARTA.- PENA CONVENCIONAL, párr. 2"), never "art.".
  (6) generation: the same embedder, revision, chunker version and thresholds as the live corpus; the guard of
  `ingest_document` now also reads the PUBLIC live set, so a firm file can never be written in another generation
  than the corpus it is searched with (invariant 5). `CHUNKER_VERSION` is not bumped: no existing chunk changes
  (the `plain` citation style and the generic grammar only apply to new client files). (7) deletion: the uploader
  or a firm admin deletes a file with its text and vectors (a client's document must be erasable; invariant 3 is
  about reforms of the public corpus). A conversation that cited it keeps the citation's name; the source is 404.
  (8) formats: PDF with a text layer (Docling, OCR off), .docx (standard library, body paragraphs only; DTD and
  oversized XML refused), plain text; recognised by content, 25 MB, sent through the gateway as
  `application/octet-stream` (not a CORS-simple type). Scanned PDFs fail with `no_text`. Evidence: 12 tests in
  `tests/test_client_files.py` (RLS floor for a colleague, another firm and an unanchored transaction; retrieval
  scope for a member of two matters; cascade; generation mismatch; audit rows without title or text); real stack
  (bge-m3, seeded corpus): a .docx contract ready in 7 s, its clause first at 0.753 inside the matter, a refusal
  outside it. Retrieval of the public corpus is unchanged by construction (every existing chunk has no matter):
  `golden-20261114T210010Z-after-matter-scope` vs `golden-20261109T064012Z-retrieval-C` (retrieval-only, 25 ai-draft cases): recall@8 1.00 -> 1.00, leakage 0 -> 0, 0 cases flipped. tau was calibrated on statute text; scores of contract prose were not part of the probe sets.
  Pending: owner confirmation of (1), (3) and (7); lawyer review of the generic grammar on real contracts and
  rulings; probe sets with firm documents; OCR; moving a file between matters; footnotes of .docx files.

  Confirmed 2026-11-28: (1) one in-process background thread stays the demo's path (a restart is reported as
  `interrupted`, nothing half-written; Celery remains the multi-process path); (3) per-matter visibility with the
  RESTRICTIVE `matter_scoped` template and the cascade on matter deletion, covered by the isolation tests;
  (7) the uploader or a firm admin may delete a file with its text and vectors. OCR, the other pending item, was
  built by ADR-030. Still pending: lawyer review of the generic grammar on real contracts and rulings; probe sets of
  firm documents (ADR-036 C); moving a file between matters; .docx footnotes.
- ADR-026 (Accepted 2026-11-28, options A + C chosen by the product owner, the operator-only approval channel confirmed by Claude under the owner's delegation of 2026-11-28; the approval channel awaited
  confirmation): Discover laws from official indexes; give every loaded source an official route. Amends ADR-017
  (a) for the network list. Context: the watcher only followed reforms of the 8 laws loaded, 4 of them through the
  hand-fed inbox; nothing told a lawyer that a law exists that is not loaded. Options: (A) read official indexes
  daily and PROPOSE, a person approves; (B) discover and load automatically; (C) only add URLs for the 4 inbox
  sources. Decision: A + C. (1) Indexes are a closed registry too (`app/ingestion/indexes.py`, today only
  Cámara de Diputados "Leyes Federales Vigentes", 318 entries on 2026-11-17), read with the same rules as a law
  (https, robots.txt, one request, conditional GET, a block recorded and never evaded) and parsed by
  deterministic code; a parse with fewer than `min_entries` rows fails (`IndexLayoutError`) instead of marking the
  catalog gone. Reading an index downloads NO law. (2) `corpus_index_entries` (public corpus): the first read files
  everything as `available`, a later new entry is `new`, an absent one gets `missing_since` (never deleted).
  (3) Approval: `python -m app.ingestion.discover approve INDEX:KEY --domain ... --by ...` writes
  `corpus_sources`; jurisdiction, scope, language and grammar come from the index's closed spec, legal domains from
  the closed `LEGAL_DOMAINS`, the doc type from the title's first word (else `--doc-type`), the cite_id code from
  the official file name; a clash with an existing code or URL is refused. The watcher reads the static registry
  plus `corpus_sources` and ingests an approved law's FIRST version (no lineage), then its reforms like any other.
  Approval is an operator command, not a button: the public corpus is shared by every firm and the API's role
  can never write it (ADR-010 c, tested); the web shows the catalog read-only (`GET /reforms/indexes`).
  (4) C: CC_NL (hcnl.gob.mx) and both Monterrey regulations (monterrey.gob.mx) return byte-for-byte the files in
  SHA256SUMS; robots.txt of both hosts allows those paths. California's site answers 403 to automation, so the
  route is its official bulk directory: the newest `pubinfo_YYYY.zip` (~1.2 GB, weekly, ETag, byte ranges) is
  checked with a HEAD daily and, when it changed, read by HTTP ranges (central directory, the 6 MB section table,
  the code's section texts), never downloaded whole; a cache of section texts makes a weekly update re-read only
  the changed sections (the first run reads every section once, ~2 700 requests, capped by
  `leginfo_max_requests`). The extraction is shared with `scripts/extract_ca_code.py`, so the text matches the seed.
  Consequences: the watcher's network list grows by one index page and three hosts; a law approved this way is
  searchable and citable, but the brief verifier and the explicit-reference resolver (ADR-019/022) do not know its
  NAME until a person adds it to their grammar; tau was calibrated on the current corpus (doctor warns after the
  next ingestion, ADR-017 e). Pending: confirm the operator-only approval (alternative: a platform-admin role in
  the web, which needs a separate privileged service); a person reviews the terms of use of hcnl.gob.mx,
  monterrey.gob.mx and leginfo; state and municipal indexes (Periódico Oficial de NL, Gaceta Municipal de
  Monterrey) one at a time, each after that review.

  Confirmed 2026-11-28: approval stays an operator command (`app.ingestion.discover approve ... --by NAME`), not a web
  button. The public corpus is shared by every firm and the API role can never write it (ADR-010 c, tested); a
  platform-admin role in the web would need a separate privileged service, a larger and riskier change for a step
  that happens a few times a year. Still pending (not delegable): a person reviews the terms of use of hcnl.gob.mx,
  monterrey.gob.mx and leginfo; state and municipal indexes one at a time after that review.
- ADR-027 (Accepted 2026-11-17, every option chosen by the product owner): A legal news feed of 30 items, from official
  sources and press, chosen by fixed rules, shown in the sources' own words. Amends ADR-017 (a) again: the job
  that may reach the network now also reads a closed list of news sources, and for the first time some are NOT
  official (press). Options asked: sources (official + press / official only / press only), relevance (fixed rules
  / rules + local model / model only), text shown (source's own / plus a model summary marked unverified).
  Decision: official + press, fixed rules, source's own text. (1) Sources (`app/news/sources.py`): internal (the
  reforms the watcher recorded; the official index's new laws and reforms of the last `news_recent_days`), SCJN
  press-release listing, and three RSS feeds (Nexos "El juego de la Corte"; El Financiero and La Jornada Política,
  which only contribute items that name legal terms). Checked 2026-11-17 and left out: Google News RSS (its
  robots.txt disallows our client), Proceso and El Economista (403), DOF (no answer), Gaceta Parlamentaria (403).
  Same rules as the watcher: https, robots.txt, one request, conditional GET, a block recorded as `news:<id>` and
  never evaded; RSS with a DTD/entities is refused before parsing. (2) Relevance (`app/news/score.py`): source
  weight (official 2.5-3, legal blog 1.5, general press 1) + legal terms from a closed catalog on folded text
  (capped at 3; "iniciativa" only in its legislative sense) + recency (half-life `news_half_life_days`); the same
  story from two sources once (title similarity across sources only: one index lists distinct laws with
  near-identical titles); at most `news_max_per_source` per source; the matched terms are stored and shown
  ("Por qué aparece"). (3) Text: title, outlet, date and the summary the feed itself publishes, clipped to
  `news_excerpt_chars`; no article body is fetched, nothing is generated, so the zero-hallucination contract is
  untouched (the model is not involved). (4) Storage: `news_items` under the public corpus tenant (one feed for
  every firm, written only by `corpus_ingestor`, the API reads it: `GET /news`); an item that leaves the top
  `news_feed_size` is retired (`in_feed = false`), never deleted; an item keeps the day it was first seen.
  (5) Runs after the reform watcher in the daily task (`dev-up.ps1 -WatchReforms`), also when Ollama is down (it
  needs no model). Consequences: press outlets appear inside a legal product, labelled as press and never as
  sources of an answer; their terms of use are the firm's to review; the feed shows official items above press by
  construction, so a slow news week shows fewer than 30 items rather than filler. Pending: a person reviews the
  terms of use of each press source; a source of legislative proposals (initiatives) that allows automated
  reading (the Gaceta Parlamentaria refuses it).

- ADR-028 (Accepted 2026-11-17, every option chosen by the product owner): Key-points sheet (hoja de puntos clave) of a
  matter, generated by the model and verified like an answer, printed on one page by the browser. Options asked:
  scope (a whole matter / one Argumentar case), verification (validated like answers / free summary marked
  unverified), PDF (browser print / server-side file). Decision: whole matter, validated, browser print.
  (1) Material (`app/chat/cheatsheet.py`): the matter's newest `cheatsheet_conversations_max` conversations (their
  last `cheatsheet_turns_per_conversation` exchanges, case facts/side/claim), notes and saved sources, read under RLS
  with the user anchor; free text travels in the USER turn only, clipped to `cheatsheet_material_chars`.
  (2) Sources: ONLY units the matter already cited (message citations + saved sources), each reloaded under the
  jurisdiction predicate and embedding generation of a conversation that cited it (`hits_by_cite`), after the
  reform lineage (`carry_forward`); most-cited first, at most `cheatsheet_max_sources`; nothing new is searched (the
  sheet summarises, it does not research). No source -> system refusal `retrieval.no_matter_sources` before any
  model call (ADR-005). (3) Prompt `workflow/hoja_clave@v1` (new layer-2 file, pinned): four fixed sections with
  line limits that fit one page; legal points cite; risks cite or are marked; questions for the client and topics
  to review are `[razonamiento estratégico]` (the workflow joins STRATEGIC_WORKFLOWS); the validator, one
  regeneration and the system refusal are unchanged. (4) `matter_cheatsheets` (private + matter_child: as visible as
  the matter; cascades with it), refusals stored as such; audit row + trace per generation. (5) Model per
  generation from the closed catalog, opt-in checked (ADR-024). (6) `/asuntos/hoja` prints on letter size; the
  browser test generates the PDF and requires one page. Consequences: the sheet can only be as good as the work in
  the matter (no sources -> no sheet); a point the model writes about the facts must be marked reasoning or the
  validator refuses; the sheet is client work, so it follows the matter's privacy and erasure. Measured (ad hoc, gemma4:26b, same matter, 3 per
  arm): with earlier answers' `[cite:]` markers in the material 3/3 sheets, all citing the WRONG fracción copied from
  the case round; markers dropped (`cheatsheet_strip_material_cites`, default on) 2/3 sheets, both citing correctly,
  1 system refusal. Fewer sheets, no wrong citation: the contract's choice. Pending: lawyer-reviewed golden cases for this workflow; whether
  the 6/4/6/4 line limits are the right shape for a trial (lawyer feedback).

- ADR-029 (Accepted 2026-11-17, option chosen by the product owner): A daily ETL canary on GitHub; the loading stays on
  the machine with the database. Options asked: (A) canary on GitHub-hosted runners that reads every source and
  never writes; (B) a self-hosted runner on the demo machine that runs the real watcher and news pipeline under
  GitHub's schedule; (C) both. Decision: A. `app/ingestion/canary.py` (standard library only, with the same readers as
  the ETL: `net`, `indexes`, `leginfo`, `app.news.sources`) runs daily in `.github/workflows/etl-canary.yml` with
  `uv run --no-project --isolated`, so nothing is installed and no secret exists. For every law of the registry it
  sends a HEAD (California: the listing plus a HEAD of the newest archive, never the archive); for every official
  index and network news source it sends one GET parsed by the real reader. robots.txt is honoured once per host;
  every outcome is named (ok / blocked / robots / unreachable / layout); a failing run opens or comments one
  tracking issue, a clean one closes it. Amends ADR-017 (a): the official URLs are now also read, once a day, from
  GitHub's (US) addresses. That is still read-only and one request each, but a source that blocks data-centre
  addresses shows as blocked there while it works from the demo machine; the report says so. Consequences: a
  layout change or a block is seen within a day even when the demo machine is off; the ETL itself (writes,
  embeddings) is unchanged. Tested by `tests/test_canary.py` (each outcome, one request per source, robots once per
  host, stdlib-only import, workflow without secrets).

- ADR-030 (Accepted 2026-11-26, every option chosen by the product owner): Scanned pages of a firm's PDF are read by
  OCR, page by page, and a page read with low confidence is left out. Context: a scanned contract failed with
  `no_text` (Docling ran with OCR off, ADR-025 listed OCR as pending); the owner's other project, Markdown-Conversor
  (tomd, its ADR-017), already reads scans locally with Tesseract. Options asked: integration (tomd as a pinned
  dependency / copy tomd's OCR module / Docling's built-in OCR), low-confidence pages (exclude and report / keep with a
  warning / reject the file), trigger (auto + an optional "read as scanned" / auto only / always). Decision: copy,
  exclude and report, auto + optional force. (1) `app/ingestion/ocr.py` is adapted from tomd's
  `readers/pdf/ocr.py` and `extract.py` at commit 4ad49eb: the gate (fewer than 20 characters under an image
  covering > 50 % of the page, or > 30 % garbage characters), rendering at 300 dpi within a 40 MP budget, contrast
  stretch, orientation by OSD, deskew by projection profile (±3°), table rules erased, hOCR words with confidence,
  speckles dropped; tomd's font size, bold, bullet and table-grid logic is not copied (this project needs paragraphs,
  not Markdown). Tesseract 5 with `spa+eng` data, via `pytesseract` (Apache-2.0), is a system dependency, found in
  settings, PATH or the default Windows install; tessdata in settings, `%LOCALAPPDATA%/legalai|tomd/tessdata`, or
  Tesseract's own. Docling's OCR was not chosen: it downloads OCR models (network at install, ADR-014) and gives no
  per-page confidence. (2) `app/ingestion/pdf_read.py` reads a PDF page by page in order: runs of pages with a text
  layer go through Docling with `page_range` (the same parser and clean-up as before; a digital PDF takes exactly the
  previous single call), flagged pages go through Tesseract. (3) An OCR page whose mean word confidence is under
  `ocr_min_confidence` (0.6, tomd's threshold) is NOT stored: a misread figure in a clause must never be citable, and
  the verbatim check would only compare a quotation with the misreading. The upload lists the pages left out and asks
  for a rescan; if every scanned page is poor the upload fails (`ocr_low_confidence`). (4) "El texto del PDF está
  dañado: leerlo como escaneado" (`force_ocr`) reads every page as an image. (5) `client_files` records `ocr_pages`,
  `ocr_excluded_pages`, `ocr_confidence`, `ocr_engine` (version and languages, as provenance) and `force_ocr`
  (migration 0013, numbers only); the source viewer and the document list say a text was read by OCR and with what
  confidence. Failures are keys: `ocr_unavailable`, `ocr_failed`, `ocr_low_confidence`, `too_many_scanned_pages`
  (`ocr_max_pages` 200, ~3-4 s per page). `doctor` warns when Tesseract or a language is missing. Consequences: the
  rendered page reaches the disk briefly, as pytesseract's temporary image (deleted when the call returns), like the
  PDF's own temporary file under ADR-025; OCR text is citable and verified against the recognised text, never the
  paper, so a kept page can still contain a misread word above the threshold (the viewer says so); the copy will drift
  from tomd and a fix in one must be ported by hand; the brief verifier (ADR-019) still reads text-layer PDFs only;
  no chunk, embedding or prompt changes (no golden run needed, invariant 2), and tau was calibrated on statute text,
  not OCR'd contracts. Evidence: `tests/test_ocr.py` (gate, rules, skew, hOCR, page-order assembly with fakes, and
  real Tesseract reads of a generated scan, upright and upside down) and two API tests in
  `tests/test_client_files.py` (a kept OCR page is citable and the viewer says so, a poor page is in no unit, forced
  OCR skips the text layer, poor / missing engine / too many pages fail closed, audit holds counts only). Pending: a
  real scanned contract from a firm, a lawyer's check of its extracted text; OCR in the brief verifier; whether 0.6 is
  the right threshold for legal text (tomd measured it on books).

- ADR-031 (Accepted 2026-11-26 in warning mode, option D chosen by the product owner; C, refusing, stays Proposed): A citation whose legal regime contradicts the case is caught by code, from the law's own
  structure. Context: in E2E-LAB-01 five of eight delivered answers cited real, verified articles that do not govern the
  facts; the validator proves provenance, not applicability (rag.md). Three of the five are visible in the stored
  breadcrumbs (checked 2026-11-26): LFT 283 Ter sits under "TITULO SEXTO Trabajos Especiales › CAPITULO VIII Personas
  Trabajadoras del Campo", 341 under "CAPITULO XIII Personas Trabajadoras del Hogar", 436 under "TITULO SEPTIMO
  Relaciones Colectivas de Trabajo", while the case is an individual relationship of a billing assistant. Options:
  (A) do nothing (applicability stays lawyer-only); (B) an LLM judge of applicability (cost: the model verifying the
  model, against invariant 6, and no measured agreement); (C) deterministic regime tags per article derived from the
  Título/Capítulo of the tree (special regimes, collective vs individual, and per-article "direction" tags such as
  "causal del trabajador" written once per law by a lawyer), plus a closed-list "type of relationship" field on the case
  sheet, and a check that flags or refuses a citation whose regime contradicts the case, like the jurisdiction
  predicate; (D) C, but only as a warning shown next to the citation. Recommendation: C, starting as D until lawyer
  review confirms the tags. Consequences: (+) the first automated check aimed at applicability, catching 3/5 of the
  observed errors with no model; (−) per-law tagging work, and it cannot catch errors inside one chapter (art. 51 vs 47,
  art. 519 vs 518 both under Prescripción) without the per-article direction tags; some chapter titles were dropped at
  ingestion ("CAPITULO IV" without its name), so the normalizer must keep them first (a chunker change: new generation,
  ADR-006, and a golden run). Pending: owner's choice C or D; lawyer review of the regime catalog for the LFT; a
  golden category "applicability" with the five E2E-LAB-01 errors as cases. Implemented 2026-11-26: `app/corpus/regimes.py` reads the regime from Título and Capítulo of LFT units only (Título Sexto chapters II-XVII are special regimes, labelled with the law's own chapter names taken from data/corpus/text/LFT.txt because the stored breadcrumbs lose some; Capítulo I applies to every special regime; Títulos Séptimo and Octavo are collective law; everything else, and every other law, has no regime; the Constitution's own "Título Sexto" is never confused); `matters.labor_regime` (migration 0014, closed list `CASE_REGIMES`, `GET /matters/regimes`) and every answer's citations carry `regime`, `regime_label` and `applicability` (`special_regime` / `collective_regime`), shown next to the source in Brand.md's notice style. Evidence: over the real stored breadcrumbs of the 19 units cited by E2E-LAB-01's eight delivered answers, with the matter declared ordinary, it flags exactly arts. 283 Ter, 341 and 436 and nothing else (`tests/test_regimes.py`); the other two misapplied citations (art. 51 for the employer, art. 519 instead of 518) are inside one chapter and need the lawyer-written direction tags. Found while building it, recorded under ADR-049: Títulos numbered with cardinal words (ONCE to DIECISEIS) are not recognised, so the LFT's whole procedural part sits under "TITULO DECIMO Prescripción" in its breadcrumbs, and Capítulo names on the line after the heading are lost. Research: docs/RESEARCH.md §1.
- ADR-032 (Accepted 2026-11-26 for the statistics, option B chosen by the product owner; growing the set stays Pending): Every reported rate carries an exact 95 % interval, and the golden set is sized for the
  claims we want to make. Context: the headline numbers are point estimates on tiny denominators; exact
  (Clopper-Pearson) intervals computed 2026-11-26: correct refusals 5/5 -> 48-100 %; false refusal 1/20 -> 0.1-25 %;
  leakage 0/5 isolation cases -> up to 52 %, 0/25 overall -> up to 14 %; misapplied E2E answers 5/8 -> 25-92 %. With zero
  failures, a one-sided 95 % bound below 5 % / 2 % / 1 % needs 59 / 149 / 299 cases. Options: (A) keep the "1-2 cases is
  noise" rule only; (B) report Clopper-Pearson intervals in every run report and README, compare before/after with an
  exact McNemar test on the per-case flips the runner already stores, and grow the set toward 60 isolation and 60 refusal
  cases (lawyer-reviewed); (C) Bayesian beta-binomial posteriors (same data, harder to explain to lawyers). Recommendation:
  B. Consequences: (+) claims become statements with bounds; the noise rule becomes a test; (−) the honest intervals are
  wide today and will look worse than the point numbers; case authoring is lawyer time. Pending: owner's choice; lawyer
  authors/reviewers for the new cases. Implemented 2026-11-26: `evals/stats.py` (Clopper-Pearson and exact McNemar, standard library, checked against scipy and a textbook value), `summary.intervals` and `intervals_by_category` in every run report, `evals.run --intervals <run>` to re-score stored runs, and `--compare` now calls a change an improvement only when McNemar gives p < 0.05 (3 better / 0 worse is p = 0.25: within noise); the README quotes every rate with its interval. Still Pending: lawyer-authored or reviewed cases toward 60 isolation and 60 refusal cases. Research: docs/RESEARCH.md §2.
- ADR-033 (Accepted 2026-11-28 for Dossier Builder on local profiles, option B, decided by Claude under the owner's delegation of 2026-11-28): The model emits each sentence as a typed record (law / reasoning / framing, with its
  citations) under a JSON schema, and the validator checks fields. Context: every failing attempt inspected for ADR-015
  failed only on coverage (correct but uncited closing sentences); Qwen's false refusal is 17/20 with a 0.72 regeneration
  rate; the sentence splitter is heuristic (rag.md lists its special cases). Ollama accepts a JSON schema for structured
  output. Options: (A) keep free text + splitter; (B) schema-constrained output `[{text, kind, cites}]`, rendered by
  the UI, where a `law` record without a valid citation is still refused (contract unchanged) and `framing` becomes an
  explicit, rendered category instead of a coverage failure; (C) a prompt v2 against framing sentences (ADR-020 option
  B). Recommendation: B, measured against C. Not adopted: Chain-of-Verification as a check, because it is the model
  verifying itself (invariant 6). Consequences: (+) fewer false refusals without relaxing the contract; no sentence
  splitting on the validator side; (−) new prompt versions for every workflow (golden before/after, invariant 2);
  schema adherence of small models must be measured; `framing` must be defined narrowly or it becomes a loophole for
  uncited law. Pending: owner's choice; golden runs before/after per profile. Research: docs/RESEARCH.md §5.
  Built and measured 2026-11-27/28 (owner: "B measured against C", Dossier Builder only, framing strict by code). B:
  `app/validation/records.py` (schema, parser, strict framing: a closed list of transition openers, no normative verb,
  no law/article/term/date/quote, word and share caps), the optional `schema` argument of every LLM client (Ollama
  `format`; the Claude profile refuses one), `workflow/dossier_builder_typed@v1`, code-written section (V), the same
  validator on the rendered text, behind `typed_records_workflows` (off). Found while testing: excluding legal
  vocabulary alone let "El patrón puede rescindir la relación sin responsabilidad alguna" pass as framing, hence the
  positive opener list. C: the existing, never-adopted `dossier_builder@v3`. Golden, gemma4:26b, generation 4, against
  `golden-20261127T195859Z-after-hidden-headings-gen4` (false refusal 2/20): C `golden-...-adr033-C-dossier-v3` 6/20
  (5 worse, 1 better, McNemar p = 0.22; C also lost in November, 6/12 vs 7/12); B
  `golden-20261128T005439Z-adr033-B-typed` 1/20 (better gd2-005 and gd2-025, both failing in every earlier run;
  worse gd2-024; p = 1.0, noise level); recall, leakage, refusal accuracy 5/5 and citation precision equal; no
  category worse. Read in the answers: B's 5 framing lines are all the prompt's own example sentence (the model copies
  it); the gain comes from per-item citations in lists, not from framing. Pending: owner's decision; repeated runs
  before calling the gain real (eval-runner: >= 3 runs for LLM-dependent changes).
  Repeated 2026-11-28, alternating the arms (`...-adr033-base-rep{2,3}`, `...-adr033-B-rep{2,3}`): every run gave the
  same outcome per case, so the model is deterministic here (T = 0, fixed seed) and repeats add no information
  beyond that. Pooled over 3 runs per arm: false refusals 2, 2, 2 (baseline) vs 1, 1, 1 (typed); gd2-005 0/3 -> 3/3,
  gd2-025 0/3 -> 3/3, gd2-024 3/3 -> 0/3, gd2-006 0/3 on both (its gold is never retrieved); per category statutory
  lookup 0.75 -> 0.88, temporal validity 0.50 -> 0.50, every other category 1.00 on both; retrieval identical
  (char precision 0.133, recall 0.89, ADR-037 D). Options weighed: adopt; keep off; reject. Decision: adopt for
  Dossier Builder on schema-capable (local) clients (`typed_records_workflows` default `("dossier_builder",)`; the
  Claude profile keeps free text; `()` turns it off). Reasons: a consistent net gain of one case with no category
  worse; the contract is unchanged (same validator on the rendered text) and the only uncited kind is stricter than
  free text; one setting reverts it. Not claimed: significance (2 better / 1 worse cannot be significant on 25
  cases). Built with it: traces keep each typed attempt's raw records and the citation strings, so `replay`
  re-derives the typed prompt and verdicts exactly (a test caught that it did not). Pending: why gd2-024 is
  declined under typed records; a `dossier_builder_typed@v2` without the example transition the model copies
  verbatim (5 of 19 answers), measured like any prompt change; lawyer-reviewed golden cases.
  2026-11-28, `dossier_builder_typed@v2` (decided by Claude under the owner's delegation): the framing line states the
  rule code enforces (opens with "A continuación", "En seguida" or "En síntesis", nothing legal) instead of an example
  sentence. `golden-20261128T034255Z-adr033-typed-v2` vs the three v1 runs: every case the same outcome, retrieval
  identical, framing lines 5 copies of the example -> 0. Pinned as the production version.
  gd2-024 under typed records, investigated 2026-11-28 (real typed prompt, 3 calls per variant): the model returns
  only the restated question and a gap for section II; telling it that what a cited decree repeals is fragment
  content changes nothing (3/3 declined). Reading: with records it looks for the article's own text, which a repealed
  article no longer has, and does not turn "a decree repealed it" into a law record; free text reasoned its way there.
  Left as is on purpose: an instruction written to rescue one golden case would overfit the 25 ai-draft cases, and the
  behaviour fails closed (a refusal, never a wrong answer). Revisit with lawyer-written cases about repealed articles.
- ADR-034 (Proposed, 2026-11-26): A small local fact-checker scores each cited sentence against its fragment, shown as a
  warning until its agreement with lawyers is measured. Context: `faithfulness` is null in every run; the validator checks
  only verbatim quotations, so a paraphrase that inverts its source passes (rag.md). MiniCheck (Tang, Laban, Durrett,
  EMNLP 2024) is a 770M Flan-T5 checker that matches GPT-4 on grounding benchmarks at ~400x lower cost. Options: (A) do
  nothing; (B) an LLM judge with the drafting model (expensive, self-verification); (C) MiniCheck locally, per verifiable
  claim (VeriScore-style extraction of only verifiable claims), as a warning "Fidelidad no verificada" next to the
  citation; promoted to a gate only after measured agreement with lawyer grades (rag.md already requires this);
  (D) C, but gating from day one. Recommendation: C. Consequences: (+) the first number for faithfulness; a second,
  independent check on paraphrase; (−) MiniCheck is trained on English: its accuracy on Spanish statute text is unknown
  and is the first thing to measure; CPU latency per claim; a judge model is pinned like any other (ADR-014 rules).
  Pending: owner's choice; agreement vs lawyer grades on E2E-LAB-01 and the golden set (ADR-035). Research:
  docs/RESEARCH.md §3.
  Triage 2026-11-28 (Claude, under the owner's delegation): stays Proposed. Unblocked only by downloading the MiniCheck model (~3 GB) onto the owner's machine, and lawyer grades to measure its agreement (ADR-035). Neither is within the delegation.
- ADR-035 (Proposed, 2026-11-26): Faithfulness and applicability are estimated with prediction-powered inference over a
  small set of lawyer labels, with inter-rater agreement reported. Context: lawyer time is the bottleneck and today no
  answer has been graded; a judge alone gives biased numbers. Prediction-powered inference (PPI), as used by ARES
  (Saad-Falcon et al.), combines a few human labels with many judge labels and yields valid confidence intervals that
  correct the judge's bias. Options: (A) lawyer-grade everything (unaffordable at scale); (B) judge only (biased, no
  valid interval); (C) PPI: lawyers grade a stratified sample (every category, plus cases where the validator and the
  judge disagree), the judge scores everything, the PPI estimator gives the interval; two lawyers grade an overlapping
  subset and Cohen's kappa / Krippendorff's alpha is reported. Recommendation: C. Consequences: (+) defensible intervals
  from ~50-100 lawyer labels; agreement numbers say how far to trust the graders; (−) needs the judge of ADR-034; the
  estimator and the sampling are code that must be tested like the rest of the harness. Pending: owner's choice; two
  lawyers; the review page of E2E-LAB-01 as the first labels. Research: docs/RESEARCH.md §4.
  Triage 2026-11-28 (Claude, under the owner's delegation): stays Proposed. Unblocked only by two practising lawyers grading a stratified sample. Nothing to build until labels exist; the review packet of E2E-LAB-01 is ready to be the first labels.
- ADR-036 (Accepted 2026-11-28 for reporting, decided by Claude under the owner's delegation of 2026-11-28; τ unchanged): The refusal threshold is chosen by conformal risk control, per document type, with a
  stated error bound. Context: tau = 0.58 was picked by inspection (tau-20261107T212422Z: answers 87.7 % of covered,
  refuses 80.3 % of absent; no tau met both targets); in E2E-LAB-01 a contract question scored 0.571 and was refused
  because tau was calibrated on statute text. Conformal abstention (Abbasi-Yadkori et al., 2024; COIN; the Angelopoulos et al.
  recipe) picks the threshold on a calibration set with a Clopper-Pearson bound so that the rate of answering an absent
  topic is at most alpha with probability 1-delta; group-conditional control keeps one group from hiding in a global
  budget. Options: (A) keep the hand-picked tau; (B) one conformal tau; (C) conformal tau per group (statute vs firm
  document; optionally per language), calibrated by topic, not by wording. Recommendation: C. Consequences: (+) "answers
  an absent topic at most alpha of the time, with 1-delta confidence" becomes a claim with a guarantee; contracts get
  their own threshold; (−) the guarantee assumes calibration and real questions are exchangeable, which the AI-drafted
  probe sets do not ensure (66 absent wordings come from only 22 topics); needs probe sets of firm documents. Pending:
  owner's choice; lawyer-reviewed probe sets per group. Research: docs/RESEARCH.md §6.
  Measured 2026-11-28 on `tau-20261127T210329Z` (generation 4), with the TOPIC as the unit (a topic fails if any of
  its wordings crosses the gate; exact one-sided Clopper-Pearson, 90 % confidence; `evals.calibrate_tau`
  `certified_bounds`/`conformal_tau`, 5 tests). At the live τ = 0.58: 10 of 22 absent topics have a wording that
  passes (bound <= 61 %) and 7 of 27 covered topics have a wording refused (<= 40 %). The wording-level figures
  (80.3 % / 87.7 %) hid that. The best these 22 topics can certify is ~10 %, and only at τ = 0.65, which refuses 23
  of 27 covered topics. Options weighed: (1) adopt the certified τ 0.65 (rejected: the assistant would refuse almost
  everything); (2) a group-conditional τ (C) (not possible yet: there is no probe set of firm documents);
  (3) keep τ and report the bounds. Decision: (3). τ stays 0.58; every calibration run now records the certified
  bounds; the docs say plainly that the gate is a first filter, not the guarantee: an absent topic that passes the
  gate still needs answers the validator can ground, or it is refused. Consequence: no guarantee on the gate until
  the probe sets grow; with zero violations, a 5 % bound at 90 % needs about 45 topics, a 1 % one about 230.
  Pending: lawyer-reviewed probe sets with more topics; a firm-document probe set for option C.
- ADR-037 (Accepted 2026-11-28 for D, C measured and rejected, A/B pending the owner; decided by Claude under the owner's delegation of 2026-11-28): Four retrieval experiments are run, each kept only if the golden suite says so. Context:
  recall@8 is 1.00 on 25 easy cases, but distractors reach the top 8 in 16 % of cases and the dense signal could not
  separate same-numbered articles (ADR-022); the cross-encoder lost on AUC (0.892 vs 0.934) and was 16x slower.
  Options (independent): (A) use bge-m3's own sparse and multi-vector (ColBERT-style) scores as a reranker (same model,
  so no new generation; needs FlagEmbedding on CPU, Ollama serves dense only); (B) a Jina-ColBERT-v2 late-interaction
  arm (multilingual, 8192-token window; no published Spanish legal results); (C) cross-reference expansion: references
  such as "en los términos del artículo 48" parsed by the existing citation grammar and the referenced unit added to the
  context (SAT-Graph RAG, de Martim 2025); (D) LegalBench-RAG-style character-level precision/recall as a retrieval
  metric, since chunks already store character offsets. Recommendation: D first (measurement), then A, C, B in that
  order of cost. Consequences: (+) each piece is measured before it stays (rag.md); (−) A and B add CPU latency; B is a
  new embedding generation (ADR-006); C can widen the context beyond the 12k budget. Pending: owner's choice; baseline
  per-arm runs (rag.md requires them and none is recorded). Research: docs/RESEARCH.md §7.
  D (2026-11-28): every golden run reports `char_precision_at_k` / `char_recall_at_k` from the chunks' source offsets
  (`evals/run.py::spans`, tests in tests/evals/test_char_spans.py). Baseline on generation 4: precision 0.133, recall
  0.890 (the top 8 carry about 7 times more text than the gold units; recall@8 0.95 hid that). C (2026-11-28): units the
  hits refer to are added to the context after everything else (`app/rag/crossref.py`, `retrieval_crossref`), never as
  hits. Golden `golden-20261128T031323Z-adr037C-crossref` vs the three typed runs of ADR-033: 0 cases better, 1 worse
  (gd2-024 aside, gd2-021 cross-lingual refused, answered 3/3 before), false refusal 1 -> 2, median answer 39.9 s ->
  43.7 s (longer context). Rejected for now: switched off, code kept and tested. A and B need model downloads
  (FlagEmbedding / Jina-ColBERT), outside the delegation.
  A measured 2026-11-28 and REJECTED (decided by Claude under the owner's delegation, which by then included downloads):
  `M3HybridReranker` (app/rag/rerank.py) scores (query, passage) with bge-m3's dense CLS cosine, its sparse lexical
  weights and its ColBERT multi-vector late interaction, combined with the model card's weights 0.4 / 0.2 / 0.4, using
  the official `sparse_linear.pt` / `colbert_linear.pt` heads of BAAI/bge-m3@5617a9f6 (no new package; transformers on
  CPU). Probe sets of `tau-20261127T210329Z` (81 covered / 66 absent wordings), run `tau-20261129T060433Z`: AUC 0.939
  vs 0.935 for dense cosine (m = 2: 0.915 vs 0.923); at its own operating point (tau 0.51) it refuses 95 % of absent
  wordings and answers 74 % of covered, where dense cosine needs tau 0.61 for 95 % and answers 73 %: the same
  separation. Cost: 147 wordings in 2 372 s, about 16 s per query against 0.36 s. A 0.004 AUC difference on these
  probes is noise; at ~45x the latency it does not earn its place. No golden run was made (equal separation would
  only move tau, ADR-005). The class stays, reachable only from `evals.calibrate_tau --reranker m3`, for a re-test
  on a GPU build of torch. With ADR-047 (Qwen3-Reranker) and the cross-encoder of ADR-014, three rerankers have now
  lost to the dense baseline on this corpus.
- ADR-038 (Accepted 2026-11-26 for A and B, chosen by the product owner; D accepted 2026-11-28, decided by Claude under the owner's delegation; C stays Proposed): The claim "verification is code" is backed by mutation testing, a validator replay suite,
  measured latency work and a deterministic check of amounts in OCR text. Context: the validator's tests were written by
  the same team; latency is 35 s median against the blueprint's < 10 s p95; OCR can misread a figure on a page above the
  confidence threshold (ADR-030). Options (independent): (A) mutation testing of `app/validation/` (e.g. mutmut): every
  weakened check must make a test fail; (B) replay: re-validate stored model outputs from the audit log on every change
  (done by hand for ADR-021); (C) latency: reuse of the KV cache of the fixed prompt prefix, speculative decoding with a
  small draft model of the same family, measured p50/p95; (D) OCR amounts: Mexican contracts write sums twice
  ("$15,000.00 (QUINCE MIL PESOS 00/100 M.N.)"), so a mismatch between the figure and the words is flagged on the unit.
  Recommendation: A and B (cheap, pure evidence), then D, then C. Consequences: (+) test strength becomes a number;
  regressions in verification are caught on real outputs; (−) mutation runs are slow; C depends on the runtime
  (Ollama/llama.cpp) supporting it on an 8 GB GPU. Pending: owner's choice; a mutation score baseline; latency
  baseline per profile. Implemented 2026-11-26: (A) `scripts/mutation_check.py`, a standard-library mutation check (mutmut does not run on Windows) with a control run of the unmutated copy and 12 mutants, one per contract check (invalid ids, placeholders, coverage, quotations, citation required, quotation checked against the fragment cited with it, minimum quote words, section gaps, prose refusals, runaway output, the regeneration, the system-written refusal): 12/12 killed, run in CI; (B) `evals/replay.py`: full golden runs now write `replay.jsonl` (raw outputs, full retrieved set, recorded verdicts), `extract-e2e` keeps only what an end-to-end run can replay faithfully, and `tests/validation/test_replay.py` replays 9 real attempts of E2E-LAB-01 (2 skipped as incomplete): 0 verdicts changed. Research: docs/RESEARCH.md §8.
  D built 2026-11-28: `app/ingestion/amounts.py` reads Spanish amounts in words (to the millions) and compares them
  with the figure of every "$figure (words NN/100 ...)" in a firm document's units; at upload the cite_ids of the units
  that disagree go to `client_files.amount_mismatch_units` (migration 0017; ids only, never text) and the documents
  list shows a notice (Brand.md §9.7.1). Words it cannot read and amounts not written twice are left alone; nothing
  is corrected. 12 parser tests and one upload test (the $16,000.00 / QUINCE MIL clause flagged, the clean contract
  not). Mutation testing (A) now has 15 mutants. C (latency: KV reuse is already true, ADR-043; speculative decoding
  needs ADR-040's runtime) stays Proposed.
- ADR-039 (Proposed, 2026-11-26): The product's value is measured with a within-subject time-on-task study with practising
  lawyers before any claim of time saved. Context: the business case rests on a survey's expectations (Thomson Reuters
  2025: ~5 h/week expected), not a measurement; no user research, pilot or pricing exists. Options: (A) keep the
  hypothesis; (B) a within-subject, counterbalanced study: 10-12 lawyers, matched research tasks with and without the
  tool, measuring time, errors caught and errors introduced, analysed with paired tests (Wilcoxon signed-rank), with a
  protocol written before the study; (C) a pilot in one firm with logs only (no control). Recommendation: B, then C.
  Consequences: (+) the first measured value; errors introduced are measured, not only time; (−) recruiting lawyers and
  preparing matched tasks; ethics and confidentiality of the tasks (fictional matters only). Pending: owner's choice;
  participants; task set reviewed by a lawyer. Research: docs/RESEARCH.md §9.

  Triage 2026-11-28 (Claude, under the owner's delegation): stays Proposed. Unblocked only by recruiting 10-12 lawyers and matched tasks. Not a software task.
- ADR-040 (Rejected 2026-11-28 on measurement, decided by Claude under the owner's delegation, which included the install): The drafting model runs with its mixture-of-experts weights on CPU and everything else on
  GPU. Context: measured 2026-11-26 on the demo machine (RTX 5060 8 GB, Ollama 0.40.13): gemma4:26b-a4b-it-qat is split
  by whole layers, 68 % CPU / 32 % GPU; generation 27-30 tokens/s, prefill 375 tokens/s, cold load 46.5 s. The model is
  a mixture of experts (about 4B active parameters per token); llama.cpp can keep attention and shared weights on the
  GPU and only the routed experts in RAM (`--n-cpu-moe N`, `-ot exps=CPU`). Options: (A) keep Ollama's layer split;
  (B) run the drafting model under `llama-server` (OpenAI-compatible) with expert offload, pinned by the GGUF's sha256
  like any model (ADR-014), Ollama kept for the embedder and the utility model; (C) a smaller dense model. Recommendation:
  B, measured. Consequences: (+) community reports on 8 GB cards with similar 35B-A3B models show generation rising from
  about 4 to about 33 tokens/s; (−) those reports are anecdotal and on other models, no Gemma figure was found; a second
  runtime to install and pin; a runtime change is a model change (golden run, invariant 2). Pending: owner's choice;
  tokens/s, prefill and p50/p95 per answer on this GPU before and after. Research: docs/RESEARCH.md §10.
  Triage 2026-11-28 (Claude, under the owner's delegation): stays Proposed. Unblocked only by installing llama-server (a second runtime) on the owner's machine and pinning a GGUF; a system install is outside the delegation.
  Measured 2026-11-28 on the demo machine (RTX 5060 8 GB): llama.cpp b12375 (CUDA 13.5 build, sha256 checked, in
  C:/Users/USER/Tools/llama.cpp) on the SAME GGUF Ollama serves (blob sha256:4c856523..., gemma4 26B-A4B Q4_0, no new
  download), llama-bench, 6 000-token prompt, 256 generated, flash attention, batch 2048: experts of 20 layers on CPU
  343 t/s prompt / 33.2 t/s generation; 16 or 12 layers overflow the 8 GB (68-91 / 7-12 t/s); whole-layer split
  (10 or 14 GPU layers) 323 / 19.4 and 236 / 23.4. Ollama on the same workload, uncached prompt (a unique prefix per
  run; an identical prompt is served from its prompt cache, which first showed 34 000+ t/s), OLLAMA_MAX_LOADED_MODELS=3:
  ~538 t/s prompt / ~30.6 t/s generation over 3 runs. One answer of 5 600 prompt + 256 generated tokens: Ollama ~18.8 s,
  the best llama.cpp setting ~24.0 s (+28 %). Generation is 8 % faster with expert offload but prefill, which dominates
  with our 6-12k-token contexts, is 36 % slower. Decision: keep Ollama. The earlier 375 t/s prefill was measured before
  ADR-041's setting.
- ADR-041 (Accepted 2026-11-26, option B chosen by the product owner; the cause was measured, not assumed): Retrieval latency is profiled, and the embedder is kept resident if model swapping is the
  cause. Context: retrieval p50 is 3.16 s and p95 5.55 s (golden-20261109T084417Z), which is far slower than an indexed
  search over ~18 900 rows should be; the embedder (bge-m3) and the drafting model share 8 GB of VRAM through Ollama,
  and a cold load of the drafting model takes 46.5 s. The cause is not yet known. Options: (A) do nothing; (B) profile
  each stage (query embedding, each arm's SQL, fusion, rerank, expansion) and, if swapping dominates, keep both models
  resident (`OLLAMA_MAX_LOADED_MODELS`, `keep_alive`) or run bge-m3 on CPU; (C) cache query embeddings (helps only
  repeated queries). Recommendation: B. Consequences: (+) possibly the cheapest latency win; the profile also gives the
  per-stage numbers every later change is measured against; (−) keeping two models resident on 8 GB may push more of
  the drafting model to CPU (interacts with ADR-040). Pending: owner's choice; the per-stage profile. Research:
  docs/RESEARCH.md §11.
- ADR-042 (Accepted 2026-11-28 for D: 5 fragments instead of 8, decided by Claude under the owner's delegation of 2026-11-28; B pending a pruner model): Irrelevant citable units are pruned from the context before generation, never words
  inside a unit. Context: prefill runs at 375 tokens/s, so the 12 000-token context budget costs about 32 s per attempt,
  and a regeneration pays it again; rag.md already notes that fewer good fragments beat many mediocre ones. Provence
  (Chirkova et al., ICLR 2025) prunes sentences inside the reranker's own forward pass at almost no extra cost; XProvence
  (arXiv 2601.18886) is multilingual. Options: (A) keep full parent expansion; (B) prune whole citable units (fracciones,
  párrafos of an expanded article) by a pruner's relevance score, keeping the unit the query hit and its caput;
  (C) prune at sentence level as Provence does (rejected: a unit cut inside breaks the verbatim check and changes what
  "the cited fragment" means); (D) measure top-5 against top-8 expansion first (rag.md). Recommendation: D, then B.
  Consequences: (+) fewer prefill tokens and less distraction for the model; (−) a pruned unit is not citable, so a
  correct citation can become impossible (the ADR-020 failure in reverse); the pruner is a model to pin. Pending:
  owner's choice; faithfulness and false-refusal runs with and without pruning. Measured 2026-11-26 (`evals/profile_retrieval.py`): retrieval itself is 0.56 s at the median (query embedding 0.02 s, both arms < 0.1 s, the dense rerank of 21 texts 0.36 s), with or without the drafting model resident. The 3-9 s seen in full runs was Ollama keeping ONE model at a time: each turn unloaded gemma to embed the query (bge-m3 reload ~4.5-6.5 s) and reloaded gemma to generate (17-21 s); fewer GPU layers for gemma did not help, running bge-m3 on CPU made Ollama unload gemma anyway. With `OLLAMA_MAX_LOADED_MODELS=3` (tested on a second, temporary Ollama on port 11435) both stay loaded: gemma reload 0 s, embedding 0.4 s, generation unchanged (27-29 tokens/s); the same four golden cases went from a median of 61 s to 28 s end to end and retrieval from ~7 s to ~1.2 s (`golden-20261127T044716Z-adr041-latency-check` vs `...-adr041-after-coresident`; 4 cases, one regenerated in the first run). `scripts/dev-up.ps1` sets the variable when it starts Ollama and warns otherwise; `doctor` checks it; docs/LOCAL_DEMO.md documents it. Pending: setting it on each machine whose Ollama starts outside the script (the Windows tray app reads the user variable at start). Research: docs/RESEARCH.md §12.
  D measured 2026-11-28 (`golden-20261128T032627Z-adr042D-top5`, retrieval_rerank_top 5) against the three typed runs of
  ADR-033 (8): every case the same outcome (0 better, 0 worse; false refusal 1/20, gold cited 0.947, recall 0.95),
  regenerations 0.16 -> 0.04, median answer 39.9 s -> 35.7 s, p90 71.9 s -> 49.2 s, char precision 0.133 -> 0.201,
  char recall 0.890 -> 0.850. Decision: default 5. Not measured: faithfulness (no lawyer grades yet); the lower char
  recall means some gold text is no longer shown, though no answer changed. The τ gate reads the best score, so the
  calibration is unaffected. B (pruning units inside the context) stays Proposed: it needs a pruner model (download).
- ADR-043 (Accepted 2026-11-26: verified already true, now guarded by a test): The regeneration prompt keeps the first attempt's prompt as an exact prefix, so its
  prefill is reused. Context: one regeneration is allowed per answer (rag.md); llama.cpp, under Ollama too, reuses the
  KV cache for an identical prompt prefix; at 375 tokens/s a 12k-token context is about 32 s of prefill. Whether today's
  composer keeps the prefix identical is not verified. Options: (A) leave as is; (B) check, and if needed compose the
  retry as the same system and user turns plus the original answer and the feedback appended at the end, with a test
  that the retry prompt starts with the first prompt byte for byte; (C) also order the fixed layers first for every
  request (already the layer order: core, workflow, persona, session, fragments). Recommendation: B. Consequences:
  (+) up to ~30 s saved on every regenerated answer; (−) appending the failed answer may anchor the model to it (measure
  the regeneration success rate before and after). Pending: owner's choice; the check of the current composer; retry
  latency before and after. Measured 2026-11-26: the retry keeps the system prompt (where the context lives) and starts its user turn with the original user text, so Ollama reused the cached prefill: 0.8 s instead of 14.1 s for a 6 400-token prompt. `tests/validation/test_loop.py` now asserts the byte-for-byte prefix, so a change that breaks it fails a test. No code change was needed. Research: docs/RESEARCH.md §13.
- ADR-044 (Rejected 2026-11-28 with ADR-040, decided by Claude under the owner's delegation): Speculative decoding is measured, starting with the n-gram mode that needs no draft model.
  Context: answers copy long statute passages from the context (verbatim quotations are required to match it); llama.cpp
  offers a draft-model mode, EAGLE-3 and an n-gram mode that drafts tokens from text already in the prompt. EAGLE-3
  reports up to 6.5x in its paper, but Meta reports 10-30 % at batch size 1 on H100s, and matching EAGLE-3 draft
  checkpoints are scarce. Options: (A) none; (B) n-gram speculative decoding; (C) a small draft model of the same family;
  (D) EAGLE-3 if a checkpoint for the drafting model exists. Recommendation: B first (no new model), C if B helps little.
  Consequences: (+) possibly faster generation of quoted text at no quality cost (speculative decoding does not change the
  output distribution); (−) depends on ADR-040's runtime (`llama-server`); gains at batch size 1 on consumer hardware are
  uncertain. Pending: owner's choice; tokens/s on real answers with and without. Research: docs/RESEARCH.md §14.
  Triage 2026-11-28 (Claude, under the owner's delegation): stays Proposed. Unblocked only by the llama-server runtime of ADR-040 (Ollama exposes no n-gram speculative decoding); blocked on ADR-040.
  Rejected 2026-11-28 without a separate run: it needs ADR-040's llama-server runtime (Ollama exposes no speculative
  decoding), which is ~28 % slower per answer on this machine because of prefill. Speculative decoding only speeds
  generation, ~8 s of a ~19 s answer, so even a 30 % gain there (~2.4 s) cannot win back the ~5 s llama.cpp loses on
  prefill. Reopen if Ollama adds speculative decoding, or if a llama.cpp build matches Ollama's prefill.
- ADR-045 (Rejected at this scale 2026-11-28, decided by Claude under the owner's delegation of 2026-11-28; tripwire registered): Vectors are stored as half precision (`halfvec`), and binary quantization stays unused at
  this scale. Context: pgvector 0.7+ offers `halfvec`, reported to halve vector and index storage with similar search
  quality, and binary quantization with full-precision rescoring for large collections; the corpus holds ~18 900 chunks.
  Options: (A) keep `vector(1024)`; (B) `halfvec(1024)` for the column and the HNSW index; (C) binary quantization plus
  rescoring (meant for millions of rows). Recommendation: B, low priority. Consequences: (+) half the memory for vectors
  and the index, which matters as firms upload documents; (−) a change of stored representation, built aside as a new
  generation (ADR-006) with a retrieval-only golden run; no latency gain expected at this size. Pending: owner's choice;
  recall@8 and scores before and after (the tau calibration uses these scores). Research: docs/RESEARCH.md §15.
  Decided 2026-11-28 without building it: the live index holds about 20 000 chunks, so 1024 float4 dimensions take
  about 80 MB and halfvec would save about 40 MB, on a machine where the drafting model needs several GB; the cost is a
  new index generation (ADR-006), a retrieval-only golden run and a τ recalibration (the scores move). No latency gain
  is expected at this size (ADR-041 measured retrieval at 0.56 s, mostly reranking). Kept as the first option once
  memory matters: Revisit at >500k chunks (ops tripwire `chunks-total-halfvec`).
- ADR-046 (Proposed, 2026-11-26): The embedder is adapted to this corpus with hard negatives taken from its own confusions.
  Context: the dense signal could not tell "art. 123 fracc. XIII CPF" from "art. 123-B-XIII CPEUM" (ADR-022), and
  distractors reach the top 8 in 16 % of golden cases. GPL (Wang et al., NAACL 2022) adapts a dense retriever with
  synthetic queries and cross-encoder pseudo-labels; R-GPL (arXiv 2501.14434) refreshes hard negatives during training
  and improved 13 of 14 BEIR datasets. Options: (A) keep bge-m3 as is; (B) GPL-style adaptation where the hard negatives
  are this corpus's known confusions: same-numbered articles of other laws and states, and repealed versions of the same
  unit; (C) switch embedder (ADR-047). Recommendation: B, after ADR-047's comparison. Consequences: (+) aims at the exact
  failure that cost recall before ADR-022; (−) a new embedding generation built aside (invariant 5, ADR-006); synthetic
  queries are model-written, so evaluation must use lawyer-reviewed cases, not more synthetic ones; training needs a GPU
  session. Pending: owner's choice; retrieval-only golden runs before and after, per category. Research:
  docs/RESEARCH.md §16.
  Triage 2026-11-28 (Claude, under the owner's delegation): stays Proposed. Unblocked only by a GPU training session and model-written queries; it also needs lawyer-reviewed cases to evaluate. Run ADR-047's reranker comparison first.
- ADR-047 (Rejected 2026-11-28 for B on measurement, decided by Claude under the owner's delegation, which included the download; C not built): Qwen3-Reranker-0.6B, and Qwen3-Embedding-0.6B as an embedder, are measured against the
  current dense cosine. Context: the cross-encoder bge-reranker-v2-m3 was discarded (AUC 0.892 vs 0.934, 16 s per query
  on CPU, near-zero scores for English over Spanish; tau-20261107T212422Z). Qwen3-Reranker-0.6B (Apache-2.0, June 2025)
  reports 66.36 on multilingual retrieval (MMTEB-R) against 58.36 for bge-reranker-v2-m3, but in the vendor's own runs on
  top of its own first stage. Options: (A) keep dense cosine; (B) Qwen3-Reranker-0.6B as the reranker; (C) also
  Qwen3-Embedding-0.6B as the embedder. Recommendation: B, measured exactly as the last reranker was (AUC on the probe
  sets, false-refusal cost, cross-lingual scores, CPU latency); C only if B shows the first stage is the limit.
  Consequences: (+) possibly better separation of covered and absent topics, which also tightens tau; (−) a reranker
  changes the score scale, so tau must be recalibrated (ADR-036); C is a new embedding generation. Pending: owner's choice;
  the calibration run with the new reranker. Research: docs/RESEARCH.md §17.
  Triage 2026-11-28 (Claude, under the owner's delegation): stays Proposed. Unblocked only by downloading Qwen3-Reranker-0.6B (~1.2 GB) and adding a dependency; outside the delegation. The harness is ready: `evals.calibrate_tau --reranker` plus a retrieval-only golden run measure it as the last reranker was measured; note ADR-048 found that fusion stops mattering behind a dense reranker, so a better reranker is where retrieval gains would come from.
  Measured 2026-11-28 (`tau-20261128T203812Z`, generation 4, same 81 covered / 66 absent probe wordings as
  `tau-20261127T210329Z`): `QwenReranker` in app/rag/rerank.py, pinned to Hugging Face commit e61197ed, scored as the model
  card documents (P("yes") of a fixed yes/no instruction), CPU. AUC 0.910 vs 0.935 for dense cosine (m = 2: 0.910 vs
  0.923). Its scores crowd near 1: absent wordings score 0.996 ("tratamiento para el dolor de cabeza" -> a CPF article),
  0.989 (a building permit in San Pedro, a municipality not loaded), 0.982 ("Jalisco inheritance rules" in a Nuevo
  León session); at τ 0.58 it answers 97.5 % of covered and refuses only 48.5 % of absent wordings; its best point,
  τ 0.895, refuses 71 % and answers 90 %; per topic (ADR-036), 17 of 22 absent topics have a wording that passes, vs 10
  of 22 with dense. Latency: 147 wordings in 44 621 s, about 303 s per query, against 0.36 s for the dense rerank
  (ADR-041). Worse separation and ~800x slower: rejected without a golden run (a reranker that cannot separate
  covered from absent topics would only move τ, ADR-005). The class stays, reachable only from
  `evals.calibrate_tau --reranker qwen`, for a re-test on a GPU build of torch or a larger Qwen3 reranker. C (the
  Qwen3 embedder) is not pursued: B gave no sign that a Qwen3 model separates this corpus better.
- ADR-048 (Rejected 2026-11-28, decided by Claude under the owner's delegation of 2026-11-28; RRF stays): Lexical and semantic scores are fused by a tuned convex combination instead of fixed RRF.
  Context: fusion is RRF with k = 60, untuned (rag.md). Bruch, Gai and Ingber (ACM, 2023, arXiv 2210.11934) find that a
  convex combination of normalised scores beats RRF in and out of domain, needs only a small sample to tune its single
  parameter, and that a tuned RRF generalises poorly. Options: (A) keep RRF k = 60; (B) a convex combination with one
  weight, tuned on the probe sets and validated on the golden set; (C) tune RRF's k. Recommendation: B against A.
  Consequences: (+) a one-parameter change with published evidence; (−) fusion would depend on raw scores, which rag.md
  forbids today ("fusion depends only on ranks"), so the rule itself changes, and determinism (stable tie-breaks) must
  still hold; with 25 golden cases the weight must not be fitted to the test set. Pending: owner's choice; retrieval-only
  runs per category for A and B. Research: docs/RESEARCH.md §18.
  Measured 2026-11-28 on generation 4: RRF vs convex fusion (each arm min-max normalised per query) at alpha 0.3,
  0.5, 0.7, 0.9, retrieval-only golden (`golden-20261128T0243..-0251..-adr048-*`) and probe sets (`tau-20261128T0245..`
  to `...0253..`). Every setting: recall@8 0.95, leakage 0, distractor rate 0.16, char recall 0.890 (char precision
  0.1334 -> 0.1324), probe gold in top 8 for 75/81, AUC 0.935, at τ 0.58 87.6 % / 80.3 %. Convex changed the hit set
  of 1-2 cases (gd2-014/015), below rank 8 or away from gold. Why: the dense reranker re-orders the fused pool by
  cosine, so fusion only decides which candidates sit at the edge of the 20-candidate pool. Decision: keep RRF (it
  reads ranks only, as rag.md requires). The convex code stays behind `retrieval_fusion` (tested) to re-measure if the
  reranker changes, which is when the pool's composition would matter (ADR-047). Found while measuring: run records
  did not include the fusion and other switches; they now do.
- ADR-049 (Accepted 2026-11-27, option B chosen by the product owner and adopted as index generation 4 with ADR-052): Each chunk is contextualised for retrieval by deterministic text (its article's lead-in and
  the full chapter titles) before any model-written context. Context: Anthropic's contextual retrieval (2024) prepends
  chunk-specific context before embedding and lexical indexing and reports retrieval failures down about 35 % with
  embeddings alone and about 49 % with BM25 as well; this project already prepends a breadcrumb, a structural version of
  that idea. Two deterministic gaps remain: a fracción is embedded without its article's lead-in sentence (rag.md lists
  "caput glue" as pending) and some chapter titles were dropped at ingestion (found 2026-11-26, e.g. "CAPITULO IV" with no
  name). Options: (A) leave as is; (B) glue the caput lead-in and restore full chapter titles in the embedded text (the
  stored `text` stays an exact slice: rag.md); (C) B plus a short model-written context per chunk (hours of local
  inference for ~18 900 chunks, and generated text inside the index). Recommendation: B; C only with evidence B is not
  enough. Consequences: (+) better retrieval of fracciones and the regime tags of ADR-031 become reliable; (−) a chunker
  change: new `chunker_version`, a generation built aside (ADR-006) and a golden run before and after (invariant 2).
  Pending: owner's choice; retrieval-only and full golden runs per category. Evidence added 2026-11-26 (while implementing ADR-031): two normalizer defects in the stored LFT. (a) Títulos written with cardinal numbers ("TITULO ONCE", "DOCE", "TRECE", "CATORCE", "QUINCE", "DIECISEIS" in data/corpus/text/LFT.txt, lines 9435-14413) are not recognised, so every article after art. 522 (authorities, procedure, evidence, strikes procedure) carries "TITULO DECIMO Prescripción" in its breadcrumb, which is embedded with its text; (b) a Capítulo whose name is on the next line after a blank line ("CAPITULO IV" / "Rescisión de las relaciones de trabajo") keeps no name. Fixing either changes chunks: it needs the generation flip of ADR-006 first. Measured 2026-11-26 and NOT adopted
  (owner's choice after the numbers): both defects fixed in the MX normalizer (chunker v2), built as index
  generation 2: 432 junk heading-name units gone, 10 article texts no longer carry the next heading, no article or
  fracción id lost, 20 473 -> 20 016 chunks. Golden `golden-20261127T060836Z-before-adr049-structure` vs
  `golden-20261127T064516Z-after-adr049-structure`: recall@8 0.95 -> 0.95, leakage 0 -> 0, refusal accuracy 5/5 ->
  5/5, false refusal 2/20 -> 4/20 (McNemar 2 worse / 0 better, p = 0.5). Repeated 3 more times per generation
  (`...-rep-gen1-{1,2,3}`, `...-rep-gen2-{1,2,3}`): gd2-024 ("art. 15-C") correct 4/4 on generation 1 and 0/4 on
  generation 2, gd2-009 4/4 vs 2/4. Cause of gd2-024, read in the outputs: the units are byte-identical in both
  generations, but with the junk units gone a long amendment list (`TRANS4-UNICO-P2`) enters the top 8 and the
  model attributes the repeal of art. 15-C to it; the citation exists, so the validator (provenance) accepts it.
  Rolled back to generation 1 and the parser change reverted; generation 2 is kept retired; the fixtures stay in
  `tests/ingestion/test_heading_names.py` as strict xfails. Pending: the transitorio misattribution (a reform
  decree's lists of article numbers) addressed first, then this fix rebuilt and measured again.
  Measured again 2026-11-27 with ADR-051's decree check on, and NOT adopted again (same rule as before): the fix was
  re-applied and checked identical to the stored generation 2 (all 9 public documents: same ids, text and
  breadcrumbs), generation 2 re-activated. `golden-20261127T081458Z-after-decree-check-gen1` vs
  `golden-20261127T083503Z-after-decree-check-gen2`: false refusal 2/20 -> 4/20 (McNemar 2 worse / 0 better, p =
  0.5), recall, leakage and refusal accuracy unchanged. gd2-024 is now refused instead of misattributed (no wrong
  answer reaches the user), but it is not answered on generation 2 in any of 5 runs, and gd2-009 is answered 2/5
  (5/5 on generation 1). Rolled back; the code is kept in git history as a commit and its revert. Pending: why the
  model declines or adds an uncited framing sentence when the junk heading units are gone (a model or prompt
  question, not a parsing one).
  CORRECTION 2026-11-27: every gd2-009 failure above was a validator bug, not the model. `_NUMBER_START` held a
  backspace byte instead of `\b`, so "…art. 123, Apartado B, fracc. XIII: …" was cut at "fracc." and its first half
  reported as uncited (generation 2's answers write the reference that way). Fixed in commit 9c81376: replaying 154
  stored attempts changes exactly the 6 gd2-009 attempts on generation 2, all to grounded. Measured with both
  validator changes (`golden-20261127T173959Z-after-numstart-gen1` vs `golden-20261127T175956Z-after-numstart-gen2`):
  false refusal 2/20 vs 3/20 (McNemar 1 worse / 0 better, p = 1.0), recall, leakage, citation precision and refusal
  accuracy equal; gd2-009 answered on both; the one difference is gd2-024, refused on generation 2 (0/6 runs answered
  there, 5/5 on generation 1), never misattributed since ADR-051. The decision on generation 2 is the owner's again.
  Owner's choice: find gd2-024's cause first. Found and fixed as ADR-052 (decree dates), built with this fix as
  generation 3; gd2-024 still declined 5/5 there, so both were rolled back again (see ADR-052). Pending: the model's
  decline on gd2-024 with a clean, dated context (a prompt/model question for prompt-lab); generations 2 and 3 are
  kept retired for a re-test.
  ADOPTED 2026-11-27 together with ADR-052 as amended (chunker v4, generation 4): no golden case worse than
  generation 1, see ADR-052 for the runs.

- ADR-050 (Accepted 2026-11-28 for B and D, C pending; decided by Claude under the owner's delegation of 2026-11-28): The law is retrieved as of a date: versions carry valid time separately from the time we
  loaded them, and a session may fix the date of the facts. Context: legal questions are about the version in force on
  the date of the facts, not today's. Cymbler, Guez and Fabre (ICML 2026, arXiv 2608.09393) built a versioned corpus of
  32 436 article versions of the French tax code and found that RAG over a current-only corpus retrieved the
  date-applicable version 0 % of the time. This project: (1) only has a boolean `include_historical` (current text, or
  every version), not "as of date D"; (2) 8 of the 9 stored public documents have `valid_from` NULL (checked
  2026-11-26), so no answer can show that its version applied on a given date; (3) `store.ingest_document` retires the
  previous version with `valid_to = current_date`, the day the reform was DETECTED, while the new version's
  `valid_from` is the publication date read from the text: the CPF shows the old version in force until 2026-11-25 and
  the new one from 2026-11-13, twelve days claimed by both; and publication is not always entry into force (the decree's
  transitorios decide); (4) the E2E-LAB-01 dismissal happened on 2026-10-03 and was answered from the LFT loaded on
  2026-11-07, with no record that this was the version in force on the date of the facts. Options: (A) keep the boolean;
  (B) bitemporal versions: valid time (`valid_from`/`valid_to`, from the decree's entry into force, or explicitly
  "unknown") kept apart from transaction time (`ingested_at`, a new `retired_at`); retiring sets the old `valid_to` from
  the new version's `valid_from`, never from the detection day; an optional as-of date on the session (a date picker on
  the case sheet, validated, never inferred from free text, like jurisdiction), applied inside
  `build_jurisdiction_predicate()` as `valid_from <= D < valid_to`; answers state the as-of date; when no loaded version
  covers D, or its dates are unknown, the system refuses with a fixed reason ("no tenemos la versión vigente al …")
  instead of answering from today's text; (C) B plus backfilling earlier versions of each loaded law from its official
  history of reforms (corpus work per law, ADR-017 rules); (D) a temporal golden track in the style of FiscalQA Pro:
  questions whose correct version is not the current one, scored on version correctness, with repealed and future
  versions as distractors. Recommendation: B with D, then C one law at a time. Consequences: (+) a reform no longer
  creates a period in which two versions both claim validity; an answer can say which version applied on the date that
  matters, or say it cannot; (−) a schema change and a predicate change (the isolation and predicate property tests
  extend to dates); entry-into-force dates need reading the transitorios, which a person must check per reform; until
  C, most as-of dates before 2026-11 will be refused, which is honest but limits usefulness; the stored CPF overlap must
  be corrected by an explicit, reviewed data migration (invariant 3: nothing is deleted, dates are corrected). Pending:
  owner's choice; the entry-into-force dates of the loaded versions (a person reads each decree); the temporal golden
  cases, lawyer-reviewed. Research: docs/RESEARCH.md §20.
  Built 2026-11-28 (B and D): (1) a reform now retires the old version at the new one's `valid_from` when known
  (store.ingest_document, test); (2) `app.ingestion.validity` corrected the stored CPF overlap (2026.11 valid_to
  2026-11-25 -> 2026-11-13; dates only, superuser, dry run first); (3) `SessionContext.as_of` applied inside
  `build_jurisdiction_predicate()` (known validity covers the date; unknown never does; firm documents always
  searched), refusal `retrieval.no_version_as_of` (catalogues, refusal card); (4) migration 0016
  `conversations.as_of_date` (past dates only, excludes include_historical), API, key-points sheet, scope panel date
  field (Brand.md §9.10); (5) the temporal track `evals/golden/golden_temporal_v1.jsonl` (4 ai-draft cases, apart from
  the main suite): retrieval 4/4 (`golden-20261128T030241Z-adr050-temporal-retrieval`). Bitemporal `retired_at`
  (transaction time apart from valid time) was not added: `ingested_at` plus the corrected `valid_to` cover today's
  questions; it stays open with C. Consequence, stated in the UI and the docs: with one dated version in the corpus,
  most dated questions are refused. Pending: C (load earlier, dated versions of each law, a person checking each
  decree's entry into force); lawyer review of the temporal cases.

- ADR-051 (Accepted 2026-11-27, option "number + verb" chosen by the product owner): A sentence that credits a cited
  decree with a change must match that decree's own list, checked by code. Context: with index generation 2 (ADR-049)
  golden gd2-024 wrote "art. 15-C was repealed" and cited `MX-FED-LFT-TRANS4-UNICO` (the 2012 reform that ADDED
  15-A to 15-D) while the repealing decree (`TRANS13-PRIMERO`: "se derogan los artículos 15A; 15-B; 15-C, y 15-D")
  was in the same context; the citation existed, so the validator (provenance) accepted it 3 times out of 3. The
  corpus holds 430 such decree-list units (CPF 170, CPEUM 158, CCF 55, LFT 47). Options: (A) number + verb in the
  validator; (B) number only (misses "repealed" cited to a decree that reformed the article); (C) retrieval pins the
  decree that names the article (prevents it upstream, does not check the sentence); (D) A and C. Decision: A.
  `app/validation/decrees.py` parses a transitorio's list into the articles it reforms, adds and repeals (the
  numbers before the first verb of a chunk cut mid-list are `unknown`, and defer to the expanded article's own list);
  a sentence that cites a decree list and says article X was repealed / reformed / added must have X under one of
  its verbs in a cited decree; otherwise `decree_mismatches` -> one regeneration with code-written feedback ->
  system refusal. Only `-TRANS` units are decree lists; quoted text is masked; article ids are compared as written.
  Evidence: replaying all 87 stored attempts of the 8 golden runs of 2026-11-26 flags exactly the 3 misattributions
  and changes nothing else; E2E-LAB-01's replay fixture unchanged; mutation check 13/13 (new mutant); golden on
  generation 1 `golden-20261127T081458Z-after-decree-check-gen1` identical to `golden-20261127T060836Z-before-adr049-
  structure` (same three failing cases, false refusal 2/20, refusal accuracy 5/5, leakage 0); on generation 2 it
  turned the misattribution into a refusal. Consequences: (+) the first check aimed at what a decree says, not only
  that it exists; (-) a claim about a decree phrased without a change verb, or naming an article with words, is
  not checked; a wrong claim inside a list the parser cannot read passes as before. Pending: lawyer review of the
  parser on the 430 units; whether option C is still worth measuring.

- ADR-052 (Accepted 2026-11-27 as an option, "date + move headings" chosen by the product owner; measured and NOT adopted
  yet): A reform decree's heading travels with its own decree, and every transitorio unit carries its decree's
  publication date. Context: investigating gd2-024 on generation 2 (ADR-049): the two decree fragments in its context
  carried no date, so the model saw a decree that ADDED art. 15-C (2012) next to one that REPEALED it (2021) with no
  way to order them, and declined. Cause: each "DECRETO ... / Publicado en el Diario Oficial de la Federación el ..."
  heading was glued to the PREVIOUS decree's last unit (32 such headings in the LFT, 159 CPEUM, 163 CPF, 59 CCF), so
  no unit knew its own date and some showed another decree's. Options: (A) date in the label + move the heading lines
  to their own decree; (B) date only, texts untouched (the stray lines keep showing a wrong date); (C) accept the
  refusal. Decision: A, as chunker v3 (`normalizer_mx`: the heading block is held and given to the decree's first
  transitorio unit; if no transitorio unit follows, the block is re-read and stays where it was, so the structure
  is unchanged; the date labels transitorio units: "Artículo Primero transitorio, decreto DOF 23-04-2021").
  Evidence: on the real corpus against generation 2, every document's text is covered exactly once (line multiset
  identical), 16 ids vanish (heading-only units, renumbered split parts; 0 referenced by messages, saved sources,
  golden or probe sets; 8 in the CPF reform's lineage) and 7 are new; dated transitorio units CPEUM 836/836, CPF
  617/629, LFT 179/204, CCF 166/186 (a numbered "ARTICULO 1o.-" inside transitorios is read as a paragraph and gets
  no date: a known limit, in a test). Built with ADR-049 as generation 3 (`golden-20261127T185149Z-after-decree-dates-
  gen3` vs `golden-20261127T173959Z-after-numstart-gen1`): the conflicting decree left gd2-024's context and the
  repealing one is at rank 1 with its date, yet the model declined 5/5 (`...-rep-gen3-gd2024-{1..4}`); false refusal
  3/20 vs 2/20 (McNemar 1 worse / 0 better, p = 1.0), everything else equal. Rolled back to generation 1 and reverted
  (commits 2217c59, 90f6d10); generation 3 kept retired. Consequences: the parser change is ready and verified; what
  blocks it is the model's behaviour on one case. Pending: why the drafting model declines gd2-024 on generations 2
  and 3 (prompt-lab, ad-hoc runs); lawyer review of the date labels.
  AMENDED and ADOPTED 2026-11-27 (owner: "headings as hidden units"). Prompt-lab probe, gd2-024's real generation-3
  prompt sent to gemma4:26b 5 times per variant: as built, declined 5/5; heading lines removed from the gold fragment
  only, answered 5/5; removed from the other decree fragments only, declined 5/5; the date removed from the gold
  fragment, declined 5/5; from the other fragments, answered 5/5. A fragment that opens with a long multi-law decree
  title, next to other dated decrees, is what made the model decline. Chunker v4: each decree heading block is its
  own unit flagged as navigation (stored, never searched: rag.md), placed before the decree's first unit; the dates
  stay in transitorio labels. Real corpus vs generation 2: text covered exactly once, 15 ids vanish (none referenced),
  386 hidden heading units, no searchable unit opens with "DECRETO por". Generation 4 (with ADR-049):
  `golden-20261127T195859Z-after-hidden-headings-gen4` vs `golden-20261127T173959Z-after-numstart-gen1`: 0 worse /
  0 better; recall 0.95, leakage 0, refusal accuracy 5/5, false refusal 2/20, citation precision 1.00 on both;
  gd2-024 answered 4/4 (`...-rep-gen4-{1,2,3}`), now stating "reforma publicada en el DOF el 23-04-2021", and
  gd2-009 4/4. Generation 4 is live; 1 to 3 are kept retired for rollback.

- ADR-053 (Accepted 2026-11-28, decided by Claude under the owner's instruction "download legislation and code for
  Mexico (Baja California, Michoacán, Guanajuato, Jalisco) and USA (Arizona, Texas, Nevada, Florida), then run the
  evaluations"): The corpus grows by one comparable code per new state, read from official sources only, into the
  live generation; a source that refuses automation is recorded, not evaded.
  Context: the corpus held one state per country (Nuevo León, California). Options considered: which law per state
  (the whole state corpus / one code comparable across states / the most-asked topic); sources (official only / any
  copy, e.g. Justia); where to write (the live generation 4 / a new generation built aside). Decision: (1) Mexico:
  each state's Civil Code (same subject as Nuevo León's, so the same question has a same-subject distractor in
  every other state); US: each state's core employment law next to California's Labor Code (Texas Labor Code Title
  2, 328 sections; Florida Statutes ch. 448, 450, 760, 96 sections; Arizona Revised Statutes 23-350 to 23-381, 30
  sections). (2) Official sources only (data/corpus/MANIFEST.md, sha256 in SHA256SUMS): Justia and other copies
  were found first and not used. Nevada's legislature answers 403 to automated requests, robots.txt included: not
  evaded, not loaded; the jurisdiction is in the catalog (migration 0018 adds AZ, TX, NV, FL) and a Nevada session is
  refused for lack of sources. Arizona's robots.txt asks a 120 s crawl delay: honoured (30 pages, ~1 h).
  Guanajuato's file is on an S3 host the congress page links to, while the congress host disallows `/uploads`: noted
  for a person's review. (3) Written into the live generation: invariant 5 holds (same embedder, chunker version
  and thresholds; ingestion's own guard checks it), and new documents change no existing chunk. 12 698 chunks, none
  over the window. Code that the expansion needed, each verified not to change any live document: the US grammar
  accepts hyphenated section numbers ("23-350"; California's parse is identical with and without it);
  `scripts/extract_us_statutes.py` converts Texas/Florida/Arizona HTML to the California dump format, putting on
  their own line only subdivision levels the grammar types correctly (Florida's (1)/(a)/1. and Arizona's A./1./(a)
  are not California's (a)/(1)/(A)); the Docling clean-up splits article headings glued in one paragraph and drops
  Docling's list markers before them (Baja California: 1 147 glued headings; Guanajuato: 2 020 list-marked
  articles); the MX grammar keeps a code's printed reform history ("ARTÍCULO 498.- Fue reformado por Decreto ...",
  ~590 lines in Baja California) as one hidden unit instead of ~600 duplicate articles; every other loaded text
  parses identically before and after (compared node by node). The brief verifier and the explicit-reference
  resolver know the new laws by name (a bare "Labor Code" stays California's), and a stem uses the parser's own
  token rule. Sources without a fixed official file are declared `inbox_only` (Michoacán: http only; Texas: a zip;
  Florida, Arizona: many pages); the canary lists them as such. BC, GTO and JAL keep their official URL, but its
  file name carries the reform date: a reform published under a new name is NOT seen by the watcher.
  Evidence: suite `evals/golden/golden_states_v1.jsonl` (25 ai-draft cases: one same-subject question per state
  with the other states' articles as distractors, exact identifiers, cross-lingual, refusals incl. Nevada and
  Texas workers' compensation, which is not loaded). Retrieval-only `golden-20261128T183115Z-states-v1-retrieval`;
  full run (gemma4:26b, production configuration) `golden-20261128T184222Z-states-v1-full`: recall 21/21 [84-100 %],
  leakage 0/25 [0-14 %], other states' distractors in the top 5 0/25, false refusal 0/21 [0-16 %], refusals 4/4,
  citation precision 30/30, gold cited 21/21, regenerations 5/25, median 20 s. Existing suite after ingestion:
  `golden-20261128T183153Z-after-states-retrieval` vs `golden-20261128T032627Z-adr042D-top5`: all 25 cases retrieve
  the same units with the same gate decision (the predicate keeps other states out by construction; with identical
  context and T = 0 the answers are identical, so no full re-run). Consequences: (+) the pre-filter, the gate and
  the validator are now measured on four codes they were not built on, in both countries; (−) all 25 cases are
  ai-draft (no release claim); found while measuring and NOT fixed here: (a) in state sessions the Federal Civil
  Code is retrieved and cited next to the state's code (gs1-001 to 005: CCF 2398 or 1916 ranked first, the state
  article second), though CCF art. 1 limits it to federal matters: an applicability problem like ADR-031's;
  (b) the clean-up split exposes the same glued-heading defect in two live texts, Nuevo León (~130 articles read as
  part of the previous one, e.g. arts. 636-639) and the Federal Civil Code (arts. 236, 2679, 2952), not re-cleaned
  here because that changes live chunks (ADR-006); (c) Arizona was first ingested with a nesting error (its "(a)"
  items typed as subsections) and re-ingested as version 2026.11; the faulty version is retired, not deleted
  (invariant 3), so a historical session can still see it. Pending: a person reviews each site's terms of use and
  the Guanajuato S3 route; lawyer review of the 25 cases; Nevada through the inbox; (a) and (b) as their own changes.
- ADR-054 (Accepted 2026-11-28 in warning mode, decided by Claude under the owner's instruction to fix what the
  evaluation found, in a new branch): A citation of a federal-matters-only code in a Mexican state or municipal
  session carries a notice; nothing is refused or re-ranked. Context: ADR-053 (a): in gs1-001 to 005 of
  `golden-20261128T184222Z-states-v1-full` the answer cited the Código Civil Federal (arts. 2398, 1916) next to the
  state's own article, and ranked it first. A state session stacks federal law by design (jurisdictions.md), which
  is right for the Constitution and the Ley Federal del Trabajo, but CCF art. 1o says it governs "en asuntos del
  orden federal" and CPF art. 1o "los delitos del orden federal": in a civil or criminal question of the common order
  the state's code governs. Options: (A) do nothing; (B) re-rank: state units ahead of CCF/CPF in state sessions (a
  retrieval change: golden before/after and a τ check, and a federal-matter question asked in a state session would
  lose its law); (C) drop CCF/CPF from state sessions in the predicate (wrong for federal matters, which a state
  session can raise); (D) a deterministic notice next to the citation, like ADR-031 D. Decision: D. A closed list
  in `app/corpus/regimes.py` (`FEDERAL_SCOPE_CODES`: CCF, CPF; the LFT and the CPEUM are not in it), checked in
  `_citations` against the session's country and level; `applicability = "federal_scope"`, shown in Brand.md's
  notice style with catalog keys es-MX/en-US. The answer, its citations and the validator are unchanged, so no
  golden run is needed (invariant 2: no prompt, chunker, embedding, retrieval or router change). Evidence:
  replaying the notice over stored answers flags exactly the 5 CCF citations of gs1-001..005 (30 citations in
  `golden-20261128T184222Z-states-v1-full`) and none of the 50 citations of `golden-20261128T064911Z-production-
  2026-11-28`; `tests/test_regimes.py`. Consequences: (+) the lawyer sees why the federal article may not apply; (−)
  the federal article still ranks first in those questions; B stays open, to be measured with lawyer-reviewed
  cases (a re-rank must not hide federal matters). Pending: lawyer review of the list and the wording.
  B built and adopted 2026-11-28 (decided by Claude under the owner's delegation; the notice of D stays):
  `local_first` in `app/rag/pipeline.py`, behind `retrieval_local_first` (default on): in a Mexican state or
  municipal session, the session's own units that clear tau move just ahead of the FIRST federal-matters-only unit
  (CCF, CPF); nothing else moves, explicitly named units keep going first, and no federal unit is dropped, so a
  federal-matter question asked in a state session still has its law in the context (the concern above). Measured:
  states suite retrieval-only (`golden-20261129T043740Z-adr054B-states-retrieval-off` vs `...043803Z-...-on`):
  gs1-001 to 005 gold rank 2 -> 1, nothing else changed; main suite (`...043828Z-adr054B-main-retrieval-on`): only
  gd2-012 (Nuevo León) changed, gold 2 -> 1; full runs (`golden-20261129T044646Z-adr054B-states-full-on` vs
  `golden-20261128T184222Z-states-v1-full`, `golden-20261129T045942Z-adr054B-main-full-on` vs
  `golden-20261129T041844Z-after-adr063-cpf-full`): 0 worse, 0 better, every rate equal; in gs1-001 to 005 CCF
  citations 5 -> 2 (3 answers cite only the state's own code, 1 puts it first). Pending: lawyer-reviewed cases of
  federal matters asked in state sessions (the risk B was held back for).

### Multi-agent features (ADR-055 to ADR-062, Proposed 2026-11-28, planned by Claude at the owner's request)
ADR-055 is the foundation every other one obeys; 056-062 are features, each measured before it stays (rag.md:
"keep only what earns its place"). Tasks and order: docs/PLAN.md WS10. Nothing here is built yet.

- ADR-055 (Accepted 2026-11-28 for v1, chosen by the owner by asking to build WS10 starting with the comparison; budget values provisional): Agents are bounded model roles inside a pipeline that code orchestrates; no
  role decides scope, verifies another model's law, or loops on its own.
  Context: multi-step work (multi-issue research, comparisons across states, sparring, reacting to reforms) needs
  more than one model call, but the zero-hallucination contract rests on invariants that an agent framework would
  break by default: scope comes only from the validated SessionContext (jurisdictions.md), the system verifies the
  model and never the reverse (invariant 6), the refusal is written by code (ADR-007), a rewrite never replaces the
  user's query (ADR-009), synthesis is direct generation over the context (ADR-008). The drafting model answers one
  request at a time on an 8 GB GPU (~36 s median per answer, ADR-041/042), so N roles cost N times that.
  Options: (A) no multi-agent work, one call per turn as today; (B) code-orchestrated pipelines: a fixed graph of
  steps written in Python (`app/agents/`), where a model is called only for a bounded role (plan, draft, attack,
  summarise) with its own versioned prompt, and every step that produces legal content goes through the SAME
  retrieval predicate and validator as a single answer; (C) an autonomous tool-calling agent (the model chooses
  tools, queries and when to stop) - rejected: the model would choose what to search and could widen scope by
  wording, its stopping and self-checks are model judgements, and its cost and latency are unbounded.
  Recommendation: B, with these rules as code and tests: (1) scope: every retrieval in a pipeline is built from a
  SessionContext the user chose (one per jurisdiction or matter, from the closed catalog); a model's text never
  produces or changes jurisdiction, matter, as-of date or tenant (the property test of jurisdictions.md extends to
  every pipeline); (2) tools are read-only and scoped: retrieval, lineage and the law navigator through the same
  RLS session; no pipeline writes law, deletes, or calls the network (ADR-017 stays: only the watcher has
  network); (3) verification is code: each legal output is validated against the retrieved set of ITS step; a
  model may produce warnings about another model's output only as an advisory role whose agreement with lawyers
  is measured before it gates anything (anti-roadmap; ADR-034); (4) refusal: a step that fails validation is
  refused by the system like any answer, and a pipeline reports which step refused (never "fills in" a gap with
  another step's text); (5) budgets in typed settings, checked at startup like every budget: max steps, max model
  calls, max total tokens, max wall time per pipeline; exceeding one ends the pipeline with a system message,
  never a silent truncation; (6) execution is sequential on local profiles (one drafting call at a time,
  cancellable from the UI, progress shown per step); the Claude profile may run independent steps in parallel,
  behind the same opt-in (ADR-024); (7) traces and audit rows per step (prompt version, retrieved ids, verdict,
  tokens, time), so `replay` re-validates a whole pipeline (ADR-038 B); (8) prompts of every role are layer-2
  files, versioned and pinned (prompts.md). Consequences: (+) multi-step features without a new trust boundary;
  every step is measurable on its own; (−) less flexible than an agent loop by design; each pipeline is code to
  write and test; latency adds up (a 3-step pipeline is ~2 min locally). Pending: owner's choice; the budget
  values (measured, not guessed).
  Built 2026-11-28 (v1, with ADR-057): `app/agents/` (`budget.py`: steps and wall time from typed settings
  `compare_max_jurisdictions` 4 and `pipeline_max_seconds` 600, validated at startup and checked BEFORE each step, so a
  started step always ends validated or refused). Rules (1)-(4), (6) and (7) hold for the comparison by reusing the
  single-answer path per step; (8) holds because v1 adds no prompt. Not built yet: the pipeline-wide property test
  for every future pipeline, `evals.run --pipeline` (ADR-062), parallel steps for the Claude profile, background
  runs (ADR-061). The budget values are provisional until measured on real comparisons.

- ADR-056 (Built and measured 2026-11-28, NOT adopted as a default, decided by Claude under the owner's delegation;
  code kept, off): A planner role splits a multi-issue question into sub-questions that only ADD
  searches; the user's question keeps its ranks and the answer stays one direct generation.
  Context: a question such as "despido de una trabajadora embarazada sin aviso escrito: ¿qué reclama y en qué
  plazo?" mixes three issues (cause, aviso, prescription); one search ranks the best of one issue and the context
  of 5 fragments (ADR-042) misses the others. Options: (A) keep one search; (B) planner (utility model, closed JSON
  schema: at most `planner_max_subqueries` sub-questions, each <= N words, no jurisdiction words honoured) whose
  sub-questions run under the SAME SessionContext and only fill slots after the original query's hits (ADR-009),
  then one drafting call over the union (ADR-008), with a per-issue coverage table written by code from which
  sub-question each cited unit came; (C) one answer per sub-question then merged (map-reduce: rejected by ADR-008
  unless it wins on fidelity AND refusal accuracy). Recommendation: B, behind a switch, off by default.
  Consequences: (+) multi-issue recall; the user sees which issue has no support (the system says it, the model
  does not); (−) one extra utility call (~2-5 s); a sub-question can pull distractors into the context;
  ADR-009's bilingual measurement (still pending) is done with it. Pending: a golden category `multi_issue`
  (lawyer-reviewed, >= 10 cases); retrieval-only and full runs before/after per category; false refusal and
  distractor rate must not get worse.
  Built 2026-11-28 as B: `app/agents/planner.py` (pinned `utility/planner@v1`, a new `utility` prompt layer that
  takes NO variables; the question goes in the user turn only; the `cheap-utility` alias, qwen3:4b; JSON schema;
  `clean` keeps 2-`planner_max_subqueries` distinct sub-questions of <= `planner_max_words` words, otherwise none;
  any failure = no sub-questions), `retrieve(..., extra_queries=)` (each sub-question searched under the SAME
  predicate, never with explicit pins, only once the question itself passed the gate; it adds its best
  `planner_hits_per_subquery` hits that clear tau, after the question's own hits and before carried ones; the
  question alone decides the gate), `ChatResult.issues` (per issue: supported iff a unit its own search found is
  cited; written by code), the planner's output and searches in the trace. Switch: `planner_workflows` (default
  empty). Harness: category `multi_issue`, `gold_issues`, metrics `issue_recall` and `issue_citation`, the
  retrieval-only runner calls the same `planned()` as the answer path; suite `golden_multi_issue_v1.jsonl` (12
  ai-draft cases: MX labor, civil and constitutional; CA, TX, AZ; one cross-lingual). Tests: 12 in
  tests/test_planner.py (a sub-question never rescues a refused question, never reaches another state, never
  displaces the question's hits; the question never enters the system prompt).
  Measured (gemma4:26b drafting, qwen3:4b planning, generation 4). Retrieval-only, multi-issue suite:
  `golden-20261128T235522Z-adr056-mi-retrieval-off` issue recall 16/24; `...235604Z-...-on` (1 hit per
  sub-question) 17/24; `...235658Z-...-on-2hits` 19/24 (3 issues gained, 0 lost, McNemar p = 0.25), any-gold
  recall 11/12 on all three, distractor cases 3/12 -> 4/12, leakage 0. Main suite: planner off identical to
  `golden-20261128T183153Z-after-states-retrieval` in all 25 cases (`...235731Z-adr056-main-retrieval-off`: the
  refactor changes nothing); planner on split only gd2-004 (single-issue questions are left alone) and changed no
  metric (`...235813Z-adr056-main-retrieval-on-2hits`). Full, multi-issue suite, `golden-20261129T000420Z-adr056-
  mi-full-off` vs `golden-20261129T001710Z-adr056-mi-full-on-2hits`: false refusal 2/12 -> 1/12 (1 better, 0
  worse, p = 1.0, within noise), issues cited 12/20 -> 14/22, citation precision 1.00 both, leakage 0 both; median
  answer 26 s -> 67 s, p90 42 s -> 78 s (the planner call plus up to 6 more fragments to prefill). Read in the
  misses: the planner's sub-questions were right in all 12 cases; what fails is their search (e.g. "días de
  descanso por semana" finds CPEUM 123-A-IV, which states the same rule as LFT art. 69, the only gold; only a
  lawyer may credit it as an alternative). Decision: not adopted as a default. The gain is within noise on 12
  ai-draft cases and the answer takes 2.5 times as long; ADR-062's rule (a pipeline must earn its latency) is not
  met. Kept, off, because the retrieval gain points the right way and cost nothing when off. Reopen with
  lawyer-reviewed `multi_issue` cases (alternatives credited) and a planner that does not add ~40 s (the issues
  could be shown without extra fragments). The UI does not show `issues` yet: it would be built with adoption.
  ADR-009's bilingual measurement is still pending (the cross-lingual case mi1-012 found neither issue either way).

- ADR-057 (Accepted 2026-11-28 for v1, option B, chosen by the owner; gate pending): A comparison across jurisdictions runs one scoped answer per jurisdiction the
  user picked and assembles the table in code; no cell may cite another jurisdiction.
  Context: ADR-053 loaded five Mexican civil codes and four US employment codes, so "¿cómo regulan el arrendamiento
  BC, Guanajuato y Jalisco?" is now answerable, but one session can hold one jurisdiction and widening scope is a
  user action, never an inference (jurisdictions.md). Options: (A) none (the user opens one conversation per
  state); (B) a comparison pipeline: the user selects 2-`compare_max_jurisdictions` catalog rows; for each, a
  SessionContext of its own, retrieval, gate and one drafting call with a comparison prompt (a fixed set of
  aspects the user picks from a closed list, or free aspects only in the USER turn); the validator runs per cell
  against THAT cell's retrieved set, so a citation of another state is an invalid id by construction; code builds
  the table (rows = aspects, columns = jurisdictions), a refused cell says "sin respaldo en {jurisdicción}" in the
  system's words; (C) one call with all states' fragments (cheaper, but a sentence could mix states and the
  validator would accept a real id of the wrong state). Recommendation: B. Consequences: (+) the expansion becomes a
  feature; isolation stays provable per cell; ADR-054's notice applies per cell; (−) N drafting calls (3 states
  ~2 min locally); the "differences" sentence across columns is the one place states meet: it is written by code
  from the cells (which aspect is present or absent), never by the model. Pending: owner's choice; cases of a new
  category `comparison` built from golden_states_v1 (leakage 0 per cell is a hard gate).
  Built 2026-11-28 (v1): `app/agents/compare.py` + `POST /compare/stream` (SSE: cell_start, stage, cell, result;
  replaced the same day by background runs, ADR-061) +
  `/comparar` (Brand.md 9.11). Every jurisdiction is checked against the catalog before any model call; each cell is
  `answer_query` in its own tenant transaction and SessionContext with the existing `conversar@v1` prompt (no new
  prompt, so invariant 2 needs no golden run for a prompt); one rate-limit token per cell; a failing cell does not
  hide the others; the summary line (supported / no support / not run) and the columns are code. Choices made while
  building: the form offers only catalog rows with laws of their own loaded (a state without them would be answered
  from federal law alone); v1 has no 'aspects' rows (one question, one cell per jurisdiction); comparisons are not
  stored (each cell's audit row and trace are). Found in the first live run and handled: in "¿Cuándo existe un
  contrato de arrendamiento?" for Baja California and Jalisco, Jalisco's column cited only CCF art. 2398 although its
  own art. 1980 defines the lease (ADR-054's ranking problem); a cell answered ONLY with federal-matters-only codes
  is now marked `only_federal_scope`, said in the column and in the summary ("Solo con código federal"). Evidence:
  `tests/test_compare.py` (9: per-cell isolation on the same article number in two states, a query naming another
  state moves no cell, bad requests refused before any model call, failing model, rate limit, time budget, one
  audit row per cell, the federal-only flag, settings bounds); browser checks 121/121 (keyboard 19/19 and axe light
  and dark on `/comparar`); live, gemma4:26b on the real corpus: BC+JAL 71 s, TX+AZ 33 s ("How soon must an employer
  pay an employee who was fired?": TX § 61.014 and A.R.S. 23-353, each column only its own state). Pending: the
  `comparison` category, lawyer-reviewed, with per-cell leakage as a hard gate; option B of ADR-054 (state code
  first in state sessions), which the comparison makes more visible; background runs (ADR-061) before more than 4
  jurisdictions.

- ADR-058 (Accepted 2026-11-28 for v1, option B, chosen by the owner by asking to build it; built under the
  owner's delegation): Sparring may run N automatic rounds between an opposing-counsel role and a
  strengthening role, each round validated; the user starts, sees and can stop every round.
  Context: Argumentar (ADR-016 d) is one round per user action: attack (`adversarial@v3`) or strengthen
  (`argumentar@v2`). A lawyer preparing a hearing wants several exchanges. Options: (A) keep one round per action;
  (B) a debate pipeline: round k = attack of the current argument, then a strengthened argument that answers it;
  both validated like any answer ([cite:] for law, `[razonamiento estratégico]` for strategy); bounded by
  `debate_max_rounds` and the ADR-055 budgets; retrieval per round uses the argument text AS WRITTEN plus the
  case's carried ids (ADR-016 c); the user's own argument is never rewritten by the model without a mark;
  (C) a judge role that scores who "won" (rejected: an uncalibrated judge, and trial-outcome prediction is in the
  anti-roadmap). Recommendation: B, with the rounds shown as they finish and a stop button. Consequences: (+) a
  real sparring session; (−) rounds compound: a strengthened argument built on an earlier round's reasoning can
  drift from the sources, so each round's citations must come from its own retrieval, and repetition must be
  detected by code (same cited ids and near-identical text -> stop). Pending: lawyer feedback on 3-round sessions;
  the drift and repetition rates measured on the e2e cases.
  Built 2026-11-28 (v1): `app/agents/debate.py` (the loop, pure: round k = attack then strengthen, both the ordinary
  validated answer path of the case; round 1 argues the user's text AS WRITTEN, round k > 1 attacks round k-1's
  strengthened answer with the system's markers removed and clipped to the query limit; stops by code on a refused
  step (`refused_step`, the run names the step; nothing fills the gap), on repetition (same cited units AND difflib
  ratio >= `debate_repeat_ratio` 0.9), on cancel, time budget, rate limit or a failed call, always BEFORE a step);
  run in the background as a `pipeline_runs` row of kind `debate` (ADR-061; migration 0020 adds the kind,
  `conversation_id` with a cascading composite FK, and `messages.debate_round`). Choices made while building:
  (1) no model text is ever stored as the user's: the user's argument is stored once, every step is an assistant
  message labelled with its round, and the page says that round k attacks "el argumento fortalecido de la ronda
  k-1"; (2) one writer per case: a normal turn and a second debate are refused (409 `debate_running`) while one
  runs; (3) a debate counts toward the user's active runs with comparisons (3); (4) `debate_max_rounds` 3,
  provisional; (5) no judge of who won (option C stays rejected). Endpoints: `POST /conversations/{id}/debate`,
  `GET .../debate` (newest run, polled), `POST .../debate/cancel`. UI: the Composer of Argumentar gains "Debatir"
  and a rounds selector on the same text (Brand.md 9.12). Evidence: 12 tests in tests/test_debate.py (the loop:
  alternation, round 2's argument, refused step, repetition, failed call, time budget, settings; the routes: the
  user's argument stored once and every step labelled, a round-2 attack refused by the gate before any model call
  ends the run with `refused_step`, cases only, rounds bounded, a running debate blocks other turns, cancel runs no
  model, a colleague can neither see nor stop it); full suite 2 266 passed; browser checks 137/137 (a debated case
  in light and dark, keyboard). Live (gemma4:26b, federal LFT, a dismissal without written notice, 2 rounds):
  270 s, 4/4 steps answered, 0 invalid citations; round 2's strengthened argument added LFT art. 784 (burden of
  proof on the employer), absent from round 1. Read in the answers, for the lawyer: round 1's attack calls the
  worker's position "una confesión de debilidad procesal" while quoting the art. 47 presumption that favours the
  worker; citation and quotation are verbatim, the reasoning is the faithfulness risk the validator does not catch
  (ADR-034/060). Pending: 3-round sessions on the e2e cases with drift and repetition rates (WS10.T05 DoD); lawyer
  feedback; a marker in the PROMPT (not only the UI) that round k's argument was written by the assistant.
  Measured 2026-11-28 (`evals.e2e.debate`, E2E-LAB-01, 5 arguments x 3 rounds, gemma4:26b; run
  `evals/e2e/runs/E2E-LAB-01-debate-20261129T011218Z.json`, re-scored after a scorer fix): 2 of 5 debates ran all
  3 rounds; 3 stopped at round 1's attack (system refusal: the attack failed validation twice, the adversarial
  workflow's own behaviour, not the loop's; in one the model wrote two ids in one marker separated by a space,
  `[cite: A B]`, which the parser does not split); 12 steps answered, 3 refused, 15 not run; 0 invalid ids in a
  delivered answer, 4 caught and regenerated (7 regenerations). Repetition between consecutive strengthened
  arguments: 4 pairs, 1 with the same sources, difflib ratio median 0.85, max 0.897 (just under the 0.9 stop).
  Drift (share of cited units among the articles the case's script expects, ai-draft reference): round 1 3/7,
  round 2 7/11, round 3 7/11: no fall. New sources per round: 7, 5, 1: round 3 adds almost nothing, so 2 rounds is
  the sensible default and 3 stays the maximum. Time per complete 3-round debate 254-604 s. Found by the
  measurement and fixed in the harness: the first scoring counted the attempts' ids of steps the system REFUSED as
  "delivered" (test added). Pending: whether `[cite: A B]` (space-separated) should be accepted (a validator change,
  measured on its own); lawyer feedback.

- ADR-059 (Accepted 2026-11-28 for v1, on demand, decided by Claude under the owner's delegation; B's unattended run
  rejected): When the reform watcher records a change, an impact role drafts, per affected
  matter, a note of what changed in the units the matter cited, verified, and shown as a draft.
  Context: the watcher already raises deterministic alerts for every conversation, saved source and verification
  that cites an amended, repealed or removed unit (ADR-017 e). The lawyer still has to open both versions and work
  out what it means for the matter. Options: (A) keep the alerts only; (B) an impact pipeline per (matter,
  changed unit): the diff of the two versions is computed by code (the navigator's word diff), the model writes a
  short note citing only the old and new units (both in its retrieved set), validated like an answer, stored as a
  draft in the matter (as visible as the matter, RLS `matter_child`), never sent anywhere; runs inside the daily
  task after the watcher, with the model profile the matter's conversations use and the ADR-055 budgets; (C) the
  model also re-answers the matter's old questions (rejected: an unrequested answer the lawyer did not ask for,
  and it multiplies model calls). Recommendation: B. Consequences: (+) the reform alert becomes actionable; (−) runs
  without a user present, so it is limited to the local profile (no remote data flow without the user, ADR-024) and
  to `impact_max_notes_per_run`; a wrong paraphrase of a reform is the risk the validator does not catch (ADR-034).
  Pending: a lawyer's review of notes on a real reform (the CPF reform of 2026-11-13 is in the corpus).
  Built 2026-11-28 (v1) as B with one deviation, ON DEMAND: a member asks for a note from a reform alert of the
  matter (`POST /matters/{id}/impact/stream`); there is no unattended run, because a nightly job would need a role
  that writes every firm's private matter data (a cross-tenant writer) and would make model calls nobody asked for.
  `app/chat/impact.py`: the unit must be cited by the matter (saved source or a message of its conversations) and the
  lineage must say amended / derogated / removed (else 422 before any retrieval); the WHOLE article of each version
  is loaded (every non-navigation unit of the article stem, `article_units`), because unit boundaries move between
  two parses of the same law; the word diff is computed by code and travels in the user turn marked "no es fuente",
  with the versions named (never bare ids: a bare id in the user turn was copied back without `[cite: ]`, 4 of 5
  notes refused); prompt `workflow/impacto@v1` (strategic: what to review is `[razonamiento estratégico]`); the same
  validator, one regeneration, system refusal; stored in `matter_impact_notes` (migration 0021, private +
  matter_child, cascades with the matter), shown on the matter page as the assistant's draft (Brand.md 9.13).
  Two checks by code BEFORE any model call, both found on the real corpus: (1) `editorial_only`: the two articles
  have the same words once the DOF's notes ("Párrafo reformado DOF ..."), errata and history lines, the "Última
  reforma" header, Docling's list markers and soft hyphens are removed -> refusal `retrieval.impact_editorial_only`;
  (2) `moved_elsewhere`: a run of >= 8 words that left the article sits in another unit of the new version (or
  one that entered it existed in another unit of the old version) -> refusal `retrieval.impact_text_moved` (the text
  moved or was parsed under another article; it was not repealed). On the CPF reform's 85 units the lineage marks
  "amended": 49 editorial only, 22 moved, 13 substantive, 1 without text; before these checks the model was shown
  art. 13's new unit alone and wrote that fracciones VI-VIII "were eliminated" (they sit under art. 12, see ADR-063),
  a verified-looking falsehood the citation validator cannot catch. Live notes on substantive units (gemma4:26b):
  arts. 427 Ter, 162, 426 answered (427 Ter: "con fines de lucro" dropped, "a escala comercial" added, prison 3-7
  years, fines 1 000-10 000 days, each line cited); 424 and 425 refused on quotations of the old wording cited to the
  new text. A clarifying prompt sentence about which version to cite made it worse (bare ids) and was removed
  before the version was released. Evidence: 7 tests in tests/test_impact.py, isolation registry, browser checks.
  Pending: lawyer review of the notes; the quotation refusals on arts. 424-425 (prompt-lab, measured).

- ADR-063 (Accepted 2026-11-28, option B without a generation flip, decided by Claude under the owner's
  delegation): The Código Penal Federal of 2026-11-13 is re-parsed into a new index generation,
  because some of its text sits under the wrong article.
  Context: found while building ADR-059: in the live version 2026.11.13 the text of art. 13, fracciones VI-VIII
  ("Los que dolosamente presten ayuda ...") is stored inside the unit `MX-FED-CPF-ART12-v2026.11.13`; the source text
  (data/corpus/text/CPF.txt) has it under art. 13. An answer quoting it today cites art. 12. The impact check found 22
  of 85 "amended" CPF units whose text moved between units, some of them reorganisations of the official text and
  some parse errors; which is which is not known yet. Options: (A) leave it (answers can cite the wrong article for
  that text); (B) find the parse defect (glued headings or Docling's reading order in the 2026-11-13 PDF), add it as
  a fixture, re-parse the CPF, build a new generation aside (ADR-006) and run the golden suites before/after;
  (C) re-ingest the CPF from the clean text file only. Recommendation: B. Pending: the defect's cause; the golden
  runs; a person's check of the 22 moved units against the DOF.
  Done 2026-11-28. Cause: Docling's reading order on page 7 of the 2026-11-13 PDF (art. 12, then art. 13's fracciones
  VI-VIII, then art. 14, then "CAPITULO III ... Artículo 13 ... I-V"); the PDF's own text layer (pypdfium2) has the
  right order, and Docling had read the previous PDF correctly. Fix, `app/ingestion/reading_order.py`, called by
  `DoclingParser.parse`: a break is an article number lower than one already seen (body only, before the
  transitorios; a CAPITAL "Artículo" heading) whose window (<= 120 lines) holds an article with ORPHAN fracciones
  (not I, II, III...). A heading merely out of order (repealed one-liners, a late article) or a quoted article in
  a note leaves every line under its own heading and is not a break. Inside a break's window Docling's paragraphs
  are reordered by their position in the text layer (long lines by text, short headings when they occur once in
  the window's span, other short lines with the line before them); the window is kept only if it is then in order,
  otherwise left and reported. Measured: 0 breaks in every loaded text file (so no loaded law's parse changes), 1
  in the whole 2026-11-13 PDF (art. 13), repaired; same lines, only reordered. Applied without a generation flip:
  the parse change does not touch the chunker, embedder or thresholds, and invariant 3 forbids changing the text
  behind an existing cite_id, so the corrected text went in as a NEW version through the reform watcher's inbox
  (`2026.11.13r200136`; the watcher refuses identical bytes before parsing, so the fixed parser's output of the same
  official PDF was dropped as CPF.txt). Lineage: 2 units amended (arts. 12 and 13), 1 487 unchanged, 0 added or
  removed: the citations of the misattributed art. 12 now raise reform alerts, as they should. The previous version
  keeps its rows (valid_to = valid_from = 2026-11-13). Evidence: `golden-20261129T035326Z-before-adr063-cpf-retrieval`
  vs `golden-20261129T040407Z-after-adr063-cpf-retrieval`: no gold or gate flip, the 5 cases whose hits changed
  retrieve the same units under the new suffix; temporal suite 1.00 before and after re-pointing gt-001/gt-004's
  gold to the unchanged ART15-CAPUT of the new version (`...040449Z-after-adr063-cpf-temporal-repointed`); full run
  `golden-20261129T041844Z-after-adr063-cpf-full` vs `golden-20261128T064911Z-production-2026-11-28`: 0 worse,
  0 better, every rate equal. 6 tests in tests/ingestion/test_reading_order.py (the CPF page as a fixture).
  Found on the way: (1) golden gd2-006's gold is `MX-FED-CPF-ART367-v2026.11`, a version retired on 2026-11-13, so its
  "gold never retrieved" (ADR-033) is a stale eval, not a system miss: a lawyer re-points it (a gold answer is
  theirs); (2) running the watcher backfilled the lineage of AZ_LABOR's re-ingestion of 2026-11-28 (ADR-053), which
  had none. Pending: a person's check, against the DOF, of the units ADR-059's code classifies as "text moved".

- ADR-060 (Proposed, 2026-11-28): Advisory checker roles (fidelity, applicability) may annotate another role's
  output but never pass or fail it until their agreement with lawyers is measured.
  Context: ADR-055 (3). The validator proves provenance; fidelity and applicability are where wrong answers still
  get through (ADR-031, ADR-034, ADR-054). A second model reading the first one's answer is the obvious multi-agent
  idea and the one the anti-roadmap forbids as a sole verifier. Options: (A) none; (B) an advisory checker (the
  MiniCheck model of ADR-034, or the utility model with a fixed rubric) that adds per-sentence warnings shown like
  ADR-031/054 notices, logged with its inputs; promotion to a gate only through ADR-035's measurement (agreement
  with two lawyers, PPI intervals); (C) the drafting model re-checks its own answer (rejected: invariant 6).
  Recommendation: B, after ADR-034's download decision. Consequences: (+) a place for model-based checks without
  weakening the contract; (−) warnings that are wrong erode trust: shown only with their measured agreement.
  Pending: ADR-034 and ADR-035 (lawyer labels).

- ADR-061 (Accepted 2026-11-28 for option B, chosen by the owner by asking to build it; built with three deviations
  recorded below): Pipelines run as background jobs with persisted step state, so a long pipeline
  survives a page reload and can be cancelled.
  Context: a comparison of 3 states or a 3-round debate takes minutes locally (ADR-055 (6)); the current turn is
  one HTTP request with streamed stages (useWorkbench `running`). Options: (A) keep long requests (a reload loses
  the work; proxies time out); (B) a `pipeline_runs` / `pipeline_steps` pair of tables (tenant-private, personal
  RLS like conversations, in the isolation registry and the erase order), run by the in-process worker thread of
  ADR-025 (one at a time, queued), with the UI polling or streaming step status and a cancel action; results are
  messages of the conversation when done; (C) Celery (WS2.T01): right for a multi-process deployment, more than the
  demo needs. Recommendation: B now, C with the multi-process deployment. Consequences: (+) reliable long work,
  restart reported as `interrupted` like client files; (−) a migration, two tables to keep under RLS tests, UI work
  under Brand.md. Pending: owner's choice; the UI states in Brand.md (queued, running step k of n, refused step,
  cancelled).
  Built 2026-11-28 (migration 0019, `app/agents/runs.py`, `app/api/compare.py`, `/comparar`). Deviations from B, each
  for a reason found while building: (1) ONE table `pipeline_runs` (private + personal, a nullable `matter_id` so the
  template applies unchanged), its cells in a `steps` jsonb rewritten after each cell, instead of a second
  `pipeline_steps` table: one RLS surface fewer, and a cell is only ever read with its run; (2) the cell and stage in
  flight live in the process's memory, not in the row: writing them needs a second connection while the cell's own
  transaction is open (the isolation tests run on ONE pooled connection on purpose, and they deadlocked), and they
  mean nothing after a restart; (3) runs get their OWN single thread, not the client-file thread of ADR-025, so a
  comparison of several minutes never holds an upload back. Kept from B: one run at a time, queued; a run queued or
  running before the process started is reported `interrupted` on read (finished cells kept); cancel and delete are
  read before each cell, so a started cell ends validated (ADR-055 (5)); results are a comparison run, not messages
  of a conversation (a comparison has no conversation). `POST /compare/stream` was replaced by `POST /compare/runs`
  + `GET /compare/runs[/{id}]` + `POST .../cancel` + `DELETE`; a user holds at most `pipeline_max_active_per_user`
  (3) active runs (`compare_queue_full`, 429). Evidence: 16 tests in `tests/test_compare.py` (7 new: kept and seen
  only by its author, not by a colleague or another firm; queued cells pending; cancel before the start and during a
  cell; queue limit per user; restart -> interrupted; delete of a queued run), `pipeline_runs` in the isolation
  registry, the matter-sharing test and the erase order; full suite 2 242 passed; browser checks 129/129 (a
  reopened, cancelled run in light and dark). Live (gemma4:26b, real corpus): TX+AZ+CA in 101 s, polled only, each
  column citing its own state (Tex. Lab. Code § 61.014, A.R.S. 23-353, Cal. Lab. Code § 201(a)); the API killed after
  the first column and restarted: the run read back `interrupted` with the Texas column kept. Pending: the cap of 4
  jurisdictions stays until a real 8-column comparison is measured; progress is per process (a multi-process
  deployment needs Celery, option C).

- ADR-062 (Proposed, 2026-11-28): Every pipeline is evaluated against the single-call baseline on its own golden
  category, step by step, and is kept only if it wins without a hard gate getting worse.
  Context: rag.md and the Library-RAG lessons: plausible pieces lost when measured (map-reduce, equal-weight
  fusion). A pipeline has more ways to fail than one call, and its cost is several calls. Options: (A) judge by
  demos; (B) for each pipeline: a lawyer-reviewed golden category (`multi_issue`, `comparison`, `debate`,
  `impact`), the single-call baseline and the pipeline run on the same cases (>= 3 runs where the model is not
  deterministic), per-step metrics recorded in the run (retrieval per step, verdict per step, budget hits), the
  hard gates unchanged (leakage 0, citation precision 1.00) and checked PER STEP, McNemar on flips (ADR-032),
  latency and model calls reported with the gain; `evals.run` learns `--pipeline NAME`. Recommendation: B.
  Consequences: (+) a pipeline that does not earn its latency is removed, as any other piece; (−) four new
  categories need lawyer time before any of these features is called better. Pending: lawyer authors and
  reviewers; the harness work (WS10.T01).

- ADR-064 (Accepted 2026-11-28, decided by Claude under the owner's delegation): A citation group written with
  spaces only, `[cite: A B]`, is read as two ids when EVERY space-separated token is a whole, well-formed cite_id.
  Context: ADR-058's measurement: a debate step was refused because both attempts wrote
  `[cite: MX-FED-LFT-ART47-FRACII-v2026.11 MX-FED-LFT-ART47-FRACXV-v2026.11]`; it was the attempts' only failure, and
  both ids were citable in that step (fracc. XV was a hit and art. 47 was rendered whole). Options: (A) keep
  rejecting it (one regeneration, then refusal); (B) split on whitespace when every token matches the chunker's own
  cite_id grammar (`CITE_RE` / `CF_CITE_RE`); (C) split on any whitespace (rejected: "Fracción IV" would become two
  tokens and the parser would read prose as ids). Decision: B, in `parse_citations` (`_ids_of`), mirrored in the
  page's `splitIds` (web/src/lib/answer.ts) so the chips and "Copiar con citas" read the same groups. The contract
  is unchanged: every id must still be in THIS query's retrieved set, and a group mixing ids and words ("A y B")
  stays one invalid token. Evidence: replaying 623 stored attempts (every `replay.jsonl` and the CI fixture) with
  the old and the new parser gives identical verdicts (0 changed; the 38 attempts that differ from their recorded
  verdicts differ the same way under both parsers: validator fixes made after those runs); 2 occurrences of the
  form in ~700 stored outputs, both the A2 debate step; mutation check 15/15 killed; tests in test_validator.py and
  web/tests/lib.test.ts. Consequence: a rarely seen format no longer costs a regeneration or a refusal; nothing
  becomes citable that was not.

- ADR-065 (Accepted 2026-11-29 for the record, decided by Claude under the owner's delegation; nothing removed): The
  per-arm retrieval baselines rag.md requires are recorded; on both suites the lexical arm adds no recall and the
  rerank adds no recall over the fused order, and both stay.
  Context: rag.md ("baselines before optimization") asks for semantic-only, lexical-only, RRF and RRF + rerank as
  separate runs; none was ever recorded. Two measurement switches were added (`retrieval_arms` both | semantic |
  lexical; `retrieval_rerank_order` False keeps the fused order while the tau gate still reads the rerank scores),
  defaults unchanged, both recorded in every run. Retrieval-only, generation 4, deterministic, one run each
  (`golden-20261129T0638..-0641..-base-{main,states}-{hybrid,semantic,lexical,rrf-norerank}`):
  main suite recall@5 hybrid 0.95, semantic only 0.95, lexical only 0.30, fused order without rerank 0.95; distractor
  rate 0.12 / 0.12 / 0.00 / 0.16; char precision 0.201 / 0.200 / 0.610 / 0.222, char recall 0.850 / 0.850 / 0.300 /
  0.890; leakage 0 in every arm. States suite recall 1.00 / 1.00 / 0.38 / 1.00, distractors 0 in every arm. Per
  category the semantic arm alone equals hybrid in every category; lexical alone keeps exact identifiers (0.75 main,
  1.00 states, mostly through the explicit-reference pins of ADR-022, which run in every arm) and loses statutory
  lookup (0.00 main) and cross-lingual (0.00). Reading: `websearch_to_tsquery` ANDs every word, so a natural question
  rarely matches (ADR-022 measured the OR variant and rejected it); on these AI-drafted cases fusion inherits the
  semantic ranking and the rerank re-sorts the same pool (as ADR-048 found for convex fusion). Options weighed:
  (A) drop the lexical arm; (B) drop the rerank ordering; (C) keep both and record. Decision: C. The lexical arm costs
  < 0.1 s, the hybrid search is an architectural choice of DEVELOPMENT.md for legal identifiers that embeddings blur, and
  25 + 25 AI-drafted cases cannot show what it is for: lawyer-written queries with exact terms ("art. 123 apartado
  B", "§ 1983") are where it should matter. The rerank stays because it lowers the distractor rate (0.16 -> 0.12)
  and is the score the gate is calibrated on. Pending: the same four runs on lawyer-written cases; re-run whenever
  the reranker or the lexical query changes.

- ADR-066 (Accepted 2026-11-29, decided by Claude under the owner's delegation): A law whose official site publishes
  each reform under a new file name is followed from its official listing page; built for Guanajuato only.
  Context: ADR-053 noted that BC, GTO and JAL keep an official URL whose file name carries the reform date, so the
  watcher, which checks one fixed URL, never sees a reform published under a new name (on S3 the old file stays
  online, so not even a 404 tells). Options: (A) leave it (the canary sees a disappearing file, not a new one);
  (B) read each state's official listing page and follow the newest link matching the law's pattern; (C) guess the
  next file name (rejected: a guess is not a source). Decision: B, where a listing exists that code can read.
  `CorpusDoc.listing_url` + `listing_pattern` (a numeric group `order`), `app/ingestion/listing.py` (standard
  library: hrefs made absolute, https only, highest `order` wins, ties by URL); the watcher reads the page with the
  same rules (robots.txt of the page's host and, for a new file, of the file's host; one request; a block recorded,
  never evaded), and a page with no matching link is a `failed` layout outcome: the old file is NOT fetched instead.
  The canary (ADR-029) reads the listing too and says "a NEWER file is listed" or `layout`. Guanajuato: the code's
  page at congresogto.gob.mx (robots allows `/codigos`) links every consolidation as
  `uploads/reforma/pdf/<id>/CCG_REF_*.pdf` on S3 (robots.txt 404 = allowed, RFC 9309); on the live page of
  2026-11-28 the newest is id 3689, the file we hold (live canary check: ok, "newest listed file"). Not done:
  Baja California's laws page does not list the codes (its codes page was not found) and Jalisco's listing is built
  by a search script with no stable links; both stay as before, and a reform there is seen only if the old file
  disappears or a person drops the new one in the inbox. Evidence: 4 pure tests (tests/ingestion/test_listing.py),
  3 watcher tests (tests/test_listing_watch.py: newest file found and ingested, no match = layout failure with the
  old file not fetched, a 403 listing = blocked), 1 canary test. Pending: listing routes for BC and JAL once a
  person finds a readable official page; the terms-of-use review of each site (ADR-053).

- ADR-067 (Accepted 2026-11-29, decided by Claude under the owner's delegation): The glued article headings that
  ADR-053 (b) found in the stored Nuevo León and Federal Civil Codes are separated, as new versions through the
  watcher's inbox; no generation flip.
  Context: ADR-053's clean-up rules (an upper-case heading with ".-" never starts mid-line; Docling's list markers
  before a heading are dropped; a heading after a sentence end starts its own line) were checked to leave every
  loaded text's parse identical, except two that were left alone because fixing them changes live chunks: about 130
  Nuevo León articles read as part of the previous one (e.g. arts. 636-639) and CCF arts. 236, 2679 and 2952.
  Options: (A) wait for each law's next reform; (B) a new index generation (ADR-006); (C) the ADR-063 route: the
  corrected text enters as a new VERSION through the inbox, because a cite_id's text may never change (invariant 3)
  and the chunker, embedder and thresholds are unchanged. Decision: C. Only the three rules were applied to the
  stored texts (not a full re-clean): Nuevo León's text is identical ignoring whitespace (2 926 -> 3 056 article
  headings); the CCF loses exactly its three list markers ("4. ", "- ", "- "). Parsed before ingesting: CCF 3 516 ->
  3 519 units, 0 lost, 3 added, 3 texts trimmed; Nuevo León 3 184 -> 3 301, 138 added, 9 trimmed, 21 ids gone, all
  split parts (-P1/-P2) of over-long glued articles now whole units; none of them is cited by any message, saved
  source, impact note, golden or probe case. Watcher: CCF `2025.11.14r224727` (unchanged 3 363, amended 3, added 3),
  CC_NL `2026.11.28` (unchanged 2 978, amended 17, removed 2, added 130). Evidence: retrieval-only main and states
  suites after re-pointing the 6 eval ids the lineage marks unchanged (`golden-20261129T065318Z-after-glued-main-
  retrieval-repointed`, `...065341Z-after-glued-states-retrieval-repointed`) vs the baselines of ADR-065: every case
  the same units, gate decision and gold rank (only version suffixes differ), so with T = 0 the answers are the same
  and no full run was made (as in ADR-053/063); temporal suite 4/4; tau re-checked on the new corpus
  (`tau-20261129T065540Z`: AUC 0.935, at 0.58 87.6 % covered answered / 80.3 % absent refused, unchanged), 0.58 kept
  and its record updated by hand (`--write` would have stored the 0.61 candidate). Consequences: the 130 Nuevo León
  articles are now citable as themselves; the CCF's new version takes its validity from its header ("Última reforma
  publicada DOF 14-11-2025"), so a dated question after that date is now answered from it (a person should confirm
  the date, ADR-050); Nuevo León's header format ("ÚLTIMA REFORMA PUBLICADA EN EL PERIÓDICO OFICIAL ... DEL 16 DE
  ENERO DE 2026") is not read by the watcher, so its dates stay unknown, as before. The first after-run showed recall
  0.95 -> 0.85 only because two gold ids pointed to the retired versions: an eval artefact, fixed by the re-pointing.
  Pending: read the Nuevo León header date; the "CAPITULO XVI ... Art. 635" line, where a chapter heading and an
  article share a line, still parses the article inside the chapter heading.

- ADR-068 (Accepted 2026-11-29, decided by Claude under the owner's delegation): An index rebuild reproduces law
  versions whose source can no longer be re-read as it was, and still refuses anything it cannot verify.
  Context: building generation 5 for ADR-046 stopped twice ("the source no longer hashes to the stored checksum").
  (1) The CPF version 2026.11.13 was stored from the official PDF as Docling read it BEFORE the reading-order repair
  of ADR-063; today's parse repairs it, so it no longer hashes to what was stored. (2) AZ_LABOR's faulty first version
  (ADR-053 c) points to the same file as its corrected version, which now holds the fix. So no generation could be
  built any more: a silent loss of ADR-006's rollback path. Decision: (1) `DoclingParser.parse(...,
  repair_reading_order=False)`; the rebuild tries it when today's parse does not hash, and accepts it ONLY if it hashes
  to the stored checksum (verified on the real PDF: with repair no, without repair yes); (2) a RETIRED law version
  whose source does not hash is rebuilt from its own tree, under the firm-document rule (every unit keeps its id and
  text, otherwise stop). A live law is always rebuilt from its source. Evidence: 3 tests
  (tests/ingestion/test_rebuild_source.py), the existing 9 rebuild tests; generations 5 and 6 built with 0 removed /
  added / changed units in every document and the same 41 445 (cite_id, text) pairs as generation 4.

- ADR-046 measured 2026-11-29 and REJECTED for both variants tried (decided by Claude under the owner's delegation,
  which included GPU sessions): bge-m3 adapted with LoRA on this corpus's hard negatives does not earn its place.
  Built as B: `scripts/embed_adapt/` (export: 3 225 units, one per article, from all 15 laws, holding out every article
  any golden or probe case names (57); questions: one per unit by the local drafting model gemma4:26b, 25 % in the
  other language, no article numbers; hard negatives: the current embedder's top hits and same-numbered articles of
  other laws, only inside the positive's own session stack, dropping candidates >= 0.95 x the positive's score;
  2 903 train / 322 dev). Training in a separate CUDA environment (torch 2.14.1+cu130, transformers 5.22.2, peft 0.22.0,
  RTX 5060, peak 4 GiB), LoRA on BAAI/bge-m3@5617a9f6, merged, converted with llama.cpp b12375 to F16 GGUF and served by
  Ollama exactly as bge-m3 (conversion of the untrained model reproduces Ollama's bge-m3 at cosine 1.0; the trained
  one matches its PyTorch output at 0.99999). Each variant built as its own index generation (same units and text as
  generation 4), tau calibrated for it on the same probe sets and set at the operating point that answers about as
  many covered wordings as today, then retrieval-only suites compared per case with generation 4.
  Variant 1 (`bge-m3-legal`, 2 epochs, lr 1e-4, rank 16, temperature 0.02, GGUF sha256 beb5475f..., generation 5,
  `tau-20261129T143229Z`): dev recall@5 0.972 -> 0.997; probe AUC 0.926 vs 0.935; main recall 0.95 = 0.95, gold rank
  better in 4 cases and worse in 2, distractor cases 3 -> 4, char recall 0.850 -> 0.821, gd2-002 refused by the gate;
  states 1.00 = 1.00, gs1-011 (must refuse) passes the gate; multi-issue issue recall 16 -> 17/24 (mi1-012 cross-lingual
  found). Variant 2 (`bge-m3-legal-v2`, 1 epoch, lr 3e-5, rank 8, temperature 0.05, sha256 55a90b85..., generation 6,
  `tau-20261129T152109Z`): dev 0.972 -> 0.988; probe AUC 0.939 vs 0.935, and at tau 0.48 it refuses 82 % of absent
  wordings while answering 91 % of covered (today 80.3 % / 87.6 %): a better gate; but main recall 0.95 -> 0.90
  (gd2-001 loses its gold), gd2-002 gate-refused, gs1-011 passes the gate, two multi-issue cases rank lower.
  Runs `golden-20261129T1434..-adr046-gen5-*`, `golden-20261129T1527..-adr046v2-gen6-*`. Decision: keep bge-m3; both
  generations rolled back and kept retired, both models kept in Ollama for a re-test; live stack re-checked identical
  to the baseline (`golden-20261129T152944Z-after-adr046-rollback-main-retrieval`). Reading: the adapted models learn
  the synthetic questions (dev saturates) and shift mass, gaining cross-lingual and some ranks, losing others; on 66
  AI-drafted cases no variant is better without a case worse. The gate gain of variant 2 is the one signal worth
  re-testing. Pending: lawyer-written questions as training and evaluation data (the AI-drafted questions share the
  corpus's vocabulary on both sides); a re-test of variant 2 with those.
  2026-11-29: generations 5 and 6 pruned (83k chunks, database 2 659 -> 1 983 MB after VACUUM; retrieval re-checked
  unchanged); a re-test rebuilds them in ~30 min from `bge-m3-legal`/`-v2`, which stay in Ollama.

- ADR-069 (Accepted 2026-11-29, decided by Claude under the owner's delegation): Baja California and Jalisco are
  followed from their official listings too, and the watcher reads state reform dates written with the month in
  words. Closes the two items ADR-066 and ADR-067 left pending.
  (1) Listings. Jalisco: the codes section of the congress's Biblioteca Virtual (`busquedasleyes/Listado'2.cfm`,
  linked from `LeyesEstatales.cfm` as "#Codigos") links the code as `.../Documentos_PDF-Códigos/Código Civil del
  Estado de Jalisco-240626.pdf` (yymmdd); the page is ISO-8859-1 and its hrefs carry raw accents and spaces, so
  `listing.decode` reads the page by its charset and `listing.canonical` percent-encodes each link as UTF-8, the
  form the registry's URL has; "(anterior)" never matches. Baja California: its laws page lists the codes only after
  the page's own selector picks "CÓDIGOS VIGENTES" (an ASP.NET postback, `ddl_legislatura` = 2); `CorpusDoc.
  listing_form` names the two fields a browser sends and `listing.read_listing` does one GET and posts the page's
  own hidden fields back once (`UrllibFetcher.get(..., form=)`). That is two requests to the listing per run, both
  reads (the form filters a list; nothing is written); the canary's "one request per source" became one per
  source and method. Patterns: `TOMO_[IVX]+/(?P<order>\d{8})_CODCIVIL.PDF` (BC), `Jalisco-(?P<order>\d{6}).pdf`
  (JAL). Live (2026-11-29): the canary finds, for BC, JAL and GTO, that the newest listed file is the one held, and
  the watcher's dry run reports all three unchanged. robots.txt of both hosts answers no rules (allowed, RFC 9309).
  (2) Dates. `watch.published_on` also reads "ÚLTIMA REFORMA PUBLICADA ... DEL 16 DE ENERO DE 2026" (Nuevo León) and
  "... EL 26 DE SEPTIEMBRE DE 2022" (Michoacán), the date on the SAME header line, and Guanajuato's "Reforma: P.O.
  ...; 18-12-2025" (never its 1967 publication date); an impossible date or one on a later line gives None. On the
  stored texts it reads CC_NL 2026-01-16, CC_MICH 2022-09-26, CC_GTO 2025-12-18; the federal laws read as before;
  BC, JAL and the Monterrey regulations print no reform date and stay unknown. Applied to the stored Nuevo León
  version as an explicit superuser data step (dates only, invariant 3): `CC_NL 2026.11.28` valid_from 2026-01-16,
  then `app.ingestion.validity --apply` ended `2026.11` there (was the detection day). Temporal and states suites
  unchanged (1.00). Evidence: 5 listing tests, 1 date test, canary routes for both states. Pending: a person confirms
  each date against the Periódico Oficial (ADR-050); the terms of use of both sites (ADR-053).

- ADR-070 (Accepted 2026-11-29, decided by Claude under the owner's delegation, GPU session): Reform-impact notes
  label each fragment as the previous or the current text, and a line comparing them cites both (`impacto@v2`); a
  note longer than its table allows is refused, not an internal error. Closes ADR-059's pending refusals of
  arts. 424-425.
  Context: ADR-059's live notes refused some substantive units because the model quoted the OLD wording while
  citing only the NEW text. Reading the prompt found why: both versions of a law carry the same citation
  ("Código Penal Federal, art. 424"), so a fragment's `cita` never said which text it was, and v1 asked each line for
  "la cita del fragmento que lo sostiene" (one) although a line that compares two texts rests on both. Measured with
  a new harness, `evals/e2e/impact.py` (the real API, a measurement matter created and deleted, 5 substantive CPF
  units x 3 repetitions, each attempt's verdict from its trace; gemma4:26b): v1 9/15 (424 and 427 Ter refused 3/3,
  every failed attempt `bad_quotes`); v1 + labels 9/15 with the units swapped (424, 427 Ter answered; 425, 426 now
  quoting both wordings under one id); v2 without labels 6/15 plus 3 internal errors; v2 + labels 12/15 and 13/15 in
  two runs (25/30). Runs `evals/e2e/runs/impact-20261129T16*`. Decision: v2 + labels (`impact_version_labels`,
  default on; `impacto@v2` pinned). Nothing was relaxed: the verbatim check is unchanged (a quotation must be in a
  fragment cited in its own sentence; citing both versions is what lets a line quote both). Found by the ablation and
  fixed: art. 426 without labels wrote a grounded note over 12 000 characters, which passed the validator (limit
  200 000) and broke `matter_impact_notes.content`'s CHECK (an internal error, 3 of 3); the workflow's validator
  limit is now the table's (`NOTE_MAX_CHARS`), so such a note is regenerated once and then refused by the system
  (regression test, failing without the fix). Read in the delivered notes: art. 424's lines match both texts (prison
  6 months-6 years -> 3-7 years, fine 300-3 000 -> 1 000-10 000 days, "con fin de lucro" -> "a escala comercial"),
  each line citing both versions. Not claimed: significance or determinism (the impact runs are not repeatable case by
  case the way the golden suite is: the first repetition after a restart differed); legal completeness of a note,
  which is a lawyer's review. Pending: the remaining refusals write `[MX-...; MX-...]` without `cite:` (the bare-id
  copy of ADR-059); accepting that form would change the citation format for every workflow (validator, replay,
  mutation check, the page's `splitIds`), a decision of its own.

### Commercial accounts (ADR-071 to ADR-074, 2026-11-29, decided by Claude under the owner's delegation)
The owner's plan: the company provisions each client firm, its single administrator and the seats of the package
it bought (`docs/BUSINESS-PLAN.md`, `docs/DEPLOYMENT-PLAN.md`, both local and git-ignored). Built as one change
(migration 0022, `app/tenancy/accounts.py`, `app/accounts.py`, `app/api/firm_users.py`), 14 tests in
`tests/test_accounts.py`.

- ADR-071 (Accepted 2026-11-29 for v1): The operator manages firms through a command that writes firms and
  subscriptions as `legalai_provisioner` and users as `legalai_app` under the firm's anchor; it never reads a firm's
  content. Options: (A) keep `app.demo`; (B) an operator command now, the separate control-plane service of the
  deployment plan later; (C) a platform "superadmin" inside the app (rejected: the operator would sit inside every
  firm's perimeter; ADR-026 already said such a role needs a separate privileged service). Decision: B.
  `python -m app.accounts plans|create-firm|list|add-user|set-plan|replace-admin|disable-user|enable-user|
  reset-password|suspend|activate|offboard`. `list` prints plan, seats, status and COUNTS of users only. New:
  `plans` (global catalog: esencial 3, despacho 10, corporativo 25, dedicado 25 seats, feature flags; no prices in
  the database: prices are the business plan's hypotheses) and `tenant_subscriptions` (one row per firm: plan,
  seats, status), RLS template `provisioned` (the firm reads its row; only the provisioner writes; `legalai_app`
  holds SELECT only, tested: a firm cannot raise its own seats). `offboard` is the command `StoreRegistry.offboard`
  lacked: it needs the slug twice, retains the audit log unless `--erase-audit` (ADR-013), and registers every
  declared store, the ones this installation does not run as `NotDeployedStore` with the reason in the report
  (object storage, cache, traces in API memory, LLM gateway, job queue), never as a silent "clean". Not built: the
  control-plane service and console, billing, usage metering, plan features enforced per route (the flags are
  stored, not yet checked).
- ADR-072 (Accepted 2026-11-29): Exactly one active administrator per firm, enforced by a partial unique index over
  the active users whose role is 'admin' or the legacy 'owner'. 'owner' stays as an alias of admin because the
  migration runs under FORCE RLS and cannot rewrite user rows (multi-tenancy.md); new administrators are 'admin'.
  The firm administrator adds MEMBERS only; the operator replaces the administrator (`replace-admin`: the old one
  becomes a member, both sessions end, one transaction). `app.demo` makes the first user of a firm its admin and
  later ones members. Existing firms (one owner each) satisfy the index.
- ADR-073 (Accepted 2026-11-29): Seats are enforced by a trigger on `users`: making a user active fails
  (`seats_exhausted`) when the firm's active users fill its subscription; serialized per firm by a transaction
  advisory lock; disabling frees a seat; re-enabling needs one. A firm with no subscription row (a local or internal
  installation, e.g. the demo firms) has no limit. The operator cannot lower seats below the active users.
- ADR-074 (Accepted 2026-11-29): Users can be disabled, and sessions are revocable. Correction of what the business
  and deployment plans first said: `principal()` already re-read the user and the firm's status on EVERY request, so
  suspending a firm or deleting a user already ended open sessions at once. What was missing: disabling a user
  without deleting their work, and revoking sessions on a password reset. `users.status`, `disabled_at`,
  `token_version`; every token carries `tv`; disabling or resetting a password bumps it, and `principal()` refuses a
  token of another version or of a disabled user (401 "session revoked"); a disabled user cannot log in. A token
  issued before this change has no `tv` and reads as version 0 (tested), so open sessions survived the upgrade.
  Firm administrator's API: `GET /firm/users` (seats and users), `POST /firm/users` (a member, password returned
  once), `POST /firm/users/{email}/disable|enable|reset-password`, admin only, under the firm's RLS (a firm admin
  never sees another firm's users, tested). Not built: the web page for it (Brand.md first), email invitations
  (no mail provider yet: passwords are handed over by the admin), second factor.
- `docker-compose.yml`: `restart: unless-stopped` on postgres and redis, so they come back after a reboot
  (docs/DESPLIEGUE.md, section 5.2).

- ADR-075 (Accepted 2026-11-29, decided by Claude under the owner's delegation): A bracket holding only whole,
  well-formed cite_ids with the `cite:` marker omitted (`[MX-...; MX-...]`) is read as that citation, normalized to
  the canonical `[cite: ...]` before every check and in the delivered text. Closes the pending item of ADR-070.
  Context: the remaining impact-note refusals (art. 427 Ter, 3 of 3 in some runs) and two golden attempts wrote
  their citations without the marker; the validator saw no citation at all. Options: (A) keep refusing; (B) accept
  the bare form only when EVERY token in the bracket parses as a whole cite_id (the chunker's own grammar,
  `parse_cite`, as ADR-064 did for `[cite: A B]`); (C) accept any bracket (rejected: tags, words, partial or example
  ids would become citations). Decision: B, behind `validator_bare_cites` (default on), in
  `app/validation/validator.py::normalize_bare_cites` via `canonical_answer`, used by `validate()` and by the loop's
  delivered answer, so the page keeps reading only `[cite: ...]` (no web change). The contract is unchanged: every id
  must be in THIS query's retrieved set (a well-formed stranger is `invalid`, tested). Replay stays faithful: a trace
  recorded before this setting existed is replayed with it off (`app/observability/trace.py`). Evidence: replaying
  185 unique stored attempts (every `replay.jsonl`) with the setting off and on: 2 contain the bare form and exactly
  those 2 change, both grounded False -> True (`mi1-001`, golden-20261129T000420Z-adr056-mi-full-off: ids retrieved,
  text matches LFT arts. 47-48); 0 other verdicts change. Live impact notes (5 CPF units x 3, gemma4:26b,
  `evals/e2e/runs/impact-*-adr075-bare-cites.json`): 15/15 delivered (13/15 before), art. 427 Ter 3/3, stored text
  canonical. Mutation check 16/16 with a new mutant (`bare-cites-any-bracket`); tests in
  `tests/validation/test_bare_cites.py`. Not claimed: significance (the impact runs are not repeatable case by case).

- ADR-076 (Accepted 2026-11-29, decided by Claude under the owner's delegation, at the owner's request "descarga ley y
  código mercantil, penal y familiar para México"): Five federal laws are approved from the official index and
  loaded into the live generation, with one more Docling clean-up rule and their names in the citation grammar.
  Context: the corpus held the CPF (substantive criminal law) and the CCF (federal civil and family law), but no
  commercial law and no procedural code. Options: (A) approve from the Cámara de Diputados index (ADR-026) the
  core laws of each field: Código de Comercio (CCOM), Ley General de Sociedades Mercantiles (LGSM), Ley General de
  Títulos y Operaciones de Crédito (LGTOC), Código Nacional de Procedimientos Penales (CNPP) and Código Nacional de
  Procedimientos Civiles y Familiares (CNPCF); (B) also the many special laws (banks, insurance, bankruptcy,
  amparo); (C) state family codes (each state has its own; one state's would answer only that state). Decision: A.
  Family law is substantively in the CCF and the state civil codes already loaded; the CNPCF (2023) is the national
  procedure every state is moving to. Approved with `app.ingestion.discover approve DIP_FED:<key>`; the watcher
  ingested each first version into generation 4 (same embedder, chunker version and thresholds; no existing chunk
  changes). Built with it: (1) `_GLUED_AFTER_DATE` in `app/ingestion/parser.py`: the CCOM's repealed articles come
  out of Docling as one paragraph ("Artículo 340.- (Se deroga). Artículo derogado DOF 27-08-1932 Artículo 341.-
  ..."), 109 times; a heading with ".-" right after a DOF date starts its own line; no other loaded text has that
  form (checked). (2) The five names and abbreviations (CCom, LGSM, LGTOC, CNPP, CNPCF) in `app/corpus/verify.py`,
  so explicit references resolve (ADR-022) and the brief verifier names them (ADR-019); tests in
  `tests/test_verify_federal_codes.py`, including one that the file holds no backspace byte (a shell heredoc put
  ten there while writing it; caught before commit). Parse, articles found / printed: LGSM 273/273, LGTOC
  435/435, CNPP 490/490, CNPCF 1 191/1 191, CCOM 1 499/1 500. Chunks: CCOM 2 148, LGSM 369, LGTOC 601, CNPP 745,
  CNPCF 1 390. Evidence (generation 4): retrieval-only, main `golden-20261129T232004Z-after-federal-codes-main-
  retrieval` recall 0.95, leakage 0, distractor rate 0.12 (unchanged; two cases' contexts changed, gold and gate
  the same); states `...232030Z-...` 1.00 and temporal `...232041Z-...` 1.00 (unchanged); multi-issue
  `...232057Z-...` recall 11/12 -> 10/12, issue recall 16/24 -> 15/24: mi1-007's gold fell to rank 4 behind LGTOC
  arts. 408/412 (arrendamiento financiero, the same subject: a legitimate competitor). Full main run
  `golden-20261129T234013Z-after-federal-codes-main-full` vs `golden-20261129T045942Z-adr054B-main-full-on`: 0 worse,
  0 better, every rate equal. τ re-checked (`tau-20261129T232521Z`): AUC 0.935, at 0.58 covered answered 87.6 %
  (unchanged), absent refused 78.8 % (was 80.3 %: 1 of 66 wordings now passes); 0.58 kept. New suite
  `evals/golden/golden_federal_codes_v1.jsonl` (10 ai-draft cases): retrieval `golden-20261129T234054Z-federal-codes-
  v1-retrieval` recall 8/9, leakage 0; full `golden-20261129T234515Z-federal-codes-v1-full`: 8 of 9 answered,
  citation precision 1.00, gold cited 7/8 (gf1-006 cites CNPCF art. 661 instead of 655), gf1-009 (English
  "promissory note") refused, its gold not retrieved (vocabulary: "pagaré"). FOUND BY READING: gf1-010 (minimum
  capital of a bank, meant as a refusal because the Ley de Instituciones de Crédito is not loaded) was answered,
  grounded and verbatim, from LGTOC `TRANS5-CUARTO`, a 2006 multi-law decree's transitorio about that very capital
  with a 2007 deadline. The case was written wrong (the corpus does hold text on it), and the answer, though
  faithful, applies a spent transitional rule: an applicability risk like ADR-031/054 that the validator cannot see.
  The case is left as written for a lawyer to decide. Consequences: (+) commercial law and both national procedure
  codes are searchable and citable by name; (−) all cases are ai-draft; transitorios of multi-law decrees inside
  the LGTOC rank for unrelated banking questions; the LGSM and CCOM version dates come from their PDF headers
  (2023-10-20, 2025-11-14), not the index dates (2025-12-26, 2026-02-18), and a person must confirm them (ADR-050);
  CCOM art. 1193 stays glued to 1192 ("Se deroga" twice on one line); LGTOC art. 237 appears after 240 under its
  own heading (harmless). Pending: lawyer review of the cases (gf1-010 above); the dates; whether spent
  transitorios should carry a notice; the terms of use (ADR-053).

- ADR-077 (Accepted 2026-11-29 in warning mode, decided by Claude under the owner's delegation): A cited transitorio
  carries a notice that it is a transitional article of a reform decree; nothing is refused or re-ranked.
  Context: ADR-076's gf1-010: the bank-capital question was answered, grounded and verbatim, from LGTOC
  `TRANS5-CUARTO`, a 2006 decree's rule with a 2007 deadline. A transitorio governs entry into force and the passage
  between texts; many are spent, and whether one still applies is a legal reading of dates and later reforms.
  Options: (A) do nothing; (B) a notice on every cited transitorio, like ADR-031 D / ADR-054 D; (C) drop or demote
  transitorios in retrieval (rejected: a decree's own list is the right source for "was art. X repealed?", golden
  gd2-024, ADR-051/052); (D) decide "spent" by code from the deadlines in the text (rejected: dates in a transitorio
  are often relative to entry into force or to other decrees; that is a lawyer's reading, not a parse). Decision: B.
  `app/corpus/regimes.py::transitional` (a `-TRANS<n>` segment of the cite_id, the chunker's own token), checked in
  `_citations`; `applicability = "transitional"`, one notice per citation (regime mismatch first, then federal
  scope, then transitorio), text in both catalogs, Brand.md §9.8. Answers, citations, retrieval and the validator are
  unchanged, so no golden run is needed (invariant 2). Evidence: over the delivered citations of every full golden
  run of 2026-11-28/29 (292), exactly one is a transitorio, gf1-010's; test in `tests/test_regimes.py`.
  Consequences: (+) the lawyer is told to check the one kind of unit most likely to be spent; (−) the notice also
  shows on transitorios that still apply (e.g. a decree that repealed an article); it says "check", never "spent".
  Pending: lawyer review of the wording; whether multi-law decree transitorios about ANOTHER law (gf1-010's is about
  the Ley de Instituciones de Crédito) deserve a stronger notice.

- ADR-078 (Accepted 2026-11-30, decided by Claude under the owner's delegation): The Código de Comercio's art. 1193,
  glued to art. 1192, is separated by one more clean-up rule and enters as a new CCOM version through the inbox; no
  generation flip. Closes ADR-076's "art. 1193 stays glued".
  Context: Docling gives "Artículo 1192.- Se deroga Artículo 1193.- Se deroga" on one line, with no period or date,
  so neither ADR-053's rule nor ADR-076's fires. Options: (A) leave it (art. 1193 is not citable as itself);
  (B) the rule only, for the CCOM's next reform (rejected: an index rebuild re-parses every live law and requires its
  text to hash to the stored checksum, ADR-006/068, so the stored CCOM would block rebuilds); (C) the rule plus the
  ADR-063/067 route: the corrected text as a new version through the watcher's inbox. Decision: C.
  `_GLUED_AFTER_REPEAL` (a heading with ".-" right after "Se deroga" starts its own line) matches that one line in
  all 27 loaded and new texts. Verified before ingesting: the official PDF re-parsed today hashes to the stored
  checksum once that one line break is removed, so the new text differs by exactly one newline. Watcher:
  `CCOM 2025.11.14r175428`, unchanged 2 090, amended 1 (art. 1192), added 1 (art. 1193), 2 149 chunks; the retired
  version keeps its rows (invariant 3) and is rebuilt from its own tree (ADR-068). Fixture tests for this rule and
  ADR-076's (which had none) in `tests/ingestion/test_glued_repeals.py`. Evidence: the 4 eval references to
  `CCOM-ART75` (lineage: unchanged) re-pointed; retrieval-only federal `golden-20261130T015625Z-after-ccom1193-
  federal-retrieval` and main `golden-20261130T015653Z-after-ccom1193-main-retrieval`: every case the same units,
  gate decision and gold rank as before, ignoring version suffixes. τ re-checked (`tau-20261130T015926Z`): identical
  to ADR-076's (AUC 0.935; 87.6 % / 78.8 %), 0.58 kept, `config/retrieval.local.yaml` updated by hand; doctor 59/59.
  CORRECTION to ADR-076: in `golden-20261129T232004Z-after-federal-codes-main-retrieval` case gd2-006 failed with a
  transient Windows socket error on the embedding call (empty hits), not a retrieval result; its gold is never
  retrieved in any run, so recall and every rate stand, and the full run of ADR-076 retrieved it normally.
  Fixed with it: `evals.run` now lists `errored_cases` in the report, prints them after the rates and exits 3
  (`evals.run::errored`, test in `tests/evals/test_errored_cases.py`), so an errored case can no longer pass as a
  miss unnoticed.

- ADR-079 (Proposed 2026-11-30, by Claude under the owner's delegation; not built on purpose): An English legal term
  of art that the embedder maps to the wrong concept is bridged by a closed bilingual glossary that only ADDS a
  lexical search, never by rewriting the query.
  Context: ADR-076's gf1-009, "What must a promissory note contain under Mexican law?", is refused: LGTOC art. 170
  ("El pagaré debe contener") is not retrieved. Measured (bge-m3, cosine to the stored vectors): art. 170 scores 0.503
  for that question, 0.613 for the same question with "pagaré" in it, 0.679 in Spanish; above it rank CPEUM
  `TRANS82-OCTAVO` (public debt, 0.607) and LGTOC art. 210 (corporate bonds, "obligaciones", 0.538): the embedder
  reads "note" as a debt instrument. A vocabulary failure (eval-runner), not chunking or ranking. Options: (A) leave
  it; (B) a closed glossary of English -> Spanish terms of art (promissory note -> pagaré, bill of exchange -> letra de
  cambio, ...) whose Spanish term runs as one more lexical search that only fills remaining slots (ADR-009, rag.md:
  translation on the lexical arm only), never touching the predicate; (C) model translation of the query (a model
  call per question, and the same ADR-009 limits); (D) embedder adaptation (ADR-046, measured and rejected).
  Recommendation: B, but NOT built now: the only evidence is one ai-draft case, the cross-lingual categories hold 1-3
  cases per suite, so no measurement could tell a gain from noise, and building a lookup to rescue the case that
  exposed it is the overfitting ADR-033 refused for gd2-024. Pending: lawyer-written cross-lingual cases (>= 10, with
  terms of art) to measure A against B; the glossary itself written or reviewed by a lawyer.

- ADR-080 (Proposed 2026-11-30, by Claude at the owner's question "¿qué tan viable es tener un modelo propietario?"):
  A proprietary model, if any, is an open-weights model adapted on lawyer-reviewed public-law data, starting with a
  small specialist (a fidelity checker), never a model trained from scratch and never on client documents.
  Context: the owner asked whether the product should have its own model. Evidence already in the log: adapting the
  embedder on 2 903 synthetic questions learned those questions and won nothing on the golden suites (ADR-046);
  three rerankers lost to the dense baseline (ADR-014, 037, 047); the drafting model is swappable behind aliases
  (ADR-003) because the system verifies the model (invariant 6), so a tuned model removes no check and could only
  lower false refusals and regenerations (today 1/20 and 0.04 on the main suite, ADR-042). Options: (A) no own
  model; (B) train from scratch (rejected: cost in the millions and no advantage, the validator is what carries
  quality); (C) LoRA of the drafting model (Qwen3 4B fits the RTX 5060; gemma4 26B needs a rented GPU for hours,
  estimated hundreds of USD, not quoted) on answers the validator accepted AND a lawyer approved; (D) small
  specialists first: the fidelity checker of ADR-034/060 (the risk the validator cannot see: right citation,
  wrong paraphrase), then applicability. Recommendation: data first (200-300 lawyer-written or graded cases, which
  also serve ADR-032/035 whether or not anything is trained), then D, then C, each measured against its base with
  the golden suites and kept only if no category gets worse. Rules if built: training data only from public law and
  cases written for the purpose, with consent; never a firm's documents or conversations (a model trained on firm A's
  file can repeat it to firm B, which no RLS policy can stop: it would break ADR-001/002's perimeter); weights pinned
  like any model (ADR-014); licence terms (Qwen Apache-2.0, Gemma's terms) reviewed by a person before calling it
  proprietary. Consequences: (+) the defensible assets stay the versioned corpus with its watcher, the validator and
  the lawyer-graded data, and a tuned model adds to them; (−) nothing is trainable until lawyer time is spent; a tuned
  drafting model is a model change (golden run, invariant 2). Pending: the owner's choice; lawyer authors and graders;
  a cost quote for a rented GPU session if C is reached.

- ADR-081 (Accepted 2026-11-30 for (1), decided by Claude under the owner's instruction to strengthen the app's core
  advantage over the market; (2)-(4) Proposed): The core advantage is verification done by code and SHOWN: every
  stored answer carries a verification receipt that anyone in the firm can open later, re-checked against the corpus
  at the moment it is opened.
  Context: the market sells verification as a claim. Stanford's study of the leading legal research tools (Magesh et
  al., "Hallucination-Free?", 2024, later in the Journal of Empirical Legal Studies) measured Lexis+ AI and
  Westlaw's AI tools hallucinating in 17-33 % of queries, counting a real citation that does not support its claim as
  a hallucination, while vendors advertised "hallucination-free" linked citations without published evidence. A
  search of the Mexican market (2026-11-30) found no comparable product with Mexican federal and state law,
  per-unit reform tracking and published verification. This project's differentiators are, in order of how hard they
  are to copy: (a) verification by code (citation in the retrieved set, verbatim quotation, coverage, decree lists,
  system-written refusal; invariant 6); (b) the versioned corpus with its reform watcher, lineage and "law as of a
  date" (ADR-017/050); (c) the hard jurisdiction pre-filter for Mexican states and municipalities; (d) local,
  private deployment with RLS (ADR-014, ADR-001/002). The lawyer sees only a "✓ N citas comprobadas" strip, so (a)
  and (b) are invisible at the moment they matter: when an answer is reused days later, possibly after a reform.
  Options: (1) a per-answer receipt: what was checked when it answered, what code re-checks NOW, the status today of
  each cited unit, and what code does NOT verify, said every time; (2) a public, reproducible benchmark of the
  contract in the Stanford style on lawyer-written cases (needs ADR-035's lawyers); (3) the fidelity checker of
  ADR-034/060, which closes the exact gap the Stanford study counts (needs a model download and lawyer labels);
  (4) answers re-verified automatically after a reform, beyond today's alerts (needs (1) first). Decision: build (1)
  now; (2)-(4) stay Proposed in that order of value, each blocked on lawyer time or a download.
  Built: `app/chat/receipt.py`, `GET /conversations/{id}/receipts/{request_id}` (read under the conversation's RLS:
  author or matter member; another firm, a colleague outside the matter and an unknown request are 404). Recorded:
  attempts, regenerations, fragments retrieved, final verdict and resolved model, from the audit row of that request.
  Re-checked now: every cited unit still resolves (cite_ids are immutable, invariant 3), and every quotation of at
  least `validator_quote_min_words` words appears verbatim (folded) in the WHOLE article or transitorio
  (`doc_nodes.full_text`) of a unit cited in its own sentence. The article contains the fragment the validator
  checked, so a delivered answer cannot fail by construction; a failure would mean the stored text changed and is
  shown, never hidden. Status today: version, validity and, when not current, the lineage's change and successor
  (`successions`). Not verified, always listed: faithfulness of paraphrase, applicability, completeness. Page:
  "Cómo se verificó esta respuesta" under every stored answer (Conversar, Investigación, Argumentar), "Copiar
  constancia", Brand.md §11.3. No migration, no model call, no change to answers, retrieval or the validator (no
  golden run, invariant 2). Evidence: on every stored assistant message (21: 19 answered, 2 refused) 54/54
  citations resolve and 9/9 quotations re-verify; on the 78 distinct answers of every full golden run, 38/38
  quotations re-verify against their articles; tests `tests/test_receipt.py` (the quote rule including a quotation
  whose text exists only in a source NOT cited in its sentence, RLS, a unit reformed after the answer showing
  "amended" and its successor) and `web/tests/receipt.test.ts`. Consequences: (+) the advantage is visible and
  checkable by the lawyer, and the receipt states its own limits, which is what a "hallucination-free" claim does
  not; (−) the receipt proves provenance and currency, not that the answer is right (said in it); it reads the audit
  row, so its "recorded" half follows the firm's audit retention (ADR-013); it is a page action, not yet part of a
  printed or exported dossier. Pending: (2) lawyer-written benchmark cases; (3) ADR-034's download and ADR-035's
  labels; (4) design; the receipt in the PDF/print of a dossier.
  2026-11-30, the print (decided by Claude under the owner's delegation): Investigación's "Exportar PDF" loads each
  answered file's receipt before printing and prints it at the end of the file (`ReceiptPrint`, Brand.md §8.5); a
  receipt that fails to load prints "not available", never nothing. Browser checks (e2e/browser.mjs): the receipt
  panel under a stored answer (an amended source shown as a notice naming the text in force; axe clean with the
  panel open, which first found a disallowed `role="note"` on a list item and skipped heading levels, both fixed),
  and the export (receipts fetched, one print, receipt visible in print media, the screen button hidden); 148/148.

- ADR-082 (Accepted 2026-11-30, at the owner's request "divide la sección de noticias en México y USA"; sources and
  rules decided by Claude under the owner's delegation): The news feed is split by country, each with its own size,
  and gains three United States sources read under ADR-027's rules. Amends ADR-027 (sources, feed size) and ADR-017 (a)
  (the network list grows by three hosts).
  Context: every news source was Mexican except the reform watcher's own items, which already included reforms of the
  loaded US laws (California, Texas, Florida, Arizona) mixed with Mexican news. Options: (A) a country filter on the
  page only (the US side would be nearly empty: no US source); (B) a country on every item, separate feeds, and US
  sources chosen like ADR-027's (official first, press with legal terms, the source's own words); (C) also US court
  listings (no feed found that code may read). Decision: B. (1) `news_items.country` (migration 0023, closed list MX /
  US; existing rows default MX and the next run rewrites them) and a `rule` kind; a source has a country, and a
  reform takes the country of its law's jurisdiction. (2) Sources, each checked live on 2026-11-30 (robots.txt,
  https, RSS parsed by the real reader): the Federal Register's rules and proposed rules of the Department of Labor
  and the EEOC (official, weight 2.5, the employment law the US corpus holds; the unfiltered agency feeds were mostly
  paperwork notices), SCOTUSblog (legal press, 1.5), Courthouse News Service (general legal press, 1.0, legal terms
  required). Left out the same day: the Department of Labor newsroom (403), the NLRB (robots.txt did not answer), the
  EEOC and uscourts.gov feeds (empty), California DIR (404). (3) An English term catalog (`TERMS_US`, same weights and
  cap) scores US items. (4) `news_feed_size` (30) is per country, so neither country crowds out the other; dedupe and
  the per-source cap are unchanged. (5) `GET /news?country=MX|US` (both without it, each item says its country); the
  page has a "País" selector (México by default, `?pais=us` in the link) and shows only that country's items and
  sources; English titles and excerpts are marked `lang="en"` (Brand.md §9.8). No model is involved (ADR-027).
  Evidence: tests in `tests/test_news.py` (US items filed and scored with English terms, a non-legal general-press item
  dropped, a reform of a US law is US news, one country never crowds out the other, the API filter and its sources,
  a 422 for another country) with fixtures in `tests/fixtures/news/`; browser checks (selector, the US feed alone,
  `lang="en"`, the link, axe in both themes, which first caught a muted count failing contrast): 155/155. Live run:
  Mexico 30 items, United States 21 (Federal Register 10, SCOTUSblog 10, the Arizona labor reform 1); Courthouse News
  0 of 10 that day, all international news, filtered as designed. Consequences: (+) a US lawyer sees US news only,
  and Mexican lawyers keep a feed of 30; (−) three more hosts read daily, also by the canary (ADR-029); press terms of
  use are the firm's to review (ADR-027); a US item in English is shown in English. Pending: a person reviews the terms
  of use of the three new sources; US court sources if a readable official feed appears; state sources for CA, TX,
  FL, AZ one at a time.

- ADR-083 (Accepted 2026-11-30, at the owner's request to share the app with other devices on his network "with the
  same method as Library-RAG"; the gateway design decided by Claude under the owner's delegation): LAN mode, off by
  default: one gateway on the home network, for paired devices, in front of a web server and an API that stay on
  loopback. Amends ADR-014's "nothing listens outside 127.0.0.1" while LAN mode is on.
  Context: Library-RAG's ADR-035 lets phones use its web UI: off by default; only loopback and private addresses
  answered; the Host header checked (DNS rebinding); a device gets in only through a one-time pairing link shown on the
  PC (128-bit code, minutes), which yields a token in an HttpOnly, SameSite=Strict cookie, stored as SHA-256 only;
  devices listed and revocable; cross-site POSTs refused; a QR code in the terminal. Library-RAG has one Python
  server that sees each socket's address. Here the page is Next.js in front of FastAPI, and Next reports the client
  through `X-Forwarded-For`, which a device on the network could set to 127.0.0.1 and skip pairing. Options: (A) the
  same rules inside Next's proxy (spoofable client address, as above); (B) bind `next start` to 0.0.0.0 and rely on
  the login alone (rejected: a privileged-data product would answer every device on the network); (C) a separate
  gateway that decides from the socket's address and forwards to the web server on loopback. Decision: C, with
  Library-RAG's rules. `app/lan/access.py` (pure rules + the device store: codes and devices as SHA-256 digests in one
  JSON file the operator's command and the gateway share), `app/lan/gateway.py` (Starlette + httpx, uvicorn without
  proxy headers; every request and response streamed, so answers (server-sent events) and 25 MB uploads pass; hop-by-hop
  headers dropped; the real client address replaces any X-Forwarded-For; the device cookie removed before forwarding;
  the original Host kept so the web server builds links for the LAN address; the web server's address must be
  loopback or the gateway refuses to start), `python -m app.lan serve|pair|devices|revoke` (QR with `segno`, pure
  Python, BSD, checked: no network code), `dev-up.ps1 -Lan [-LanPort 3180]` (starts it after the web server, prints a
  pairing QR; `-Stop` closes it; `-Status` lists it). Settings `lan_port`, `lan_web_url`, `lan_pairing_minutes` (10),
  `lan_device_days` (30), `lan_devices_path`. Unlike Library-RAG, which has no accounts, a paired device still signs in:
  pairing opens the door to the login page only. The API, Postgres, Redis and Ollama keep their loopback-only check.
  Evidence: 12 tests in `tests/test_lan.py` (who gets through; a phone claiming 127.0.0.1 by header refused; pairing
  once; only digests on disk; revocation at once across processes; expiry; Host, cookie, client address and the
  client's own Accept-Encoding forwarded as they should be; server-sent events streamed; a cross-site POST refused; the
  web server must be loopback; its absence said). Live on this PC through its LAN address (192.168.100.12:3180): an
  unpaired request, a spoofed X-Forwarded-For and a foreign Host refused (403); pairing redeemed once (303 to /login);
  the login page byte-identical to direct access; signing in with an account, `/api/v1/me` and the pages answered;
  revocation ended access at once; the API's port 8000 unreachable from the network. Found live and fixed: printing the
  QR crashed when the output was piped in cp1252 (now UTF-8); httpx added its own `Accept-Encoding`, so the web server
  compressed responses the client had not asked for (now only the client's headers are forwarded; a test fails without
  the fix). Consequences: (+) the app on a phone or tablet at home, with nothing moved off the PC and two locks
  (pairing, then the account); (−) plain HTTP on the network, acceptable on the owner's private network and not on a
  shared one (docs/LOCAL_DEMO.md says so); Windows may ask once to allow Python on private networks; one more process.
  Pending: HTTPS on the LAN (a local certificate) if the app is used beyond a private network; a page on the PC that
  lists and revokes devices (today the command does it).

### A matter's documents, tied to the law (ADR-084 to ADR-086, 2026-11-30, at the owner's request)
The owner asked whether cases and dossiers let a lawyer keep and search information and tie it to the law ("el
contrato de trabajo, la carta de despido, etc. en casos laborales"), and then: "haz la b junto con la a y c ... puede
aplicar también a familiar, penal o cualquiera". What existed: matters (ADR-018) holding conversations, notes, saved
law units and the firm's documents (ADR-025: read, chunked, embedded, searched with the law inside the matter's
conversations and cited by clause); what was missing: document types beyond five general ones, a link the lawyer
states between a document and the law, and a search that is not a question to the model. Built as one change:
migration 0024, `app/api/matter_work.py`, `web/src/components/tools/MatterWork.tsx`, Brand.md §9.14.

- ADR-084 (Accepted 2026-11-30, decided by Claude under the owner's delegation): A firm's document has a type from a
  closed catalog that covers every area of practice. Options: (A) keep the five general types; (B) free-text types
  (rejected: a type is a filter and a label, and free text in a closed field breaks both); (C) a closed catalog grouped
  by area. Decision: C, 20 types: general (contrato, convenio, escrito, resolución, carta, dictamen, poder, escritura,
  comprobante), labour (carta de despido, recibo de nómina, finiquito, renuncia, acta administrativa), family and civil
  status (acta del Registro Civil; divorce, custody and support agreements are `convenio`), criminal (denuncia o
  querella), commercial (título de crédito, estado de cuenta), and `norma`, `otro`. The API's `Kind`, the CHECK of
  migration 0024, the gateway's allow-list and the page's list hold the same values (a test compares the API with the
  migration and the page). Only `norma` changes how a document is read (statute grammar, ADR-025 (5)); every other type
  is a label: no chunk, embedding, prompt or retrieval change. Existing documents keep their type. Pending: a lawyer's
  review of the catalog (missing types are added the same way).
- ADR-085 (Accepted 2026-11-30, decided by Claude under the owner's delegation): A member ties a unit of one of the
  matter's documents to a unit of the law, with a note; the link is the lawyer's statement, never the model's.
  Options: (A) keep the relation only inside answers that cite both (it cannot be fixed, listed or reused);
  (B) explicit links; (C) links proposed by the model (rejected for now: a proposed link is a legal judgement, i.e. an
  applicability claim the validator cannot check, ADR-031/060). Decision: B. `matter_links` (tenant-private + the
  RESTRICTIVE `matter_child` template: as visible as its matter; cascades with it; in the isolation registry, the
  isolation seed and the erase order); it holds ids and the note, never texts. `POST /matters/{id}/links` accepts only a
  unit of a document OF THAT MATTER (a lawyer in two matters cannot tie client A's contract into matter B, ADR-025 (4))
  and a public law unit (not navigation; a `CF-` id is refused); the same pair again rewrites its note (the app role
  holds UPDATE on `note` only); `DELETE` by any member, like saved sources; deleting a document deletes its links. The
  matter detail lists links with both names and, from the reform lineage, whether the law side was amended, repealed or
  removed and where it leads; a reform of a linked unit raises a reform alert (`where = "matter_link"`, ADR-017 e). The
  key-points sheet (ADR-028) reads the links as material ("Vínculos del abogado...") and both units as sources it may
  cite (the material of a matter without links is unchanged byte for byte). Page: "Vínculos con la ley" (Brand.md
  §9.14): the form picks a document, its clause or paragraph, a law, the article (the navigator's own `find`/`node`) and
  the article or fracción. Works in any area: nothing in it is labour-specific. Pending: model-proposed links as an
  advisory role (ADR-060), only with measured agreement with lawyers; a link from a document to another document.
- ADR-086 (Accepted 2026-11-30, decided by Claude under the owner's delegation): A matter is searched by words, without
  the model, across its documents, notes, links, kept law and conversations. Options: (A) only by asking in a
  conversation (a model call, the τ gate, and no way to find a phrase); (B) semantic search with the embedder (scores
  need a threshold of their own, and exact phrases are what a lawyer looks for here); (C) Postgres full text with the
  corpus's own `legal_es` / `legal_en` configurations (accents and case folded, both languages, quoted phrases).
  Decision: C. `GET /matters/{id}/search?q=` (2-200 characters) reads, under the caller's RLS with the user anchor:
  the matter's document units (their stored `fts`), the law it saved or linked, its notes, link notes, and the
  questions and DELIVERED answers of its conversations (never a refused attempt). Ranked by `ts_rank_cd`, at most
  `matter_search_max_hits` (50), with `ts_headline` snippets whose matches are wrapped in two control characters the
  page turns into `<mark>` and renders as text (no HTML from the database ever reaches the page). Another matter's
  documents are never searched (tested). Page: "Buscar en el asunto" (Brand.md §9.14). Not built: search across all
  of a firm's matters (a different scope, to be decided on its own).
  Evidence for the three: 7 tests in `tests/test_matter_work.py` (the catalog equal in API, migration and page; a
  dismissal letter uploaded with its type and an unknown type refused; a clause linked, listed with both names, its note
  rewritten, removed with its file; only this matter's document and a real public law unit linkable, a colleague
  outside the matter and another firm get 404 for read, write and delete; a reform of the linked unit raises a
  `matter_link` alert and marks the link; the key-points sheet's material and sources include the link; the search
  finds documents, notes, links and conversations, marks matches, never finds another matter's document, is 404 for a
  colleague and refuses a one-character query); isolation tests 68/68 with the new table; browser checks 162/162 (the
  links, the search with its marks and no control character on the page, the grouped types; axe on the matter page
  with results and on both pages in both themes).

- ADR-087 (Accepted 2026-11-30, decided by Claude under the owner's delegation): Divisions and articles that Docling
  glued on one line are split by three more clean-up rules, and the three state codes that had them enter as new
  versions through the inbox. Closes ADR-067's "CAPITULO XVI ... Art. 635" item.
  Context: in the stored Nuevo León Civil Code a chapter and its first article share a line ("CAPITULO XVI DEL ESTADO
  DE INTERDICCION Art. 635.- ..."), a title and a chapter follow an article's last sentence ("... lo eran. TITULO
  DECIMO ... CAPITULO I DE LA EMANCIPACION Art. 641.- ...") and an article follows the previous one's reform notes
  ("Art. 642.- (DEROGADO, ...) (REFORMADO, ...) Art. 643.- ..."); arts. 635, 641 and 643 were not units of their own,
  and art. 640 carried the next title. Options: (A) leave it; (B) the rules for future parses only; (C) the rules plus
  the ADR-063/067/078 route (corrected text as a new version; a cite_id's text never changes). Decision: C.
  `split_glued_divisions` in `app/ingestion/parser.py`: (1) an UPPER-CASE division with its numeral (LIBRO, TÍTULO,
  CAPÍTULO, SECCIÓN + Roman or ordinal word) after a sentence end starts its own line; (2) on a division's line, a
  later division or an article heading with ".-" starts its own line; (3) on a line that opens with an article
  heading, a later heading right after ")" starts its own line (a line that opens with a note keeps it, ADR-053).
  Mixed-case prose and cross-references (no ".-") are untouched. Measured on all 31 loaded and source texts: only
  Nuevo León (48 lines), Baja California (3: "... OBLIGACIONES. CAPITULO I DEL PAGO", "TÍTULO DÉCIMO ... CAPÍTULO
  ÚNICO" twice) and Jalisco (2: "de edad. TÍTULO SEPTIMO", "TÍTULO SEXTO CAPÍTULO I ...") change, every change a correct
  split; each corrected text equals its stored text ignoring whitespace. Their stored versions came from text files,
  so index rebuilds were never blocked (ADR-068), but the live data needed the fix. Watcher: `CC_NL 2026.01.16r093615`
  (unchanged 3 108, amended 15, added 34: arts. 635, 641, 643, 1476-1488 and others now citable as themselves; removed
  2: a loose reform-note paragraph and the art. 2372 paragraph, whose text now sits under Título Sexto instead of
  Quinto; art. 2372 itself stays a paragraph because its note, "SE SUSPENDE LA VIGENCIA", is not one the grammar
  strips), `CC_BC 2026.11.30` (unchanged 3 128, amended 1, 35 breadcrumbs corrected), `CC_JAL 2026.11.30` (unchanged
  3 368, amended 1, 53 breadcrumbs corrected). Baja California and Jalisco print no reform date, so their new
  versions have none (the label is the load date, as ADR-067). 13 eval ids re-pointed where the lineage says
  unchanged. Evidence: retrieval-only `golden-20261130T174139Z-after-adr087-main-retrieval`, `...174204Z-...-states-`,
  `...174215Z-...-temporal-`, `...174233Z-...-multi-retrieval` vs the previous runs, ignoring version suffixes: states,
  temporal and multi-issue identical case by case; main identical except gd2-012 (Nuevo León), gold still rank 1, one
  other NL unit in its context; τ re-checked (`tau-20261130T174509Z`, unchanged, 0.58 kept); doctor 60/60; 4 tests in
  `tests/ingestion/test_glued_divisions.py` (the real lines, the units and breadcrumbs they produce, and what must stay
  untouched). Pending: a note-prefix catalogue for "SE SUSPENDE LA VIGENCIA" (art. 2372) measured on its own.

- ADR-088 (Accepted 2026-11-30, decided by Claude under the owner's delegation): LAN devices are managed from the
  web by the firm administrator, at this PC only. Closes ADR-083's "a page on the PC". Options: (A) keep the command
  only; (B) a page any administrator can use from any device (rejected: a phone on the network could pair more
  devices, which Library-RAG forbids by serving pairing to loopback only); (C) a page that works only at the PC.
  Decision: C. The web server listens on loopback, so a request reaching it either came from this PC or through the
  LAN gateway; the gateway now marks everything it forwards (`x-legalai-gateway: 1`, a client's own value dropped),
  and the web's API route tells the API `x-legalai-origin: pc | lan` on its own request (the browser's headers are
  never forwarded). `app/api/lan.py`: `GET /lan/devices` (gateway on or off, its address, the devices),
  `POST /lan/pair` (a one-time code as link and QR SVG from `segno`; refused while the gateway is off), `DELETE
  /lan/devices/{id}`; firm administrator AND `pc` required, otherwise 403 `lan_pc_only` (a missing or odd value is
  refused). Same device store as the gateway and the command (SHA-256 digests). Page `/dispositivos` (Brand.md §9.15),
  linked from "Ajustes" › "Administración del despacho". Evidence: `tests/test_lan_api.py` (member refused; admin
  without, with `lan` or with a malformed origin refused; pairing refused while off; code works once; removal ends
  access; a phone cannot pair) and `tests/test_lan.py` (the gateway's mark replaces a client's); browser checks.
- ADR-089 (Accepted 2026-11-30, decided by Claude under the owner's delegation): The firm administrator's users page.
  Closes ADR-074's "the web page for it". `/usuarios` (Brand.md §9.16) over the existing API (`GET/POST /firm/users`,
  `.../disable|enable|reset-password`, administrator only, under the firm's RLS): seats of the plan, users with role
  and status, add a member, disable / enable, new password. A password is shown once on the page to hand over in
  person (no mail provider yet); the administrator's own row offers no action (one administrator per firm, ADR-072;
  replacing it stays the operator's command). Errors are catalog keys (`seats_exhausted`, `email_taken`, ...). The
  gateway allow-list gained these routes only. Evidence: the 14 API tests of ADR-071-074; browser checks (seats,
  roles, members only disableable, the one-time password, axe light and dark).
- ADR-090 (Accepted 2026-11-30, decided by Claude under the owner's delegation): One search over every matter the user
  can see. Closes ADR-086's "search across all of a firm's matters". Options for the scope: (A) every matter of the
  firm (rejected: a matter is private to its members, ADR-018); (B) the matters RLS shows the user (creator or member);
  (C) also the firm's documents without a matter (left out: not matter work, and the conversations search them).
  Decision: B. `search_matter(conn, None, ...)` replaces "this matter" by `IN (SELECT id FROM matters)`, read under the
  same anchor, so RLS alone decides; every hit carries its matter and, across matters, its title.
  `GET /matters-search/search?q=` (outside `/matters/{id}` so it never meets that route's UUID path). Page: "Buscar en
  todos mis asuntos" on the Asuntos list. Evidence: a test with two of Ana's matters, a colleague's own matter and
  another firm: Ana finds only hers (with their names), the colleague only his, the other firm nothing.

- ADR-091 (Accepted 2026-11-30, at the owner's request to check that conversations, dossiers and research keep the
  conversation's context between turns; decided by Claude under the owner's delegation): Investigación builds on its
  earlier turns like Conversar and Argumentar; and a newest turn longer than the history limit is clipped, never
  dropped with all the history.
  Context: ADR-016 (c) gives each follow-up the last `conversation_history_turns` exchanges in the USER turn (clipped
  to `conversation_history_chars`, never in the system prompt) and carries the ids already cited, after the current
  hits. The code skipped both for Investigación ("a dossier answers its own question"), a choice never recorded in an
  ADR. Measured live (gemma4:26b, real corpus, temporary conversations deleted afterwards): Conversar, 3 turns ("¿Y en
  qué plazo debe entregarle el aviso por escrito?", "¿Qué pasa si no lo entrega?") answered from LFT art. 47 carried
  from turn 1; Argumentar, 2 rounds, round 2 ("¿Y si el patrón dice que sí lo entregó...?") answered from art. 47's
  presumption; Investigación, "¿Y qué pasa si no entrega el aviso?" after a dossier on the grounds of rescission was
  answered from procedural notification rules of other laws (LFT 744 Bis, CNPCF 283, CCom 1253), the dismissal lost.
  Options: (A) keep it and say on the page that each question stands alone; (B) the same history and carry as the
  other workspaces; each question stays its own dossier on the page and in the PDF. Decision: B (`_request_for`).
  The first question of a conversation still reaches the model byte for byte as written, so the golden suites (first
  questions only) are unchanged by construction: no golden run. Also fixed (found by reading `user_turn`): when the
  newest turn alone was longer than the 6 000-character limit, the loop stopped before keeping anything and the
  follow-up lost ALL history; now that turn is clipped (stored answers today: max 3 269 characters, so it had not
  happened yet). Live after the change: "¿Qué establece el artículo 47 ... sobre el aviso de rescisión?" then "¿Y qué
  pasa si el patrón no lo entrega?" answered from art. 47 ("La falta de aviso ... presumirá la separación no
  justificada"). Seen on the way, not caused by this change and left as is: the dossier's first attempt on the
  grounds-of-rescission question cites 8 ids not offered and its regeneration passed once and failed three times
  after a restart (the runtime is not deterministic across its prompt cache, as ADR-070 saw); a system refusal, never
  a wrong answer. Evidence: `test_a_research_follow_up_builds_on_the_questions_before_it` (history in the user turn,
  never in the system prompt, sources carried) and the clip case in
  `test_the_user_turn_keeps_the_newest_history_within_its_limits` (fails without the fix). Retrieval still searches
  each follow-up as written (ADR-009), and the τ gate reads only the current question's hits: an elliptical follow-up
  whose own words find nothing is refused, by design (invariant 4). Pending: golden cases of follow-ups (a category
  `follow_up`, lawyer-reviewed) to measure that last risk.

- ADR-041 closed for this machine 2026-11-30: `OLLAMA_MAX_LOADED_MODELS=3` is set as a user variable, so Ollama keeps
  both models loaded however it starts (tray or launcher); the launcher keeps warning on a machine without it.

- ADR-092 (Accepted 2026-11-30, decided by Claude under the owner's delegation, at the owner's request "agregaremos
  leyes y códigos de las ramas Procesal, Inmigración, Fiscal o Tributario, Electoral y evalúa la aplicación"):
  Thirteen federal laws of four new branches are approved from the official index and loaded into the live
  generation; the grammar reads two more heading and citation forms; the probe and golden sets follow the corpus.
  Context: the corpus held no amparo, administrative procedure, immigration, tax or electoral law, and the probe set
  v1 used three of those subjects (amparo, visas, ISR) as ABSENT topics. Options: (A) the core federal law of each
  branch, from the Cámara de Diputados index as in ADR-076; (B) also secondary laws and regulations (Ley Aduanera,
  Ley del Seguro Social, Reglamentos); (C) state tax and electoral laws (one state's would serve only that state).
  Decision: A. Procedural: Ley de Amparo (LAMP), Ley Federal de Procedimiento Contencioso Administrativo (LFPCA), Ley
  Federal de Procedimiento Administrativo (LFPA) (the civil and criminal national codes came with ADR-076).
  Immigration: Ley de Migración (LMIGRA), Ley sobre Refugiados, Protección Complementaria y Asilo Político (LRPCAP),
  Ley de Nacionalidad (LNAC). Tax: Código Fiscal de la Federación (CFF), Ley del Impuesto sobre la Renta (LISR), Ley
  del Impuesto al Valor Agregado (LIVA). Electoral: Ley General de Instituciones y Procedimientos Electorales (LGIPE),
  Ley General del Sistema de Medios de Impugnación en Materia Electoral (LGSMIME), Ley General de Partidos Políticos
  (LGPP), Ley General en Materia de Delitos Electorales (LGMDE). Same embedder, chunker version and thresholds
  (invariant 5); no existing chunk changes. Built with it: (1) `discover approve --code`: the index keys "53" and
  "LGMDE_200521" would give the codes L53 and LGMDE200521; the operator names LNAC and LGMDE (same rule as a derived
  code, `[A-Z][A-Z0-9]{1,15}`, clash checks unchanged). (2) `LEGAL_DOMAINS` gains `electoral` and `immigration`.
  (3) The MX grammar accepts a bare "Artículo N" alone on its line: the LGSMIME prints its headings that way and
  parsed to ZERO articles (now 112/112). Every other loaded and new text parses node for node identically (27
  texts compared; Jalisco's 10 such lines sit inside transitorios, where the rule does not apply). (4) The citation
  grammar (brief verifier and explicit-reference resolver, ADR-019/022) names the 13 laws with their usual
  abbreviations, reads "2o.-A" (the LIVA's own form, read as art. 2 before) and no longer ends a sentence at an
  ordinal's period ("artículo 1o. de la Ley Federal del Trabajo" lost its law: pre-existing). Parse, articles
  found / printed: every law complete, no numbering gap (LAMP 271, LFPCA 79, LFPA 96, LMIGRA 162, LRPCAP 76, LNAC 37,
  CFF 263, LISR 215, LIVA 43, LGIPE 535, LGSMIME 112, LGPP 97, LGMDE 26 distinct article numbers). Chunks: LAMP 536,
  LFPCA 336, LFPA 165, LMIGRA 321, LRPCAP 129, LNAC 65, CFF 1 588, LISR 1 054, LIVA 443, LGIPE 1 263, LGSMIME 251,
  LGPP 319, LGMDE 133 (6 603 in all).
  Evaluation. New suite `evals/golden/golden_branches_v1.jsonl` (21 ai-draft cases: 4-5 per branch with
  same-branch distractors, 2 exact identifiers, 2 cross-lingual, 2 refusals). Retrieval-only
  (`golden-20261201T004241Z-adr092-branches-retrieval-2oA`): recall 16/19 [60-97 %], leakage 0, both refusals refused
  by the gate; misses: gb1-002 (amparo indirecto: art. 107's caput is one line, "El amparo indirecto procede:",
  the fracciones that answer carry no lead-in, the pending caput glue of rag.md), gb1-009 (cross-lingual
  "refugee", vocabulary), gb1-016 (the 4-day electoral deadline, LGSMIME art. 8, out-ranked by other procedural
  deadlines: ranking). Full run (`golden-20261201T005918Z-adr092-branches-full`, gemma4:26b): 18 of 19 answered (false refusal 1/19, gb1-002, model declined), refusals 2/2, citation precision 67/67 [95-100 %], gold cited 16/18, regenerations 1/21, leakage 0. FOUND BY READING: gb1-009 and gb1-016 are grounded but partial: the refugee answer uses the Ley de Migración's definition and the exclusions (LRPCAP art. 27), not art. 13; the electoral one gives the special 4-day deadline of the juicio de inconformidad (art. 55), not the general rule of art. 8. Faithful to their sources, incomplete for a lawyer: the validator cannot see completeness. Regression, retrieval-only, case by case ignoring version suffixes
  against the previous runs: states, temporal, multi-issue and federal suites keep every gold rank and gate
  decision (mi1-007's gold now at rank 3, was missed); main suite: gd2-013 and gd2-017 gain units of the new laws
  in their context (gd2-017, suspension in amparo, gold CPEUM 107 rank 1 -> 3 behind Ley de Amparo articles that
  answer the same question), and gd2-018 now passes the gate. FOUND BY THE RUN: gd2-018 ("tasa del ISR para
  personas morales") and three probe topics were written as absent while the LISR, the Ley de Amparo and the Ley
  de Migración were not loaded; they are stale, not system errors. gd2-018 re-pointed to LISR art. 9 (answer),
  gd2-017's criterion "the Ley de Amparo is not loaded" dropped; probe set v2 (`evals/probes/tau_probes_v2.json`)
  moves the three topics to covered with their gold and adds three absent ones (customs, telecommunications,
  fisheries). Full main run (`golden-20261201T013119Z-after-adr092-main-full` vs `golden-20261129T234013Z-after-federal-codes-main-full`): 0 cases worse; gd2-017 still answered, now citing CPEUM 107 fracc. X with Ley de Amparo arts. 148, 162, 168, 190; gd2-018 answered from LISR art. 9; false refusal 1/21 (gd2-013, as before), refusal accuracy 4/4, citation precision 1.00, leakage 0. τ: on v1's 57 wordings whose topics are still absent, refused at 0.58 77.2 %
  -> 75.4 % (one wording; `tau-20261130T174509Z` vs `tau-20261201T004735Z`), covered answered 87.7 % unchanged; v2
  (`tau-20261201T004519Z`, 90 covered / 66 absent): AUC 0.914, at 0.58 87.8 % covered answered / 71.2 % absent
  refused, candidate 0.62. 0.58 kept (record updated by hand); doctor 60/60. The absent v2 wordings that pass are
  mostly the new telecommunications topic, scored against CPF transitorios of a 2014 multi-law telecom decree, and
  two near the new laws (customs -> Ley de Amparo art. 129 fracc. X, which names customs; social security dues ->
  LISR art. 93): the gate is a first filter (ADR-036), the validator still has to ground the answer.
  Consequences: (+) four branches searchable and citable by name; (−) all cases ai-draft; the LISR loaded is the
  compilation "Última Reforma DOF 01-04-2024" while the index marks a reform of 13/11/2026 "En actualización": tax
  answers on income tax do not reflect it until the PDF changes, when the watcher ingests it as a new version; the
  LGPP's PDF says 02-03-2023 while the index adds an SCJN ruling of 24/11/2023 whose effect on the text a person
  must read; the LGSMIME "recovers validity" after the SCJN invalidated the 2023 LGMIME (not loaded); the probe
  substring match counts "LISR-ART9" also on art. 93 (a looseness of the probe gold, noted). Pending: lawyer review
  of the 21 cases, of gd2-017/018's corrections and of probe set v2; the version dates (ADR-050); the terms of use
  (ADR-053); the caput glue measured on its own (gb1-002).

- ADR-093 (Accepted 2026-11-30 for phase 1, chosen by the product owner from the final proposal "Mesa del despacho"
  with the seal removed; phase 2 Proposed): The interface is rebuilt around the lawyer's own work (the matter), reads
  answers as a memorandum with its sources in the margin, and asks in plain language; nothing already built is
  removed. Supersedes the navigation of Brand.md §11.1 and the start page of §11.2; the rest of §3-§11 stays.
  Context: the owner asked for a review "of every page and element" because lawyers are not tech-savvy and judge
  by the first impression; the pitch can fail on the interface even with this engine. Audit of the 15 pages,
  desktop and phone, with the real app (2026-11-30): (1) the login says nothing about the product; (2) technical
  words are on screen ("Gemma 4 · 26B", "2025.11.14r224727", "respondió 15 % de las preguntas con fuente");
  (3) eleven menu entries, and asking anything needs scope, matter and model choices plus the difference between
  Conversar, Investigación and Argumentar; (4) the product's advantage is barely visible: citation numbers are 12 px
  and pale, the receipt is one more button; (5) defects: the rail stops at the fold, the floating composer covers
  answers, the matter select overflows the page, the matters search field is unstyled, the phone menu is cut;
  (6) forms come before the lawyer's work (Asuntos, Documentos), and Leyes opens half empty; (7) research and
  sparring answers read as running text, the opposing counsel and the lawyer's own argument look alike.
  Principles applied: the aesthetic-usability effect (what looks finished is trusted, which is the pitch risk),
  the profession's mental model (case file, memorandum, footnote), Hick's law and progressive disclosure (fewer
  visible choices, defaults that work), provenance at the point of the claim, inverted pyramid (conclusion first).
  Options (three synthetic prototypes, then a combination, all in the owner's artifacts): (A) "Expediente": the
  matter as the unit of work, four menu entries; (B) "Memorándum": the answer as a letterhead memorandum with
  margin sources, a command bar, a gazette-like bulletin; (C) "Guiado": plain-language situations, steps,
  "En resumen" and "¿Por qué confiar?"; (D) the combination "Mesa del despacho". Decision: D, with the verification
  seal ("3/3 citas verificadas") removed at the owner's request: verification is carried by the strip "✓ N de N
  citas comprobadas · ¿Por qué confiar?", which opens the existing receipt (ADR-081).
  Phase 1, built now, interface only (no prompt, retrieval, validator or model change, so no golden run,
  invariant 2): (1) entry page with the value proposition beside the sign-in form; (2) navigation of five entries
  (Inicio, Mis asuntos, Boletín with the count of reform alerts, Biblioteca, Revisar un escrito) plus Ajustes,
  a search-or-ask bar (Ctrl K) at the top of every page; Conversar, Investigación and Argumentar stay as pages,
  reached from the start page, the matter and the bar; (3) start page: the one box with "Respuesta breve ·
  Investigación a fondo · Preparar un caso", scope, matter and model folded under "Más opciones", six
  plain-language situations, the matters as folders and recent work; (4) answers: the sources of each answer in
  its margin (number, citation, excerpt, notices), the verification strip merged with the receipt toggle, a
  composer that no longer floats over the thread; the assistant's text stays in sans and the statute text in serif
  (Brand.md §10: "what the law says" vs "what the assistant explains" stays distinguishable); (5) the matter as
  a case file: a cover and divider tabs (Consultas with search, Documentos, Ley citada y vínculos, Notas, Hoja clave
  e impacto, Personas); the matters list before the creation form; (6) Argumentar: the opposing counsel and the
  lawyer's argument in two distinct voices, the debate rounds as a progress row; (7) Boletín: reforms and news on
  one page, each reform's "Antes / Ahora"; Biblioteca: Leyes, Documentos del despacho and Comparar as tabs;
  (8) plain words for the models ("Preciso · en este equipo", "Rápido · en este equipo", "Claude · externo") with
  the measurements in Ajustes, not at the moment of asking; dates instead of raw version labels; (9) the
  defects of the audit. Every feature keeps its place (the inventory of the final proposal, 41 rows).
  Phase 2, Proposed (each changes model output or adds a format, so each is measured on its own): "En resumen" at
  the top of an answer (a new prompt version; golden before/after, false refusal and citation precision must not
  move); "Descargar Word" (a new export path; today PDF by print).
  Consequences: (+) the advantage (verification, reform watch) is what the eye meets first; fewer decisions before
  the first answer; (−) the largest interface change since v3: the browser checks (e2e/browser.mjs) and Brand.md
  §11-§12 change with it; routes and API are unchanged, so links and data keep working. Pending: a session with
  practising lawyers on the new interface (ADR-039's study can use it); phase 2.
  Phase 1 built 2026-11-30 (branch feat/ui-v4): the five-entry rail with the Boletín count, the command bar (Ctrl K;
  laws by code or title, "art 47 LFT" opens Leyes at that article through a new `?art=` parameter, the user's matters,
  the actions; tested in `web/tests/command.test.ts`), section tabs for Boletín and Biblioteca, the entry page, the
  start page (renamed modes, "Más opciones", six situations, matters as folders), the memorandum answer (margin notes
  from a shared `SourceNote`, the strip that opens the receipt, the composer in the page flow, the conversation-wide
  panel from 90 rem), the matter's cover and tabs, the matters list before its form, the documents list before its
  form, the opposing counsel's voice (`--opponent`, measured 8.42 / 7.65) and the debate's rounds row, plain engine
  names with the measurement in Ajustes, dates instead of version labels in Leyes and the Boletín. Browser checks
  185/185 (12 new). Two corrections of the audit above: the rail does not stop at the fold and the composer does not
  cover answers in a real window; both were artefacts of full-page screenshots of sticky elements (the composer moved
  into the page flow anyway, as §12.4 says). FOUND WHILE BUILDING, and fixed in its own commit: the same-origin
  gateway had no route for six calls the page already made (the receipt of ADR-081, the debate of ADR-058, the
  background comparisons of ADR-057/061, impact notes of ADR-059, the regimes list of ADR-031), so those features
  answered 404 in the real app while the browser checks, which stub the API, passed; `web/tests/proxy-coverage.test.ts`
  now checks every call in `lib/api.ts` against the allow-list.

- ADR-094 (Accepted 2026-11-30, proposed by Claude and chosen by the owner, "ok hagámoslo"; built the same day): The
  firm's lawyers grade answers inside the product, and their grades become the evidence the metrics lack.
  Context: the product's weakness is evidence, not code. Every number rests on AI-drafted material: the golden
  suites (~110 cases), the τ probes (156 wordings) and ADR-092's set are `ai-draft`, so the runner reports
  `gates: not_gating`; faithfulness of paraphrase, applicability and completeness, the three things code does not
  verify (every receipt says so), have no measurement at all; ADR-092 found two faithful but incomplete answers no
  metric saw; and eight ADRs wait on "lawyer review" (034, 035, 039, 046, 050 C, 056, 062, 079). Asked in a pitch
  "how often is it right?", the only answer today is AI-drafted cases. Options: (A) wait to recruit lawyers to
  grade review sheets on paper (the status quo: it has not happened); (B) grading inside the product: three closed
  questions under each stored answer, kept with the firm, downloaded by the lawyer and handed over; (C) external
  graders (costly, and not the judgement of those who will use the product). Decision: B.
  Built: `answer_reviews` (migration 0025): one row per (answer, reviewer) with `faithful`, `applicable`, `complete`
  (each yes / partial / no) and an optional note (≤ 2 000); tenant-private and exactly as visible as its
  conversation (`private` + `message`), cascading with the conversation and the user; in the isolation registry,
  its seed and the erase order. `app/api/reviews.py`: `GET/POST /conversations/{id}/reviews/{request_id}` (the
  caller's own review of a DELIVERED answer, rewritten by them; a refusal is not graded: it is the system's text),
  `GET /reviews/mine` (the caller's own reviews with the question as asked, the session and the cited units). The
  random sample: 1 answer in `review_sample_every` (5) is invited, decided from the request id, so every reviewer
  is asked about the same answers and their agreement can be measured. Page (Brand.md §12.8): "Calificar esta
  respuesta" under each stored answer, the sample's invitation, three radio groups and a note; Ajustes › "Sus
  calificaciones" › "Descargar mis calificaciones". Privacy: the operator never reads the table (ADR-071); a
  lawyer hands over their own file. `evals/reviews.py` reads those files: `summary` (rate of "yes" per question
  with the exact interval of ADR-032), `agreement` (Cohen's kappa per question over the answers two reviewers both
  graded, as ADR-035 asks before any judge is trusted), `candidates` (an answer graded faithful AND applicable
  becomes a golden case with the lawyer's own question and its cited units as gold, written apart from the suites,
  flagged as needing distractors). Evidence: 6 API tests (tests/test_reviews.py: rewrite, visibility through the
  matter and not beyond it, another firm, refusals and unknown answers, closed grades, the download, the cascade),
  4 tool tests (tests/evals/test_reviews_tool.py, kappa against a textbook value), isolation tests with the new
  table, browser checks 190/190 (5 new), and live on this PC: an answer graded through the page, the row checked,
  then deleted. No answer, retrieval, prompt or validator changes (no golden run, invariant 2).
  Consequences: (+) every day of a pilot produces evidence: metrics can move from "ai-draft" to "graded by lawyers",
  with intervals, and ADR-034/035 get their labels; (+) in a pitch, "measured by your own lawyers"; (−) it needs a
  pilot firm and its lawyers' time; (−) selection bias (a lawyer grades what they choose), reduced by the invited
  sample; (−) a grade is client work: it never leaves the firm unless the lawyer downloads it, and it is never used
  to train on another firm's data (ADR-080). Pending: the pilot firm and its written consent; the three questions
  reviewed by a lawyer; the first summary and agreement numbers.

- ADR-095 (Accepted 2026-12-01, at the owner's request "agrega los códigos y leyes para Aguascalientes, Estado de México,
  Querétaro, Ciudad de México, Baja California Sur, Zacatecas y Mérida; para USA asegúrate de agregar todas las ramas de
  derecho que ya tenemos para México"; scope and sources decided by Claude under the owner's delegation): Six more Mexican
  states, Yucatán and Mérida, and US law for every branch the Mexican corpus covers, from official sources only, into the
  live generation; a source that refuses automation or cannot be read is recorded, not evaded.
  Context: the corpus held Nuevo León's and four other states' civil codes, Monterrey's two regulations, and in the US only
  labor law (California, Texas, Florida, Arizona). Options considered: (A) per state, one code per branch the federal corpus
  covers (constitution, civil and family, criminal, civil procedure, fiscal, electoral, administrative procedure) vs
  (B) every law of each state (hundreds each) vs (C) one code per state (ADR-053's choice); for the US, (A) the federal
  core of each branch plus each loaded state's codes vs (B) federal only. Decision: A for both. Commercial, labor,
  immigration and amparo are federal in Mexico, so a state adds no code there. Yucatán was added although not asked
  because a Mérida session stacks its state (jurisdictions.md): without Yucatán a Mérida question would see federal law
  only.
  Mexico (45 documents, 47 087 chunks, migration 0026 adds Mérida): Aguascalientes 6, State of Mexico 7, Querétaro 7,
  Baja California Sur 7 (the Congress publishes Word files: converted with LibreOffice), Zacatecas 8 (with its Código
  Familiar), Yucatán 8 (with its Código de Familia; the Código de Procedimientos Civiles from the official RTF, its PDF is
  a scan), Mérida 2 (Bando de Policía y Gobierno, Reglamento de Construcciones). NOT LOADED: Mexico City. The Consejería's
  robots.txt disallows `/images/`, where the codes' PDFs are, and congresocdmx.gob.mx fails its TLS check (its robots.txt
  cannot be read); not evaded, recorded like Nevada; a CDMX session sees federal law only.
  US (39 documents, 90 899 chunks): federal: the Constitution (archives.gov), the United States Code from the Law
  Revision Counsel's release point 119-149 (USLM XML): Title 8 ch. 12 (INA), Title 18 Part I (crimes), Title 26 Subtitle A
  (income taxes), Title 29 (NLRA, FLSA), Title 42 ch. 21 (§§ 1981-1996, Title VII), Title 52 (elections), 5 U.S.C.
  §§ 551-559, 701-706 (APA), the Federal Rules of Civil and Criminal Procedure and of Evidence; California: Constitution,
  Civil, Family, Penal, Civil Procedure, Commercial and Elections codes, the Revenue and Taxation Code's sales and use,
  personal income and corporation taxes, and the Government Code's APA (from the same official bulk dump as the Labor
  Code, downloaded once whole instead of ~25 000 range requests, deleted after extraction); Texas: Constitution, Penal,
  Family, Civil Practice and Remedies, Business and Commerce, Election, Tax and Code of Criminal Procedure; Florida:
  Constitution and 53 chapters in ten documents by branch. Every US source is `inbox_only` (bulk files or many pages).
  Arizona: its robots.txt asks 120 s per request and the site has one page per section, so whole titles would take days;
  a selected set (Declaration of Rights and central sections per branch, ~120 pages) is being read at that pace and is
  not part of this change.
  Grammar and preparation, each checked to leave every loaded text's parse identical (node lists compared, 46 MX texts,
  4 US texts): (1) the MX grammar reads book-numbered articles, "Artículo 2.345.-" (State of Mexico's civil and civil
  procedure codes; before it, 2 375 articles collapsed into 8 tokens); (2) `scripts/prep_mx_state_text.py`, declared
  per source in MANIFEST.md, only removes front matter or restores a heading word: Baja California Sur's Constitution
  prints "1o.-" without "Artículo" (189 headings restored); Yucatán's files open with the decree that issued the code, its
  exposición de motivos and sometimes an index (the decree heading opened a transitorio that swallowed the whole code; the
  Código de Familia doubled its 925 articles); Querétaro prints its reform history as one unsplittable paragraph (a blank
  line per item); (3) `watch.published_on` reads the state headers' reform dates ("Última reforma POGG 09 de noviembre de
  2026", "BOGE 08-09-2026", "D.O. 28-julio-2026"), changing no date read from a loaded text; (4) the US grammar reads
  "§ 2000e-2", "Rule 56.", "Art. 38.22." and constitutional provisions as "Art. I, § 8." / "Amend. XIV, § 1." / "Art. V."
  (a section number repeats in every article, so it carries its article); `scripts/extract_uscode.py` converts USLM, and
  `extract_us_statutes.py` keeps a Florida subsection over 20 000 characters splittable (its numbered items on their own
  lines; one schedule of controlled substances was 18 908 tokens); (5) the citation grammar (brief verifier and
  explicit-reference resolver) names the 45 MX laws with their state and reads "2.345", and resolves "42 U.S.C. § 1983",
  "Fed. R. Civ. P. 56(a)", "U.S. Const. amend. XIV, § 1", "Cal. Penal Code § 187", "Tex. Code Crim. Proc. art. 38.22" and
  Florida sections by chapter (`app/corpus/verify_ext.py`).
  Found while loading and FIXED: Ollama served bge-m3 with a 2 048-token physical batch (its default), not the 8 192 the
  model and `embedder_window` take, so two Querétaro chunks (2 398 and 3 192 tokens) and several US units were refused
  with 413 (loudly, never truncated). Every embedding request now asks `num_batch` = `num_ctx` = 8 192, and
  `OLLAMA_CONTEXT_LENGTH=8192` is set by dev-up.ps1 and as a user variable. Not a threshold change: the vectors of stored
  chunks (up to 1 987 tokens) were re-embedded and compared bit-identical, so generation 4 stays valid (invariant 5).
  ADR-054 extended to the US (decided with it): federal-matters-only US law is Title 18, the Federal Rules of Civil and
  Criminal Procedure and of Evidence (they govern federal courts and federal crimes); in a US state session the state's
  own units that clear tau move ahead of the first of them (`local_first`), nothing is dropped, and a citation of them
  carries the notice `federal_scope_us` (catalogs es-MX/en-US). Measured on the US suite, retrieval-only: recall 11/16 ->
  14/16 (`...172404Z-adr095-us-branches-retrieval` vs `...172840Z-...-localfirst`), leakage 0 both.
  Evidence. MX suite `evals/golden/golden_mx_states2_v1.jsonl` (16 ai-draft cases: same question in four states with the
  others' articles as distractors, a municipal session, a book-numbered exact identifier, a refusal): retrieval-only
  `golden-20261201T162250Z-adr095-mx-states2-retrieval` recall 14/15, leakage 0/16; full
  `golden-20261201T164129Z-adr095-mx-states2-full` (gemma4:26b): answered 14 of 15, refusal 1/1, citation precision 1.00,
  gold cited 14/14, regenerations 0, leakage 0; the miss (ge1-004, marriage age in Baja California Sur) retrieves art. 156,
  not 157. US suite `evals/golden/golden_us_branches_v1.jsonl` (17 ai-draft cases: every branch, California, Texas and
  Florida murder/divorce/community property with the other states' and the federal unit as distractors, a cross-lingual
  case, Nevada as a refusal): full `golden-20261201T175130Z-adr095-us-branches-full`: recall 14/16, leakage 0/17,
  refusal 1/1 (gate), citation precision 1.00, false refusal 4/16 (gu1-003 naturalization, -006 cross-lingual Fourth
  Amendment, -007 APA notice, -016 California personal injury), all four refused by the validator after one regeneration
  with the gold at rank 1-3 or not retrieved (fail closed, never a wrong citation); gold cited 9/12 answered; regeneration
  rate 0.35 (MX suites 0-0.05). Reading: US answers fail coverage more often (long English subsections, the model adds
  uncited framing); the US answer rate is the weak point of this change, not its safety. Existing suites, retrieval-only
  with the final code, case by case ignoring version suffixes (`golden-20261201T172929Z..173142Z-adr095-final-*`):
  multi-issue 12/12, branches 21/21, federal codes 10/10, temporal 4/4 identical; main identical except gd2-019 ("What
  penalties apply under the CCPA for a data broker that fails to register?", written as a refusal while the Civil Code was
  not loaded: stale, re-pointed to Civ. Code § 1798.99.82(c)); states suite: 12 cases' contexts change (new same-subject units of the
  new states), gold kept in all but gs1-020 (Texas child-labor minimum age: the FLSA § 203(l) now ranks first, a
  legitimate competitor), recall 1.00 -> 0.95, leakage 0. Full runs: main `golden-20261201T180605Z-adr095-main-full` vs
  `golden-20261201T013119Z-after-adr092-main-full`: 0 cases worse; gd2-019 answered citing its new gold; false refusal
  1/22 (gd2-024, as before), refusal accuracy, citation precision 1.00 and leakage 0 unchanged; states `golden-20261201T210654Z-adr095-states-full` vs
  `golden-20261129T044646Z-adr054B-states-full-on`: citation precision 1.00 and leakage 0 on both, but 2 cases worse.
  gs1-017 (Arizona minimum wage) is refused by the validator although its gold is at rank 1 (fail closed; regeneration
  rate 0.08 vs 0.20). gs1-025 (Texas workers' compensation benefits, written as a refusal because Title 5 of the Texas
  Labor Code is not loaded) passes the gate on the newly loaded IRC § 104 and is answered, grounded and verbatim, with the
  TAX treatment of workers' compensation: faithful, but it does not answer the question (the completeness risk code
  does not see; refusal accuracy 4/4 -> 3/4). gs1-016 (Florida minimum wage) now cites the Florida Constitution
  art. X § 24(c), which states the same wage rule, instead of § 448.110(3): an alternative only a lawyer may credit;
  gs1-020 as in the retrieval run. Left as is: rescuing gs1-025 would mean re-writing the case or tuning the gate for one
  question (ADR-033's overfitting rule); it is recorded for lawyer review.. τ: probe set
  v3 (`evals/probes/tau_probes_v3.json`: "California Family Code", absent until now, moved to covered), run
  `tau-20261201T174804Z`: AUC 0.903 (v2 0.914), at 0.58 covered answered 87.1 % (87.8 %), absent refused 68.2 % (71.2 %),
  candidate 0.62; 0.58 kept (record updated by hand), doctor 61/61.
  Consequences: (+) 84 new documents; the predicate keeps each state's law to its own sessions by construction, now
  measured on more same-subject distractors in both countries; (−) all cases are ai-draft; the larger corpus gives absent
  topics more near neighbours (the gate is a first filter, ADR-036); Querétaro, two administrative procedure laws,
  Zacatecas' electoral law and Mérida's Bando print no readable reform date (validity unknown, ADR-050); Mérida's and
  Yucatán's files change name with every reform and Baja California Sur publishes Word files, so they are inbox-only;
  Zacatecas' URL carries the legislature number ("65") and will move with the next one; the Texas Code of Criminal
  Procedure's internal "Sec. N." divisions of an article are flattened into one unit with `-DUPn` parts. Pending: a
  person reviews each site's terms of use and the version dates; lawyer review of the 33 cases; Mexico City by the inbox;
  Arizona's selected sections; the US coverage refusals (prompt-lab, measured); gs1-025 and gs1-016 for a lawyer.

- ADR-096 (Accepted 2026-12-02, at the owner's request "Municipios agrega Tijuana, León, La Piedad, Pénjamo,
  Guadalajara; Estados MX agrega Chiapas, Sinaloa, Tamaulipas, Coahuila, Sonora; para EUA agrega Illinois, Nuevo México,
  Washington State"; sources and scope decided by Claude under the owner's delegation; the owner authorized on
  2026-12-01 reading, read-only and once per list, the services official pages use to build their law lists): Five
  more Mexican states, two municipalities, and Illinois, Washington and New Mexico by branch, with Arizona's selected
  sections; what an official source does not let code read is recorded, not evaded.
  Context: ADR-095's method (one code per branch the federal corpus covers, official sources only) applied to the
  owner's new list. Several sources show their lists only through a page script: Sinaloa (an AngularJS app posting to
  `api/obtenerLeyes`), Sonora (`gestion.api.congresoson.gob.mx/publico/ley`), Tijuana (`MostrarDocumentos/40`), León (a
  paginated `ajax_busquedaregulaciones.php`), NMOneSource (an iframe listing). The first call to Sinaloa's service was
  blocked by the session's own safeguard; the owner was asked and authorized reading those services (one request
  per list, robots.txt and pauses kept). Options: (A) only sources with static links; (B) also the official
  services the pages call, read-only; (C) unofficial copies (Justia, vLex; rejected as in ADR-053). Decision: B.
  Mexico (47 documents, migration 0027 adds Tijuana and León): Coahuila 9 (with its Ley para la Familia and Código
  de Procedimientos Familiares), Sinaloa 9 (Código Familiar and Código de Procedimientos Familiares), Chiapas 8
  (Código de Atención a la Familia), Sonora 8 (Código de Familia), Tamaulipas 7 (Ley para el Desarrollo Familiar; NOT
  its Constitution: the Congress' site links none), Tijuana 3 (Bando de Policía y Gobierno, Reglamento de la Ley de
  Edificaciones, Reglamento de Justicia), León 3 (Reglamento de Policía y Vialidad, Reglamento de Justicia Cívica, Código
  Reglamentario de Desarrollo Urbano). NOT LOADED: Pénjamo (its domain does not resolve), La Piedad (its official
  site, http only, publishes no regulations), Guadalajara (its transparency portal answers 404/500 even for the files
  search engines link; it stays a catalog row with Jalisco's and federal law), and the Guanajuato state Normateca
  (its data comes from Firebase; León was read from its own municipal list instead).
  US (34 documents, migration 0027 adds Illinois, Washington, New Mexico): Washington (the Legislature's file server
  lawfilesext.leg.wa.gov, one file per section; app.leg.wa.gov disallows everything and was not used): Constitution,
  RCW title 9A and chapters of titles 4, 10, 26, 29A, 34, 49, 62A, 64, 82 (11 documents, ~1 160 sections);
  Illinois (www.ilga.gov/ftp/ILCS, one file per section, Crawl-delay 10 honoured; the Constitution from
  lrb.ilga.gov): the Marriage and Dissolution of Marriage Act, selected articles of the Criminal Code, the Code of
  Criminal Procedure (103, 110), the Code of Civil Procedure's limitations, UCC art. 2, Income Tax Act art. 2, Election
  Code (3, 4), the APA, the Minimum Wage Law, the Wage Payment and Collection Act and the Human Rights Act (1, 2):
  12 documents; a file's editorial notes ("(Text of Section from P.A. ...)", "(Section scheduled to be repealed
  ...)") are dropped, and a section in force in two versions keeps both (the second gets a -DUP2 id); New Mexico
  (NMOneSource of the Compilation Commission, one PDF per NMSA chapter, Crawl-delay 10): Constitution and chapters 1, 7,
  12, 28, 30, 31, 37, 40, 50, 55 (11 documents). Arizona: the crawl ADR-095 left running finished; its Constitution's
  Declaration of Rights and selected sections of titles 12, 13, 16, 25, 41, 42, 43, 47 and immigration enforcement are
  9 documents next to AZ_LABOR.
  Found while loading and handled, each checked against every loaded text (MX parses node for node, 92 texts; state
  reform dates, 158 texts): (1) Sonora's PDFs of its Constitution, Penal and Fiscal codes and electoral law carry a
  broken text layer (Mac Roman bytes read as Latin-1: "Art'culo", "‡"): the official Word files of the same versions
  were used; (2) Docling mixed two articles' lines in Chiapas' Civil Code ("A SU FORMA, SE INTERESADOS RESIDENTES"):
  `scripts/pdf_text_layer.py` reads the PDF's own text layer in order (Civil, Civil Procedure, Constitution); a bigram
  comparison of every new Docling text against its text layer found no other mixed source (all <1 % except tables);
  (3) declared preparation rules, line breaks only: Coahuila's repealed articles printed one after another
  (`repealed-run`, 434 headings), its Penal Code's "Artículo 21 (Título)" (`titled-articles`, 474), Chiapas' reform
  notes before the heading (`leading-notes`, 119 + 85); (4) the MX grammar reads "Art. 1º El ..." (Sinaloa's
  Constitution); only after the ordinal "º", because Zacatecas' live transitorios print "Artículo 2° Se derogan" with
  the degree sign and changed parse on the first try (caught by the node-for-node check, reverted); (5) the watcher
  reads Tamaulipas' "Última reforma aplicada P.O. ... del 30 de marzo del 2026" (only Tamaulipas' dates change);
  (6) the US token rule keeps the hyphens of a number with two or more of them ("§ 12-1-11" -> SEC12H1H11): New
  Mexico's "12-1-11" and "12-11-1" collided (a unique-key violation at seed); only NM texts have such numbers, the
  eight NM statute documents had just been loaded and nothing cited them, so they were deleted as an explicit superuser
  step and re-seeded (likewise Chiapas' Civil Code, re-read with the paragraph cap of (2)); (7) a node with no text is
  no chunk (León's Código Reglamentario opened 38 empty paragraphs; no loaded text had one, it would have failed
  `chunks_span_ck`); (8) a New Mexico section over 20 000 characters keeps its items on their own lines (the
  Multistate Tax Compact exceeded the embedder's window). The citation grammar names the 47 MX documents with their
  state or municipality and reads "RCW 9A.32.030(1)", "720 ILCS 5/9-1", "NMSA 1978, § 30-2-1", "A.R.S. § 25-211" (now
  by title: a section of an unloaded title or act is not read, never pinned to another law) and "article I,
  section 7 of the Washington Constitution". (9) Illinois numbers "Sec. 13-202.1.": the first conversion read it as
  section 13-202 followed by "1."; fixed, the twelve Illinois documents (loaded minutes before, cited by nothing)
  deleted as an explicit superuser step and re-seeded.
  Evidence. MX suite `evals/golden/golden_mx_states3_v1.jsonl` (18 ai-draft cases: homicide and the lease contract in
  all five states with the other four as distractors, marriage age, Tijuana and León, an exact identifier, a
  cross-lingual case, a refusal): retrieval-only `golden-20261202T180620Z-adr096-mx-states3-retrieval` recall 12/17,
  leakage 0/18; full `golden-20261202T181602Z-adr096-mx-states3-full` (gemma4:26b): answered 14 of 17, refusal 1/1,
  citation precision 1.00, gold cited 11/14, regenerations 1/18, leakage 0; the misses rank another article of the
  same state and code first (Sinaloa's and Tamaulipas' one-line homicide definitions, two lease contracts, Tijuana's
  infraction definition); the cross-lingual case is gate-refused with its gold at rank 1. US suite
  `evals/golden/golden_us_states2_v1.jsonl` (20 ai-draft cases:
  first degree murder and the personal-injury limitation period in all four states with the others' and CA/TX
  sections as distractors, property in dissolution, minimum wage, constitutional provisions, a cross-lingual case, a
  refusal): retrieval-only `golden-20261202T213947Z-adr096-us-states2-retrieval` recall 15/19, leakage 0/20; full
  `golden-20261202T214821Z-adr096-us-states2-full`: answered 16 of 19 (false refusal 3/19: New Mexico's
  limitation period refused by the validator; Arizona's community property and the cross-lingual case refused by the
  gate with the gold at rank 1),
  citation precision 1.00, gold cited 13/16, regenerations 2/20, leakage 0. Read in the answers: the misses cite
  another section of the same state and code (Washington's and Illinois' limitation periods answered from other
  limitation sections, which the answers say do not settle the general rule; New Mexico's 40-4-12 and 40-4-14 on
  alimony, a lawyer may credit them); the refusal case (New Mexico workers' compensation, chapter 52 not loaded) was
  answered, grounded and verbatim, from chapter 12's mutual-aid compacts that mention workers' compensation:
  faithful, but not an answer to the question (refusal accuracy 0/1, the completeness risk of ADR-095's gs1-025). Existing suites, retrieval-only, case by case ignoring version
  suffixes against ADR-095's final runs (`golden-20261202T1811..-1816..Z-adr096-regress-*`): main, states, MX states 2,
  US branches, branches, federal codes, temporal and multi-issue identical except gd2-019 (its gold re-pointed by
  ADR-095). τ re-checked on probe set v3 (`tau-20261202T215114Z`):
  AUC 0.903, at 0.58 covered answered 87.1 % and absent refused 68.2 %, the same as ADR-095's; 0.58 kept (record
  updated by hand); doctor 61/61; 2 442 tests pass.
  Consequences: (+) 90 new documents (207 in all: 189 in the registry and 18 approved from the federal index); the predicate keeps each state's law in its own sessions by
  construction, measured on the same-subject distractors of five more states; (−) all cases ai-draft; Sonora,
  Tamaulipas, Tijuana, León, the prepared or text-layer texts and every US source are inbox-only (no fixed file, or
  a rule the watcher would not apply); Sonora's, Tijuana's and León's versions carry no readable reform date; Illinois'
  Criminal Code, Code of Criminal Procedure and Election Code are selected articles, Arizona and Illinois read at their
  crawl delay. Pending: a person reviews each site's terms of use and the version dates; lawyer review of the cases;
  Tamaulipas' Constitution, Guadalajara, Pénjamo and La Piedad by the inbox; the reversed constitution form for the
  other states.

- ADR-097 (Accepted 2026-12-06, at the owner's request "agrega los estados en México de: Veracruz, Durango, San Luis
  Potosí, Colima, Guerrero, Campeche, Puebla y Quintana Roo"; sources and scope decided by Claude under the owner's
  delegation): Six more Mexican states by branch, from official sources only; Veracruz and San Luis Potosí are not
  loaded because their Congress sites did not answer.
  Context: ADR-095/096's method (one code or law per branch the federal corpus covers: constitution, civil, criminal,
  civil procedure, fiscal, electoral, administrative procedure) applied to the owner's list. Options for Veracruz and
  San Luis Potosí, whose Congress hosts failed (legisver.gob.mx: DNS SERVFAIL; congresoslp.gob.mx: connections refused
  on 80 and 443, retried on 2026-12-06): (A) copies on other agencies' transparency portals (Fiscalía de Veracruz,
  SIPINNA of San Luis Potosí), (B) unofficial copies (Justia, CNDH), (C) record them and wait. Decision: C. A copy on
  another agency's portal is not the publishing source and their dates conflict (2021, 2022, 2025 for the same
  Veracruz code); B was rejected in ADR-053. Their catalog rows exist since migration 0001; a session there sees
  federal law only (jurisdictions.md).
  Loaded (41 documents, 45 778 chunks, live generation 4, same embedder, chunker version and thresholds; no
  migration): Durango 7, Quintana Roo 6 (its Code of Civil Procedure is abrogated in favour of the national code),
  Colima 7 (its lists read through `plantilla_datos.php`, the service the official page calls, under the owner's
  authorization of 2026-12-01), Campeche 7, Guerrero 7, Puebla 7 (Orden Jurídico Poblano). Campeche and the five
  Guerrero texts without a preparation rule keep their official URL; the rest are inbox-only (a new file name per
  reform, or a declared preparation rule). Sources, dates and rules: data/corpus/MANIFEST.md.
  Found while loading and handled, each checked against every loaded text (`mx_snapshot` node lists, reform dates of
  all stored texts): (1) the Docling clean-up drops a list marker or a quotation mark before a CAPITAL heading with its
  ".-" (Colima's "- ART. 136.-", '"ART. 35.-'; of 93 stored Docling outputs only CC_COL and CC_CHIS change, and CC_CHIS
  is stored from its text layer, ADR-096); (2) declared preparation rules `decree-notes` (Guerrero: "(REFORMADO ...)
  DECRETO 686 ARTÍCULO 187."), `plural-headings` (Colima: "Artículos 129.- Derogado"), `dotted-index` (Quintana Roo's
  Constitution), `page-headers` (Durango's "FECHA DE ÚLTIMA REFORMA" on every page, Quintana Roo's legislature line,
  Guerrero's title in fake bold) and `ojp-front` (Puebla: the reform table and dotted index before the code, and the
  footnote superscript on a heading, "Artículo 26 7" and once glued, "Artículo 3532" for art. 35); every Puebla text
  then reads all its printed articles (CC_PUE 3 546); (3) the watcher reads Durango's, Colima's, Guerrero's and Quintana
  Roo's header dates; no stored text's date changes; (4) the citation grammar names the 41 laws with their state,
  Guerrero's "Número N" and Quintana Roo's "Procedimientos y de Justicia Administrativa" included.
  FOUND IN LIVE DATA: the navigation rule read an article line holding a form's blank ("el señor ....................")
  as an index entry. Colima's art. 1451 was swallowed; the same holographic-will article is stored hidden as
  navigation in the CCF (art. 1555), Nuevo León (1452), Baja California Sur (1470) and Querétaro (1448), and so are
  Coahuila's Constitution art. 184 and Sinaloa's Code of Civil Procedure art. 466. Options: (a) leave the rule;
  (b) fix it for new parses and record the live units; (c) a new index generation now. Decision: b. An article line
  is an index entry only if it is at most 300 characters (headings keep the old rule: Sonora's index has long
  CAPÍTULO entries); the six live documents keep the hidden unit until their next version (the watcher refuses
  identical text by checksum) or the next index rebuild, which re-parses live law from its source and is measured
  like any rebuild (ADR-006). Tests in tests/ingestion/test_corpus_expansion_2026_12c.py.
  Evidence. Suite `evals/golden/golden_mx_states4_v1.jsonl` (19 ai-draft cases: homicide and the lease contract in all
  six states with the other five as distractors, marriage age, an exact identifier, a cross-lingual case, Veracruz and
  San Luis Potosí as refusals): retrieval-only `golden-20261207T000613Z-adr097-mx-states4-retrieval` recall 14/17,
  leakage 0/19, distractor rate 0; full `golden-20261207T002016Z-adr097-mx-states4-full` (gemma4:26b): answered 12 of
  17 (false refusal 5/17), refusals 2/2, citation precision 1.00, gold cited 11/12, regenerations 3/19, leakage 0.
  The misses: four refused by the tau gate although the gold is at rank 1-2 (short units: Colima's homicide definition,
  Quintana Roo's lease, Colima's and Guerrero's marriage age), the pattern ADR-022 saw for short units; Puebla's
  marriage age (art. 300) is never retrieved and the answer cites CCF art. 148, with ADR-054's notice; the cross-
  lingual case refused by the validator. FOUND BY THE RUN: ge3-018 (homicide in Veracruz) was written as a refusal,
  but a Veracruz session stacks federal law and the CPF defines homicide; it passed the gate and was refused by the
  validator (the model declined): the case is wrong as written, left for a lawyer (as ADR-095's gs1-025).
  Regression, retrieval-only, case by case ignoring version suffixes against ADR-096's runs
  (`golden-20261207T0015..-0024..Z-adr097-regress-*`, `...-repointed-*`): MX states 2 and 3, US branches, US states 2,
  federal codes, temporal and multi-issue identical; the main, states and branches suites differ only in units of
  the LISR, LIVA and Baja California code, whose new versions the daily reform watcher loaded on 2026-12-03 (LISR
  2026.11.13, CC_BC 2026.12.03, CONST_SIN and CP_SIN 2026.11.30), with every gold kept (two ranks better) once the
  five eval ids those versions retired were re-pointed (four unchanged, one amended distractor). tau re-checked on
  probe set v3 (`tau-20261207T003104Z`): AUC 0.903, one absent wording moved 0.532 -> 0.535, identical rates at 0.58
  (covered answered 87.1 %, absent refused 68.2 %); 0.58 kept (record updated by hand); doctor 58 passed, 3
  operational warnings (watcher and news last ran 2026-12-03; CONST_ZAC failed then).
  Consequences: (+) 41 new documents (248 in all); (−) all cases ai-draft; Guerrero's Constitution art. 13 and
  electoral law art. 212 are printed without the period after the number and stay inside the previous article
  (a grammar limit); Puebla's footnote texts ("7 Artículo reformado el 14/sep/1998.") stay as paragraphs, like DOF
  reform notes; Puebla's dates come from each file's reform table and are inbox data, not read by the watcher.
  Pending: a person reviews each site's terms of use and the version dates; lawyer review of the 19 cases (ge3-018);
  Veracruz and San Luis Potosí when their sites answer; the six live hidden articles at their next version or rebuild;
  Sonora's page headers (the `page-headers` dry run also matches CC_SON, already loaded; not applied).

- ADR-098 (Accepted 2026-12-07, at the owner's request "agrega Tabasco Hidalgo y Tlaxcala"; sources and scope decided
  by Claude under the owner's delegation): Tabasco, Hidalgo and Tlaxcala by branch, from official sources only.
  Context: ADR-095/096/097's method (one code or law per branch the federal corpus covers) applied to three more
  states, whose catalog rows exist since migration 0001 (no migration). Options per source: the Congress' own file
  (taken), copies elsewhere (rejected, ADR-053). Decision: 23 documents into the live generation 4 (same embedder,
  chunker version and thresholds; 24 643 chunks, 0 over the window). Tabasco 7 (its Código de Procedimientos Civiles
  is listed with its 2019 reform; every file sits under its upload month, so all are inbox-only); Hidalgo 9 (with its
  Ley para la Familia and Código de Procedimientos Familiares; fixed names); Tlaxcala 7 (its fiscal code is the Código
  Financiero; the codes in archivo/leyes2020, fixed names; the older links archivo/leyes/L036.pdf and L047.pdf answer
  404). Sources, dates and rules: data/corpus/MANIFEST.md.
  Found while loading, each checked against every stored Docling output (148 `.raw.txt`, old and new clean-up
  compared line by line): (1) Hidalgo's Civil Code prints a "¬" glyph around its repealed headings and some divisions
  ("- ¬Artículo 3040.-¬ (DEROGADO, ...)"; 84 lines; no other text has the character): the clean-up drops it, and the
  list marker rule then applies; (2) a stray period after "Artículo" at the start of a line ("Artículo.- 103.-",
  "Artículo.-120.-", "Artículo. 179.") hid the heading from the grammar in Hidalgo (4), Tabasco (2) and Tlaxcala (2):
  the clean-up removes it; (3) "-ARTÍCULO 220.-" (Tabasco): the marker rule of ADR-097 now accepts a dash with no
  space. Rule (2) also matches one line in each of CC_COL, CC_JAL, CC_QRO, CC_YUC and CE_CHIS, which are stored and
  live: their texts are NOT rewritten (live chunks, ADR-006) and get the fix with their next version, as ADR-053 did.
  It is a clean-up rule, not a grammar change, so no stored text parses differently. (4) `page-headers` also drops
  the title Tabasco's electoral law prints on every page (231 lines). (5) The watcher reads Tabasco's "Última reforma
  mediante Decreto N publicado en el Periódico Oficial ... de fecha D de mes de AAAA" (the publication date, never the
  decree's own: CPC_TAB's header has both); Hidalgo's and Tlaxcala's headers were already read; no stored text's date
  changes. (6) The citation grammar names the 23 laws (states TAB, HGO, TLAX; "Ley Electoral y de Partidos
  Políticos", "Ley Estatal del Procedimiento Administrativo"); the CPEUM and Código Civil lookaheads exclude the
  three states. After the clean-up every text reads every article its source prints, except two known limits:
  CF_TLAX art. 218 is printed without a period ("Artículo 218 Serán") and stays inside art. 217 (ADR-097's limit),
  and CE_TLAX art. 272, whose text the SCJN revived, has no heading in the source.
  Evidence. Suite `evals/golden/golden_mx_states5_v1.jsonl` (13 ai-draft cases: homicide, the lease contract and
  marriage age in all three states with the other two and Puebla/Guerrero as distractors, an exact identifier, a
  cross-lingual case, and two refusals on topics neither the state nor the federation covers, unlike ADR-097's
  ge3-018): retrieval-only `golden-20261207T165828Z-adr098-mx-states5-retrieval` recall 11/11, leakage 0, distractor
  rate 0, refusals 2/2 at the gate; full `golden-20261207T170415Z-adr098-mx-states5-full` (gemma4:26b): answered 6 of
  11, refusals 2/2, citation precision 1.00, gold cited 6/6, regenerations 0, leakage 0. The five false refusals are
  all tau-gate refusals (`retrieval.below_threshold`) with the gold at rank 2-5: the short-unit pattern of ADR-022 and
  ADR-097, left as is (tuning tau on 11 ai-draft cases would overfit, ADR-033). Regression, retrieval-only, case by
  case ignoring version suffixes against ADR-097's runs (`golden-20261207T1704..-1725..Z-adr098-regress-*`): 10 of 11
  suites identical; golden_states_v1 differs only in gs1-007, whose context holds other paragraphs of Guanajuato's
  art. 10 after that code's real reform of 2026-11-25 (gold still rank 1). The suites first differed in 5 cases
  because the daily reform watcher had loaded new versions of CC_GTO and CA_LABOR_CODE that morning: 5 eval ids
  (lineage `unchanged`) were re-pointed, and the CA_LABOR_CODE version turned out to be corrupt (ADR-099). tau
  re-checked on probe set v3 (`tau-20261207T172831Z`): AUC 0.903, at 0.58 covered answered 87.1 %, absent refused
  68.2 %, identical; 0.58 kept (record updated by hand); doctor 60/61 (CONST_ZAC's source failed, as before); 2 460
  tests pass.
  Consequences: (+) 23 documents (271 in all); (−) all cases ai-draft; gate refusals of short units with the gold
  retrieved; Tabasco is inbox-only. Pending: a person reviews each site's terms of use and the version dates; lawyer
  review of the 13 cases; the stray period in the five live texts at their next version.

- ADR-099 (Accepted 2026-12-07, found while evaluating ADR-098, decided by Claude under the owner's delegation): A
  cached California section text is reused only for the same row of the official table, and the Labor Code version
  that the stale cache corrupted is replaced by the official text as a new version.
  Context: the reform watcher reads California's yearly archive by byte ranges and caches each section text by its
  `.lob` file name (ADR-026). On 2026-12-07 a rebuilt archive renumbered those files; the cache handed 656 of 2 636
  Labor Code sections the text of ANOTHER section (§ 226, wage statements, carried § 510's overtime rule), and the
  watcher ingested it as version 2026.12.07 (lineage: 574 amended, 392 removed, 326 added). A citation of § 226
  would have shown § 510's text: correct provenance, wrong law, which the validator cannot see. Nothing in the run
  flagged it; it was found because the ADR-098 regression saw California cases change. Options: (A) key the cache by
  the row (`.lob` name, section number, row id, version id, effective date); (B) drop the cache and read every
  section every week (~2 700 requests each time); (C) also re-activate the 2025 version in place (rejected: a data
  step around invariant 3, with the lineage pointing the other way). Decision: A for the code (`_cache_key` in
  `app/ingestion/leginfo.py`; a key of the old scheme never matches, so the next run reads every section once), and
  the official text re-extracted with no cache (`scripts/extract_ca_code.py LAB`) and loaded through the inbox as
  version `2026.12.07r091914`. That text is byte-identical to the 2025 seed: the archive changed file names, not law.
  Every live unit now equals its 2025 text (5 643 units, 0 differences, 0 missing ids); the corrupt version keeps its
  rows, retired (valid_to = 2026-12-07), and both changes stay in `corpus_changes`. No message, saved source or link
  of any firm cites the California Labor Code, so no reform alert was shown for the false change. Evidence: the
  regression test `test_a_renumbered_archive_never_serves_one_sections_cached_text_under_another` (fails with the old
  key: § 200 came out with § 201's text); the comparison above; golden_v2, states and multi-issue re-run identical to
  ADR-097's runs after re-pointing. Consequences: (+) a renumbered archive costs one full read instead of a silent
  corruption; (−) the extraction has no independent check that a section's text belongs to it. Pending: a watcher
  check that refuses a version in which many sections take another section's old text verbatim (the signature of
  this failure: 656 moved, 0 genuinely new).

- ADR-100 (Accepted 2026-12-07, at the owner's request "Agrega CDMX, Nayarit y Morelos"; sources and scope decided by
  Claude under the owner's delegation): Nayarit and Morelos by branch, from official sources only; Mexico City is
  still not loaded because its official sources refuse automation.
  Context: ADR-095/096/097/098's method (one code or law per branch the federal corpus covers) applied to three more
  entities, whose catalog rows exist since migration 0001 (no migration). Mexico City was re-checked on 2026-12-07:
  the Consejería's robots.txt still disallows `/images/`, where the codes' PDFs sit, and congresocdmx.gob.mx still
  fails its TLS check. Options: (A) copies elsewhere (rejected, ADR-053); (B) bypass robots.txt or TLS (rejected:
  never evaded); (C) record it, and let a person drop the official files in the inbox. Decision: C; MANIFEST.md names
  the pages (data.consejeria.cdmx.gob.mx/index.php/leyes/codigos, /leyes/leyes, /leyes/constitucion).
  Loaded (16 documents, 15 439 chunks, live generation 4, same embedder, chunker version and thresholds; largest
  chunk 887 tokens): Nayarit 7 (congresonayarit.gob.mx, fixed file names; its fiscal code prints no reform), Morelos 9
  (the Consejería Jurídica's compilation marcojuridico.morelos.gob.mx, with its Código Familiar and Código Procesal
  Familiar). All 16 are inbox-only, because every text needs a declared preparation.
  Found while loading and handled: (1) `morelos` (scripts/prep_mx_state_text.py): the compilation's footer (also glued
  mid-line), asterisks on reformed headings ("ARTÍCULO *4.-", "ARTÍCULO *1365 PRESCRIPCIÓN", "Artículo *506:",
  "ARTÍULO"), the front matter, and every "NOTAS:" / "REFORMA VIGENTE" block, which quotes the article's SUPERSEDED
  wording ("Antes decía: ..."), sometimes under the same heading: stored inside the article in force, a quotation of
  repealed text would pass the verbatim check. Compared article by article with the PDF's text layer: no text in
  force lost; every Morelos text reads all its printed articles (CC 2 554, CFAM 895, CPC 1 052, CPF 763, CONST 151,
  CP 327, CE 403, CF 267, CPA 120). (2) `nayarit`, FOUND AFTER THE FIRST SEED by reading the stored units: the
  letter-spaced "T R A N S I T O R I O S" and "ARTÍCULOS TRANSITORIOS:" did not open a transitorios block, and the
  later decrees' transitorios, transcribed after an editor's note under bare "P.O. <date>." lines, belonged to the
  last article: in the Constitution a decree's "ARTICULO 10.-" opened art. 10, which swallowed ~124 000 characters
  of transitorios (63 chunks). The rule reads both headings as "TRANSITORIOS", opens a block at each "P.O." date
  after the editor's note, drops the page headers (whole lines and, found by a golden case's answer, 190 glued inside
  sentences: "los habitantes del Poder Legislativo del Estado de Nayarit Secretaría General mismo") and the trailing
  index (it stops if an article follows the index). Only those words change; every Nayarit text reads all its printed
  articles (CONST 139, CC 2 902, CPC 653, CP 429, CF 183, CE 297, CPA 252). The 7 Nayarit documents, minutes old and
  cited by nothing, were deleted as an explicit superuser step and re-seeded (twice, the second time for the glued
  headers), as in ADR-096. (3) The watcher reads Nayarit's "ÚLTIMA ENMIENDA PUBLICADA EN EL PERIÓDICO OFICIAL: D DE
  MES DE AAAA" ("PÉRIODICO" in the Penal Code); no stored text's date changes. (4) The citation grammar names the 16
  laws with their state (NAY, MOR), Morelos' "Código Procesal Familiar" and Nayarit's "Ley de Justicia y
  Procedimientos Administrativos" included.
  Evidence. Suite `evals/golden/golden_mx_states6_v1.jsonl` (13 ai-draft cases: homicide, the lease contract,
  marriage age and alimentos in both states with the other's articles as distractors, an exact identifier, a
  cross-lingual case, a refusal for Nayarit and two for Mexico City): retrieval-only
  `golden-20261207T193029Z-adr100-mx-states6-retrieval-v2` recall 7/10, leakage 0, refusals 3/3 at the gate; full
  `golden-20261207T193645Z-adr100-mx-states6-full-v2` (gemma4:26b): answered 7 of 10, refusals 3/3, citation
  precision 1.00, gold cited 6/7, regenerations 0, leakage 0. The false refusals are tau-gate refusals (Nayarit's
  homicide and lease definitions, the cross-lingual case; the lease gold at rank 2): the short-unit pattern of
  ADR-022/097/098, left as is (ADR-033's overfitting rule). FOUND BY READING: ge5-006 (marriage age in Nayarit) was
  answered from art. 93 (the written request to marry), not art. 144 ("dieciocho años"), which is never retrieved:
  grounded, incomplete for a lawyer. Regression, retrieval-only, case by case against ADR-098's runs
  (`golden-20261207T1914..-1921..Z-adr100-regress-*`): all 12 suites identical (the re-seeded Nayarit units are only
  visible in Nayarit sessions). tau re-checked on probe set v3 (`tau-20261207T194034Z`): identical rates (AUC 0.903,
  87.1 % covered answered, 68.2 % absent refused); 0.58 kept (record updated by hand); doctor 60/61 (CONST_ZAC's
  source, as before).
  Consequences: (+) 16 documents (287 in all); repealed wording quoted in Morelos' notes never becomes citable text;
  (-) all cases ai-draft; Mexico City sessions still see federal law only; Morelos' "Última Reforma" header says
  "Texto Original" in several files that carry reforms, so those versions are labelled with the download date.
  Pending: a person reviews both sites' terms of use and the version dates; lawyer review of the 13 cases (ge5-006);
  Mexico City through the inbox.

- ADR-101 (Accepted 2026-12-08, at the owner's message "en inbox ya están los códigos y constitución de cdmx"; the
  preparation and the cases decided by Claude under the owner's delegation): Mexico City's Constitution and five codes
  are loaded from official PDFs a person placed in the inbox, read under a declared preparation.
  Context: ADR-095 and ADR-100 recorded that Mexico City's official sources refuse automation (the Consejería's
  robots.txt disallows `/images/`, the Congress' host fails its TLS check). ADR-100's option C was for a person to bring
  the files. The owner downloaded six PDFs of the Consejería Jurídica y de Servicios Legales and placed them in
  `data/corpus/inbox/`; the program downloaded nothing from that site. Options for the texts: (A) the PDFs as Docling
  reads them; (B) a declared preparation of line breaks and headings only, as for Morelos and Nayarit; (C) the PDFs'
  text layer (rejected: the Fiscal code's text layer has no spaces between words). Decision: B, as `cdmx`
  (scripts/prep_mx_state_text.py, MANIFEST.md). Its rules: the Consejería's page header dropped, and a code's own title
  printed again on its table pages (the Código Fiscal 38 times, sometimes inside a sentence of the predial tariff; the
  Código Penal too) kept only once; headings without ".-" ("ARTÍCULO 4 PRINCIPIOS DE INTERPRETACIÓN", "ARTICULO 80" with
  its text on the next line) or glued to a division, a reform note or the previous sentence put on their own line;
  "ARTÍCULOS TRANSITORIOS" read as "TRANSITORIOS", and after the editor's note each decree's date line or
  "TRANSITORIOS DEL DECRETO ..." heading opens its own block (without it, the Civil Code's art. 5 swallowed ~127 000
  characters of transitorios). Compared word by word with the Docling text: only those lines change. Loaded (live
  generation, chunker v5, see ADR-102): CONST_CDMX 611 chunks, CC_CDMX 3 777, CPC_CDMX 1 705, CP_CDMX 1 140, CF_CDMX
  1 847, CETICA_CDMX 80; every printed article read (CC 3 071, CPC 1 077, CP 365, CONST 71, CF 504, CETICA 24). All six
  are inbox-only. The citation grammar names them ("Código Civil para el Distrito Federal", "... de la Ciudad de
  México", "CDMX", "D.F."). CP_CDMX, loaded hours before and cited by nothing, was deleted as an explicit superuser
  step and loaded again once its page titles were found (as ADR-096/100). Not delivered by the owner, so not loaded:
  the electoral code and the administrative procedure law. The Código Fiscal's 582 image pages (catastral block tables
  inside transitorios, no text layer) are not read; Docling took 4.3 h on it.
  Evidence. Suite `evals/golden/golden_mx_states7_v1.jsonl` (13 ai-draft cases: daño moral, lease, marriage age,
  homicide, theft, the Constitution's right to a dignified life, the claim in civil procedure, the ethics code, the
  predial tax, an exact identifier, a cross-lingual case, two refusals). Retrieval-only on generation 4 before ADR-102
  (`golden-20261208T005858Z-adr102-before-mx-states7-retrieval`): recall 7/10; on generation 8
  (`golden-20261208T020242Z-adr102-gen8-golden_mx_states7_v1`, with the Código Fiscal): 10/11, leakage 0. Full run
  `golden-20261208T022019Z-adr102-gen8-full-golden_mx_states7_v1` (gemma4:26b): answered 10 of 11, refusals 3/3
  (`gc1-011`, `gc1-012` and states6's `ge5-013` pass the τ gate on the Código Fiscal's fees and fines for transit and
  public spaces, and the model declines: refused by the system, never answered), citation precision 1.00, gold cited
  9/10, regenerations 0, leakage 0. The cross-lingual case is gate-refused; `gc1-007` (filing a claim) is answered from
  art. 980, not 255. States6's `ge5-012` (predial tariff), written as a refusal by ADR-100, was re-pointed to CF art. 130
  fracción I, the tariff table, which is never retrieved (the caput is, at rank 1 in `gc1-013`); a lawyer may credit it.
  Consequences: (+) a CDMX session now stacks the city's own law; (−) every case ai-draft; the electoral and
  administrative branches have no city law; the Código Fiscal's tariff tables parse as deep nested units with `-DUPn`
  parts, and its catastral tables are unread; a reform is seen only when a person brings the new PDF. Pending: a person
  reviews the Consejería's terms of use and the version dates; lawyer review of the 13 cases and of `ge5-012`.

- ADR-102 (Accepted 2026-12-08, at the owner's request "arregla también lo de los artículos derogados", after
  Claude reported the defect found while loading Mexico City; the rules and the rebuild decided by Claude under the
  owner's delegation): A node is repealed by its own text only, not by a note after its text or a word that mentions
  repeal. Built as chunker v5, index generation 8, rebuilt from sources and trees, with vectors reused.
  Context: CDMX's golden case on daño moral (art. 1916) could not be retrieved: the article was stored as repealed
  because the line "(DEROGADO ÚLTIMO PÁRRAFO, G.O. 19 DE MAYO DE 2006)" sits inside it. The MX grammar marked a whole
  node not current when ANY of its lines matched a derogation pattern, and every unit under it went too (the chunker's
  is_current is the AND of its chain): CPEUM art. 3 (education) and all its fracciones were hidden by "Párrafo
  tercero. Se deroga.". The same compilations print the note BEFORE the item it annotates, so a note after an
  article's text usually belongs to the next one. The reverse also held: an article whose whole text is "ARTICULO
  152.- (DEROGADO, G.O. 25 DE MAYO DE 2000)" was searched as law in force, because the pattern only looked at the line
  start or the line end. The US grammar hid any subsection whose text contained "repealed" or "inoperative" anywhere
  ("Amending and repealing.", "as repealed by", a sunset clause in force until 2029), and showed Texas sections whose
  own repeal ("Repealed by Acts 2025 ..., eff. September 1, 2025.") is printed after their text. Options: (A) leave
  it; (B) fix the grammar for future loads only (rejected: invariant 5, the live index would keep the old vigencia);
  (C) fix the grammar and rebuild the whole index as a new generation (ADR-006). Decision: C. Rules: a node is
  repealed when the rest of its opening line is the repeal ("II. Se deroga.", "VIII. (DEROGADA, ...)", "§ 2.
  Repealed.", "(c), (d) Repealed by Acts ..."), or when its first text line is, while it has no text yet ("Artículo
  611.-" / "Se deroga."); a note after its text repeals nothing; a "(DEROGADO, ...)" note is not live text; Texas'
  "Repealed by ..., eff. <date>" line after a section repeals that section from its date (`parse(..., today=)`: 53
  articles of the Code of Criminal Procedure repealed effective April 1, 2027 stay in force until then). Tests:
  `tests/ingestion/test_vigencia_own_text.py` (5).
  The rebuild: the existing tool re-read every law's source and stopped on 24 official PDFs (Docling, hours each) and
  on 18 laws approved from the federal index (not in the static registry). Added (`rebuild build|fill
  --tree-fallback`): a law whose source is not a local text that still hashes is rebuilt from its own tree, under the
  firm-document rule (same ids, same text, or it stops); and vectors are reused from the live generation when model,
  revision and embedded text are identical (the same text gives the same vector, checked bit for bit in ADR-095).
  Generation 8: 309 documents (25 from their trees) in 56 minutes, 376 093 chunks, 374 454 vectors reused; no text
  changed. The other differences are those ADR-097 announced for the next rebuild: the holographic-will articles stored
  as navigation (CCF 1555, CC_NL 1452, CC_BCS 1470, CC_QRO 1448, CONST_COAH 184, CPC_SIN 466) are now citable, and
  the breadcrumbs that index had cut regain their LIBRO (1 632 chunks re-embedded); 18 heading-only or navigation ids
  were replaced, none cited by any message, saved source, link or eval case. Effect on the vigencia of laws in force:
  Mexico, 2 730 chunks now repealed (their whole text is a derogation note) and 491 in force again (419 of them over
  25 words: CDMX art. 1916, CPEUM art. 3 and its fracciones, Hidalgo, Coahuila, Colima ...); United States, 605 in force
  again (437 over 25 words) and 12 repealed (Texas sections repealed in 2025 and 2026).
  Evidence. Retrieval-only, every suite on generation 8 against ADR-100's runs (`golden-20261208T0158..-0205..Z-
  adr102-gen8-*` vs `*-adr100-regress-*`): golden_v2, MX states 3, branches, federal codes, temporal and multi-issue
  identical case by case; in the other six only units next to an unchanged gold change (every gold at the same rank).
  τ (`tau-20261208T020925Z`, probe set v3): AUC 0.903, at 0.58 covered answered 87.1 % and absent refused 68.2 %, as
  before; 0.58 kept. Full main suite `golden-20261208T025408Z-adr102-gen8-full-golden_v2` vs
  `golden-20261201T180605Z-adr095-main-full`: recall, leakage 0, refusal accuracy, citation precision 1.00 equal;
  gd2-021 (cross-lingual) refused after a regeneration although its retrieved set and texts are identical in both
  runs (the replay records show the same context); refused again 3 of 3 (`...-adr102-gen8-gd2021-rep{1,2,3}`) AND on
  generation 4 re-activated for one run (`golden-20261208T030829Z-adr102-gen4-gd2021-check`), so ADR-102 is not the
  cause: same model digest, Ollama 0.40.13, prompts and validator unchanged since its last answer on 2026-12-01;
  the likely cause is the runtime's numeric variance with a different GPU memory layout (ADR-070 saw runs differ
  after a restart). It fails closed (a refusal, never a wrong answer); left for prompt-lab. Full pytest 2 476 passed.
  Consequences: (+) repealed text is no longer offered as law in force, and law in force is no longer hidden by a note
  about one of its paragraphs; (+) a grammar-only change now rebuilds in under an hour; (−) a note that announces the
  repeal of a whole chapter AFTER an article's text (Colima's "(DEROGADO CON LOS CAPÍTULOS Y ARTÍCULOS QUE LO
  INTEGRAN ...)") repeals nothing by itself; the next items carry their own notes; (−) a Texas section repealed on a
  future date turns repealed only when the law is next loaded or the index rebuilt; (−) the US Code's bracketed
  "[(4) Repealed. ...]" lines stay text of the previous unit. Pending: lawyer review of a sample of the flips; a
  watcher check that re-derives dated repeals when their date passes.

- ADR-103 (Accepted 2026-12-08, decided by Claude under the owner's delegation; closes ADR-099's pending check): The
  reform watcher holds a new version in which many articles carry another article's previous text; a person releases
  it with `--accept-moved KEY`.
  Context: in ADR-099 a stale cache handed 656 California Labor Code sections another section's text, the watcher
  ingested it as a reform, and nothing flagged it: citations would have shown the wrong section's law under the
  right number, which the validator (provenance) cannot see. Options: (A) rely on the per-source fixes (ADR-099's cache
  key) and nothing else; (B) compare units of the new and current versions and count units whose new text is
  another unit's old text; (C) the same per ARTICLE or SECTION, ignoring the heading ("§ 226.", "Artículo 47.-") and
  subdivision marks ("(a)"), because a shuffled extraction also changes how a section splits into subsections.
  Measured on every reform the watcher has recorded (16 changes, 15 laws): B finds 24 units in the corrupt California
  version (0.5 %), drowned among real changes, since most corrupt units came out as added/removed; C finds 648 of 2 636
  sections (24.6 %) there and 0 or 1 in every real reform (CPF, CCF, CCOM, CC_NL twice, CC_BC twice, CC_JAL, CONST_SIN,
  CP_SIN, LISR, CC_GTO: 1, AZ_LABOR). Decision: C. `app/ingestion/reform.py::moved` compares articles (the cite_id stem
  up to its ART/SEC/RULE/AMEND segment; a text under 60 characters, like "Se deroga.", never counts); the watcher
  parses and chunks the new text in memory before embedding anything (`Watcher._moved_gate`) and, when the count is
  at least `reform_moved_max` (10) and `reform_moved_max_share` (2 %) of the shared articles, records the check as
  `failed` with the count and three examples, writes nothing, and leaves an inbox file where it is (the exact bytes
  stay in `raw/history`, as for any change). A reform that really renumbers articles is released by a person with
  `python -m app.ingestion.watch --only KEY --accept-moved KEY`. Evidence: replaying the gate on the stored files,
  the corrupt `CA_LABOR_CODE-20261207-030403` is held ("648 of 2636 articles ..."), the official re-extraction
  `...-091914` goes on; 3 tests in `tests/test_reform_moved.py` (heading and marks ignored, short texts never
  counted; a version whose articles swapped texts held, its inbox file kept, released by `accept_moved`; a real reform
  not held); the existing watcher tests unchanged. No chunk, embedding, prompt or retrieval change (no golden run).
  Consequences: (+) the failure of ADR-099 now stops before the index; (−) a large real renumbering waits for a person
  (as it should: the lineage would mark it amended everywhere); (−) the check sees text moved between articles, not
  text corrupted in place (an article whose text is replaced by garbage or by text of no other article); the release
  of ADR-099's repair itself would have needed `--accept-moved` (179 articles return to their own text).

- ADR-104 (Rejected 2026-12-08 on measurement, decided by Claude under the owner's delegation): A list item is embedded with
  the sentence that introduces it (rag.md "lead-ins travel with what they introduce", pending since WS2).
  Context: ADR-092's gb1-002 ("¿cuándo procede el amparo indirecto?") misses because art. 107's caput is one line,
  "El amparo indirecto procede:", and the fracciones that answer carry no lead-in; the same holds for every list in the
  corpus (art. 47 LFT, "Son causas de rescisión ...:"). Options: (A) leave it; (B) glue to the EMBEDDED text of each unit
  the lead-ins of the body nodes above it, i.e. their own text when it ends in ":", last sentence only, at most
  `LEADIN_MAX_CHARS` (400); `text` stays the exact slice (quotations and citations unchanged), a caput unit never
  repeats its own lead-in; (C) also the lexical arm (the tsvector reads `text`, so it would need a second column).
  Decision pending the measurement: B as chunker v6 (`app/ingestion/chunker.py::lead_in`), built as index generation
  9 with vectors reused where the embedded text is identical; kept only if no golden case gets worse (ADR-006).
  Measured 2026-12-08: generation 9 built in 77 min (310 documents, same ids and texts, 39 294 of 377 939 vectors
  re-embedded: about 10 % of units sit under a lead-in ending in ":"). Retrieval-only, the 14 suites against
  generation 8 (`golden-20261208T0605..-0613..Z-adr104-gen9-*` vs `...-adr102-gen8-*`), case by case: gold rank
  better in 4 (gd2-018 3 -> 2, gu1-009 3 -> 2, gb1-010 4 -> 2, ge1-002 2 -> 1), worse in 3 (gf1-005 1 -> lost,
  gb1-011 5 -> lost, ge3-003 2 -> 4); recall branches 0.84 -> 0.79, federal codes 0.89 -> 0.78, every other suite
  equal; leakage 0 everywhere; char precision down in 6 suites, up in 4. The case that motivated it, gb1-002, retrieves
  the same five units on both (the amparo fracciones do not reach the top 5 either way). Rejected under ADR-006's rule
  (no case worse): rolled back to generation 8, the code kept as a commit and its revert (3f7a625, 1c06ed6),
  generation 9 kept retired for a re-test. Reading: the lead-in adds the same sentence to every item of a list, which
  pulls the items toward each other and toward the question's general wording; it helps a question phrased like
  the lead-in and hurts one aimed at a specific item (gf1-005's CNPP art. 113 caput was displaced by its own fracción
  I). Pending: a re-test on lawyer-written cases; the lead-in on the lexical arm only (option C), measured apart.

- ADR-105 (Accepted 2026-12-08, decided by Claude under the owner's delegation; closes ADR-102's pending check): The
  doctor warns when a dated repeal has taken effect since its law was parsed.
  Context: ADR-102 reads Texas' "Repealed by Acts ..., eff. <date>" at parse time, so 53 articles of the Code of
  Criminal Procedure repealed from April 1, 2027 are in force today and stay "in force" in the live index after that
  date until the law is parsed again. Options: (A) a person remembers; (B) the watcher re-ingests the law on the date
  (the text is identical, so the checksum refuses it, and a new version for a date is not a reform); (C) the doctor
  scans the live US units still marked current for such a line whose date has passed and says what to run. Decision:
  C. `app/doctor.py::check_dated_repeals` (active generation, live documents, `normalizer_us.repeal_date`, renamed
  from `_repeal_date` to share it); the remedy is an index rebuild, which re-parses each law with today's date
  (ADR-006). Evidence: on the live corpus PASS today; with the date set to 2027-04-02, WARN "TX_CRIMPROC 52" (52 units:
  the repealed articles' units that hold the line); a DB test ingests a section repealed from 2099 (PASS now, WARN on
  2099-04-01). Consequences: (+) the date cannot pass unnoticed by whoever runs the doctor (dev-up runs it at every
  start); (−) only the Texas form is read; a repeal with a date written otherwise is not seen.

- ADR-106 (Accepted 2026-12-08, at the owner's request "haz las correcciones menores de los estados"; the rules and the
  route decided by Claude under the owner's delegation): The MX grammar reads compound article suffixes, headings
  without a period and Nuevo León's suspension notes; a grammar fix reaches a live law as a NEW version through the
  inbox (`watch --reparse KEY`), and a new version reuses the vectors of unchanged text. Closes ADR-087's "SE SUSPENDE
  LA VIGENCIA" item, ADR-098's stray period in five live texts and ADR-097's Sonora page headers.
  Context: an audit of every loaded MX text, parsed with the code before and after (node lists compared per
  document), found headings the grammar did not read, so their text stayed inside the previous article or became a
  loose paragraph under a chapter: compound suffixes ("Artículo 1720 Bis 1.-", "Bis A.", "160 Quinquies", Sextus,
  Septies, Septimus, Octies, Octavus, Nonies, Decies, Undecies, Duodecies, and the misprints "BlS", "Cuarter",
  "Quinquiés"); headings without a period ("Artículo 13 El Gobierno ..."); "Artículo. 520.-" (ADR-098's stray period,
  live in CC_COL, CC_JAL, CC_QRO, CC_YUC, CE_CHIS); and Nuevo León's "(SE SUSPENDE LA VIGENCIA, ...)", which left
  art. 2372 in force, while "(DEROGADA LA SUSPENSIÓN ...)" repealed arts. 2348 and 2373, which are in force. In the
  State of Mexico's book-numbered codes a suffix after "4.146" was dropped and the article read as "Artículo 4" (11
  false duplicates). Options: (A) fix the grammar for future versions only (the live text stays wrong until each
  state's next reform, years for some); (B) an index rebuild (ADR-006) (rejected: it would change the text behind
  existing cite_ids, invariant 3); (C) the ADR-063/067/078 route for every affected law: its own stored source dropped
  in the inbox and ingested as a new version when today's grammar reads it differently. Decision: C, with two tools.
  (1) `watch --reparse KEY`: for an inbox file only, skips the two "unchanged" checks, parses and chunks in memory and
  ingests only if the units differ (stem without version, text, vigencia, navigation; else `unchanged`, "reparse:
  today's grammar reads the same units"); the version keeps the label base and `valid_from` of the version in use
  (same legal text) with an `r<time>` suffix; the ADR-103 gate still applies. (2) `ingest_document` reuses the vector
  of the version in use when model, revision and embedded text are identical (`IngestStats.vectors_reused`), so a
  re-parse costs minutes, not hours. Grammar rules (`normalizer_mx.py`): a heading without a period opens an article
  only before sentence text of four words or more that starts with a capital and is no suffix word, and never before a
  word followed by ".-" (references, ordinals and table cells stay text); the suspension note is a leading note that
  marks its node not in force, "DEROGADA LA SUSPENSIÓN" does not repeal.
  Evidence. Audit: 91 documents read differently, 877 articles become their own units, 39 old labels disappear (each
  a false "Artículo N" for a suffixed or book-numbered article, e.g. CC_MEX "Artículo 4" for 4.146 Octies), 2
  vigencia flips (CC_NL 2348, 2373 in force again), 2372 now suspended. Re-parse: 96 versions ingested (3 + 93,
  0 failed, 0 held by ADR-103), ~99 % of vectors reused (most laws 10-45 s; the five PDFs through Docling, CC_BC 589 s);
  non-navigation text per document preserved (-0.01 % to +0.10 %: whitespace at new unit edges), navigation unchanged;
  the large lineages are split parts merged into articles (CP_YUC removed 325 / added 40: "LSEGUNDO-TVIGESIMO-CX-PARRn"
  paragraphs became arts. 243 Bis 1-14 and others). 95 eval ids re-pointed through the lineage (all `unchanged`, 0
  stuck). Retrieval-only, the 14 suites against generation 8 (`golden-20261208T1051..-1102..Z-adr106-*` vs
  `*-adr102-gen8-*`), case by case ignoring version suffixes: 8 identical; in 7 cases a neighbouring unit becomes a
  suffixed article, every gold at the same rank; gd2-006's gold now at rank 2 (missed before). τ
  (`tau-20261208T110526Z`, probe set v3): identical rates, 0.58 kept; doctor 61/61; 5 grammar tests
  (`tests/ingestion/test_headings_adr106.py`) and 2 watcher/store tests (`tests/test_reform_moved.py`). Sonora: the
  `page-headers` dry run on CC_SON now drops 0 lines (the doubled-title check compares letters only), so ADR-097's
  item was a false alarm.
  Consequences: (+) about 900 articles citable as themselves; the suspended NL article no longer answers as law in
  force; (−) CC_CAMP was re-parsed before the label rule and carries the load date ("2026.12.08") as its label (cite_ids
  are immutable, so it stays); hyphenated numbers ("Artículo 449-1.-", CDMX Código Fiscal) are not read yet and stay
  `-DUP` units. Pending: hyphenated article numbers; lawyer review of the suspension reading.

- ADR-107 (Accepted 2026-12-08, at the owner's request "arregla también los números con guion"; decided by Claude under
  the owner's delegation; closes ADR-106's pending hyphenated numbers): A hyphenated article number is its own article,
  with the hyphen written "H" in its token.
  Context: "ARTÍCULO 449-1.- El Procedimiento de e-Revocación ..." was read as art. 449 followed by the text "1.- El
  ...", so every hyphenated article became a `-DUPn` duplicate of its base article, citable only under a meaningless
  id and named "Artículo 449". Where: Mexico City's Código Fiscal (449-1 to 449-21 and others), Coahuila's Civil Code
  (195-1 to 195-6, 385-1 to 385-16, 3587-n), Durango's Civil Code (34-n, 286-n, 304-1, 306-n, 318-n), Campeche's
  Constitution (82-1, 82-2), Civil Code (426-6, 426-7) and electoral law (290-1 to 290-10), and the federal LFPCA
  (58-1 to 58-30, the juicio en línea and sumario rules; found in its stored chunks, its source is a PDF). Options for
  the token: (A) "449-1" -> `ART4491` (collides with a real art. 4491); (B) `ART449H1`, the rule US numbers already
  follow (ADR-096); (C) `ART449D1` (a new convention). Decision: B. `normalizer_mx._ARTICLE` reads "-<digits>" after
  the number only when the heading's own period or ".-" follows ("15-A" stays a letter suffix, a range "10-15 y 18"
  inside text is not a heading); the citation grammar (`app/corpus/verify.py`) reads "artículo 449-1" and resolves it
  to `...-ART449H1`. Applied by the ADR-106 route: the seven laws' own sources through the inbox with `--reparse`.
  Evidence: audit of every live MX text source, old vs new grammar: exactly six texts change (CF_CDMX 34, CC_COAH 47,
  CC_DGO 16, CE_CAMP 10, CONST_CAMP 2, CC_CAMP 2 articles become their own units, each replacing a false duplicate),
  plus LFPCA; three vigencia readings change, all now right (CC_CAMP art. 426 "DEROGADO." and CC_COAH art. 385
  "(DEROGADO ...)" are repealed, CONST_CAMP art. 82 is in force; before, the label was shared with duplicates of the
  other kind). Re-parse: 7 versions, 0 failed, 0 held by ADR-103, 14 138 of 14 322 vectors reused; lineage removed =
  added per law (the duplicate ids become the numbered ones). 11 eval ids re-pointed (`unchanged`, 0 stuck).
  Retrieval-only, the 14 suites (`golden-20261208T1708..-1719..Z-adr107-*` vs `*-adr106-*`): every case identical.
  τ (`tau-20261208T172110Z`) identical, 0.58 kept; doctor 61/61; tests `tests/ingestion/test_hyphen_numbers_adr107.py`
  (headings, token, a letter suffix and a range untouched, the citation grammar).
  Consequences: (+) about 140 articles citable by their own number; (−) the citation grammar now reads "10-15" in a
  brief as article 10-15 (reported as not found where no such article exists) instead of art. 10; Spanish statutes
  write ranges as "10 a 15", so this is rare.

- ADR-108 (Accepted 2026-12-08, at the owner's request "continúa con los ADRs pendientes"; decided by Claude under the
  owner's delegation; closes ADR-102's "[(4) Repealed. ...]" item and ADR-095's flattened Texas "Sec. N." item):
  Three US structure defects are fixed and the affected laws re-parsed as new versions (the ADR-106 route).
  Context and decisions: (1) the United States Code keeps a repealed or transferred subdivision as a bracketed line,
  "[(4) Repealed. Pub. L. 116-94, ...]", "[(b) Transferred]", "[(v), (w) Repealed. ...]". It was text of the previous
  unit, so it was shown as law in force inside it, and the subdivisions after it hung from the wrong parent (26 U.S.C.
  § 416(i)(1) "Key employee" sat under (g) as a second "(1)"). `normalizer_us._BRACKET_SUB`: a bracket that opens with
  a marker AND says Repealed / Transferred / Omitted opens that unit, not current; a state code's "[one or more ...]"
  form blank stays text. (2) Texas chapters numbered with a letter: `scripts/extract_us_statutes.py` converted
  "Sec. 20.02." to "§ 20.02." but not "Sec. 20A.02.", so whole chapters (Penal Code ch. 20A, trafficking of persons;
  Business and Commerce ch. 2A, UCC leases; Civil Practice ch. 14A ...) were text of the section before them, cited
  as "Texas Penal Code, , Title 5, Paragraph(4)". `_TX_SEC` now takes "20A.02". The official zips are kept
  (data/corpus/raw/tx), so each code was re-extracted: the old extractor reproduces every stored text byte for byte,
  the new one changes only those lines (TX_PENAL 23, TX_BUSCOM 241, TX_CIVPRAC 321, TX_FAMILY 7, TX_TAX 26); raw
  texts and SHA256SUMS updated. (3) An article of Texas' Code of Criminal Procedure is divided into "Sec. 1.",
  "Sec. 2." ...; they were text, so "(b)" of Sec. 2 and "(b)" of Sec. 9 collided into `-DUPn` ids whose citation did
  not name the section. Inside an "Art." article such a line now opens a division typed `parrafo` ("Art. 11.071,
  Sec. 2"), like a Mexican apartado (ADR-023), between the article and its subsections; outside one it stays text.
  Options weighed for (3): in the extractor (rejected: "Art. 11.071, § 2" would need a new section form in the
  grammar) or in the grammar (chosen). The remaining `-DUP` ids of TX_CRIMPROC (604 chunks) are articles Texas prints
  twice, each version in force for its own period, as in Illinois (ADR-096): left as is.
  Evidence: audit of the 86 live US sources, old vs new grammar: only US_IRC (+141 units, 33 mis-nested paths gone),
  US_CRIMES (+5), US_APA (+1) and TX_CRIMPROC (+1 284 / −920 paths) change, 0 vigencia flips of existing units.
  Re-parse: 9 versions, 0 failed, 0 held by ADR-103 (US_IRC: amended 86, removed 28, added 108; TX_CRIMPROC: amended
  26, removed 413, added 373; TX_CIVPRAC removed 301 / added 282; TX_BUSCOM 295 / 236), most vectors reused (US_IRC
  9 946 of 10 140). 8 eval ids re-pointed through the lineage; gu1-015's gold (art. 38.22's (a) and (b), lineage
  `removed`) re-pointed by hand to `ART38P22-SEC2`, whose text holds both (the chunker merged the two short items
  into their section). Retrieval-only, 14 suites, after the federal laws (`golden-20261208T1818..-1829..Z-adr108-*`
  vs `*-adr107-*`) and after Texas (`golden-20261208T1840..-1850..Z-adr108b-*` vs `*-adr108-*`): every case
  identical except gu1-017 (a Nevada refusal, still refused, federal units reordered) and gu1-015 (gold rank 4 -> 3).
  τ (`tau-20261208T185400Z`) identical, 0.58 kept; doctor 61/61; tests `tests/ingestion/test_bracketed_repeals_adr108.py`.
  Consequences: (+) repealed US Code text is no longer shown as in force; Texas trafficking, UCC-leases and other
  letter chapters are citable by section; Texas CCP citations name their section; (−) a Texas CCP "Sec." division is
  not a context unit of its own (a hit still expands to its whole article, as before); "Tex. Code Crim. Proc.
  art. 11.071" in a brief also yields an unnamed Mexican-style reference (pre-existing, seen while checking).

- ADR-109 (Accepted 2026-12-09, at the owner's request "sí, sigue con el trabajo de prompts"; decided by Claude under the
  owner's delegation): The US coverage refusals and gd2-021 are worked on at their causes: five grammar defects, one
  validator rule, one rendering rule and one prompt version, each measured; `conversar@v2` is adopted.
  Context: ADR-095/096 left the US answer rate as the weak point (regenerations 0.20-0.35, most refusals on coverage)
  and gd2-021 (cross-lingual, LFT art. 47) refused since ADR-102 with an identical context. Reading the refused
  attempts found causes in code, not in the model: (1) the validator cut a sentence at "U.S.", "U.S.C.", "Fed.",
  "Civ.", "Proc.", "Tex." ..., so "(29 U.S.C. § 206)" left a half-sentence uncited; (2) Docling's list marker before a
  fracción ("- XIV Bis. La falta de documentos ...", LFT art. 47; CPEUM 123-A-XXII Bis, 123-B-XIII bis; LFT 132; CNPP; 22
  state texts) hid the fracción, whose text was stored inside the one before it; lower-case "bis"/"ter" and "Quáter"
  were not read as fracción suffixes; "VIII.- DEROGADA. P.O. ..." was not read as the line's repeal; live closing
  paragraphs after a repealed LAST item were hidden with it; (3) typed records (ADR-033) put a law record's citations
  after its last sentence only, so a two-sentence record left its first sentence uncited (gd2-021); (4) a
  reading-order window already in the text layer's order ("Artículo 326 (sic)", Nuevo León's Code of Civil Procedure)
  was "repaired" 200 times with no change. Options: (A) a prompt change alone; (B) fix each cause in code, then measure
  a prompt version on top; (C) relax coverage (rejected: ADR-015). Decision: B.
  Built: `_US_ABBREV` in the sentence splitter (a single initial ends a sentence only before a digit: "Fed. R. Civ. P.
  56"); the fracción rules in `normalizer_mx.py` (the marker is dropped only before a fracción's own shape; never before a
  letter suffix: "- I I. ." is Nayarit's fake bold); the citation grammar reads "fracción XIV Bis"; typed records
  repeat a law record's citations after each of its sentences; `reading_order` reports a window it cannot change once.
  `workflow/conversar@v2`: three lines (each list item carries its own citation; no uncited introduction, transition or
  summary sentences; only ids from `cite_id`/`also` go inside a citation, the `cita` attribute is a name to read).
  Evidence. Validator: replaying every stored attempt changes exactly gs1-015#1 (rejected only for "(29 U.S.C. |
  Section 206)", now grounded) and one uncovered flag of gu1-003#1 (still rejected for an invented id). Prompt A/B on
  the 12 conversar suites (197 ai-draft cases, gemma4:26b, `golden-*-adr109-v1-*` vs `golden-*-adr109-v2-*`): false
  refusal US branches 4/16 -> 2/16, US states 4/19 -> 3/19, every Mexican suite equal except states6 (ge5-006, answered
  before from art. 93 instead of art. 144, now declined); 3 cases better, 1 worse (McNemar p = 0.63: noise level, no
  gain claimed); citation precision 1.00 and leakage 0 in every suite; regenerations lower in 6 suites, higher in 1
  (branches 0 -> 1); gold cited up in 5 suites. Adopted for that reason: no hard gate moved and the coverage failures
  it targets fell. Data: the grammar reached the live laws by the ADR-106 route (`watch --reparse`, each law's own
  stored source): 93 MX laws re-read, 51 new versions (46 of 72 text sources, 5 of 21 PDFs: CFF, CNPP, CONST_SIN, LISR,
  LIVA), 42 unchanged, 0 held by ADR-103, vectors reused where the embedded text is identical. 74 eval ids re-pointed
  through the lineage; CPEUM 123-A-XXII and 123-B-XIII (amended: their "bis" fracciones now stand alone) re-pointed by
  hand. Retrieval-only, 14 suites (`golden-20261209T0333..-0345..Z-adr109-reparse-*` vs `*-adr108b-*`), case by case:
  identical except gd2-025 (historical session: both identical LFT versions are shown, gold rank 1 -> 2), ge4-009 (gold
  5 -> 4) and neighbouring units in 5 cases; every rate equal. FOUND BY THE RUN: the LFT and CPEUM versions re-parsed
  took their validity start from their own headers ("Última reforma publicada DOF 14-05-2026", "07-10-2026"), as ADR-067
  did for the CCF, so dated sessions after those dates now see them (gt-002, gt-003); a person should confirm both
  dates (ADR-050). Full golden_v2 (`golden-20261209T044547Z-adr109-golden_v2-full` vs `golden-20261208T025408Z-adr102-gen8-full-golden_v2`): false refusal 1/22 (gd2-024, as before), refusal accuracy, citation precision 1.00 and leakage 0 unchanged; gd2-021 is now answered (LFT art. 47 with fracc. XIV Bis cited on its own); every other case has the same outcome. τ (`tau-20261209T044937Z`, probe set v3): AUC 0.905, at 0.58 covered answered 88.2 % (87.1 %) and absent refused 68.2 %; 0.58 kept (record updated by hand); doctor 62/62; pytest 2 513 passed.
  Consequences: (+) the audit of the 72 text sources found 534 nodes added and 465 gone (fracciones that were text of another unit now stand alone); US citations no longer split
  sentences; (−) all cases ai-draft; the prompt gain is within noise.

- ADR-110 (Accepted 2026-12-09, at the owner's request "sí, haz las tres opciones" (load Chihuahua and Oaxaca, complete
  BC, GTO, JAL, MICH and NL by branch, retry Veracruz and San Luis Potosí); sources decided by Claude under the owner's
  delegation): 45 state laws by branch from official sources: the remaining branches of the first five states,
  Chihuahua and Veracruz; Oaxaca and San Luis Potosí are not loaded.
  Context: ADR-053 loaded only the civil codes of BC, GTO, JAL, MICH and NL; Chihuahua had no sources and Veracruz's
  site was down (ADR-097). Options per source: the Congress' own file (taken), copies elsewhere (rejected, ADR-053),
  an outdated official compilation (rejected below). Decision: 45 documents into the live generation (same embedder,
  chunker version and thresholds; 36 135 chunks, 0 over the window): NL, GTO, JAL, BC, MICH 6 each (constitution,
  penal, civil procedure, fiscal, electoral, administrative procedure), Chihuahua 8 (with its civil code and Código de
  Procedimientos Familiares), Veracruz 7 (with its civil code). Sources, rules and limits: data/corpus/MANIFEST.md.
  Found while loading and handled: (1) declared preparation `glued-articles`: a heading Docling glued after a
  division name, a reform note or a repealed article starts its own line, never after a word that introduces a
  cross-reference (12 texts); `leading-notes` on four Guanajuato texts; (2) Veracruz: Docling glued arts. 2-9 of its
  Code of Civil Procedure into one list item, so the seven texts are read from the PDF's text layer with the
  declared preparation `veracruz` (the Congress' page header kept once; headings without ".-" on their own line; only
  the header and the punctuation of four "TRANSITORIOS." change, compared word by word); (3) Jalisco's Code of Civil
  Procedure PDF has a broken text encoding: the official .doc of the same version was used (BCS precedent); (4) the
  citation grammar names the 45 laws with their state (Baja California never matches Baja California Sur; the five
  civil codes keep their earlier names; "Código de Justicia Administrativa", Baja California's "Ley del Procedimiento
  para los Actos de la Administración Pública"); (5) three seeds failed on a transient local socket error of the
  embedding server (Windows `bind`) and were re-run. Chihuahua's congress robots.txt allows `*` but names AI crawlers
  (GPTBot, ChatGPT-User, ...) as disallowed: the reader's generic agent is none of them; flagged for a person's
  review of the site's terms. Oaxaca: its Congress does not answer; the Cámara de Diputados' library copy of its
  Constitution is cotejada to Decreto 265 (P.O. 8-08-1998, "Aviso Legal - Diciembre 2000"): loading it as current law
  would make outdated text citable as in force, which the validator cannot see; not loaded. San Luis Potosí still
  refuses connections. Sessions there see federal law only.
  Evidence. Suite `evals/golden/golden_mx_states8_v1.jsonl` (16 ai-draft cases: homicide in all seven states with the
  others' articles as distractors, lease and marriage age in Chihuahua and Veracruz, a constitution lookup, an exact
  identifier, a cross-lingual case, refusals for Oaxaca and San Luis Potosí): retrieval-only
  `golden-20261209T040858Z-adr110-mx-states8-retrieval` recall 10/14, leakage 0, distractor rate 0, refusals 2/2 at
  the gate; the misses are the one-line homicide definitions out-ranked by longer articles of the same code (the
  short-unit pattern of ADR-096/097). Full run `golden-20261209T041936Z-adr110-mx-states8-full` (gemma4:26b): answered 11 of 14, refusals 2/2, citation precision 1.00, gold cited 8/11, regenerations 1/16, leakage 0; the 3 false refusals are τ-gate refusals (ge6-001 Nuevo León homicide, gold rank 5; ge6-011 Veracruz marriage age, gold rank 2, CCF art. 148 first; ge6-014 the cross-lingual case, gold not retrieved). Regression, retrieval-only, the 14 suites after the load vs after the re-parse (`golden-20261209T05..Z-adr110-regress-*` vs `*-adr109-reparse-*`): recall, leakage 0 and distractor rate equal in every suite; only units of the new laws enter the contexts of NL, GTO, JAL, BC, MICH and VER sessions (gs1-010: Jalisco gold rank 1 -> 2 behind CPJAL art. 102, a same-subject competitor); no other session changes.
  Consequences: (+) 45 documents (338 laws in force in all); (−) all cases ai-draft; most texts are inbox-only (a declared
  preparation or a file name that changes per reform); Michoacán's site is http only. Pending: a person reviews each
  site's terms of use (Chihuahua above) and the version dates; lawyer review of the 16 cases; Oaxaca and San Luis
  Potosí when their sites answer, or through the inbox.

- ADR-111 (Accepted 2026-12-09 for the report, at the owner's question "cómo te aseguras de mantener actualizados todos los
  códigos y constituciones" and request "haz el reporte de actualización y planea cómo agregar todos los estados de México que
  puedas"; the plan for automation is Proposed, phase by phase): The corpus reports, law by law, whether a reform reaches it by
  itself or only when a person brings the file, and the Mexican states are moved to the automatic side in measured phases.
  Context: the watcher (ADR-017) follows 114 of 338 laws on its own (92 fixed URLs, 18 approved from the federal index, 3
  listings, California); the other 224 are `inbox_only`: of the 139 Mexican ones, 0 has a `source_url` in the registry (the
  official addresses live only in MANIFEST.md prose), so the canary cannot even check that they still exist, and 231 of 338
  laws have no known validity date. Nothing told an operator which laws were stale, and a state reform is seen only if a
  person drops the new PDF. Options: (A) leave it, MANIFEST.md as the record; (B) a read-only report from the registry,
  `documents` and `source_checks`, exit 1 when an automatic source fails or is not checked; (C) B plus automation phases.
  Decision: B now, C as a plan. `python -m app.ingestion.freshness [--out f.md] [--json f.json] [--country MX]`
  (`app/ingestion/freshness.py`, 3 tests in `tests/test_freshness.py`): mode per law (url / listing / leginfo / approved /
  manual), status (ok / stale / failing / never / manual), counts per jurisdiction, manual laws loaded for >= N days, and how
  many have no validity date. First run 2026-12-09: 338 laws, 114 automatic (104 checked within 3 days; the 10 "never" are
  ADR-110's NL and Chihuahua laws, not yet visited by the watcher), 224 manual (MX 139 across 22 jurisdictions; US 74 of 75
  non-California laws), 0 failing.
  Plan C (Mexican states; each phase measured on its own, none changes the chunker or a prompt, so no golden run; the check
  for each law is that today's file run through the new route gives `unchanged` against the live version):
  Phase 1, declared preparation in the registry. Why 139 are manual: most need a declared preparation (`prep_mx_state_text`:
  `glued-articles`, `page-headers`, `nayarit`, `morelos`, `ojp-front`, ...) that the watcher does not apply, not an absent URL.
  Add `CorpusDoc.prep` (closed list of rule names) and `source_url` for these laws; the watcher applies the same functions
  after reading the file. Fixed-name sources first: Durango 7, Nayarit 7, Morelos 9, Coahuila 2, Nuevo León 2, Chihuahua 2,
  Chiapas 5, Guerrero 2 (about 36 laws). Acceptance: `watch --only KEY --dry-run` reports `unchanged` on the live text.
  Phase 2, listings (ADR-066/069 pattern): sources that publish a new file name per reform: Quintana Roo 6, Veracruz 7,
  Michoacán 7, Colima 7 (the page's own `plantilla_datos.php` service, authorized 2026-12-01), Tabasco 7, Puebla 7 (OJP),
  Yucatán 10, and the other laws of Baja California 6, Guanajuato 6 and Jalisco 6, which already have a listing for the civil
  code (about 60 laws). A page with no matching link is a layout failure, never a fetch of the old file.
  Phase 3, Word sources (Baja California Sur 7, Sonora 8, Tamaulipas 7, the Jalisco and San Luis Potosí .doc): the watcher reads
  .docx with the standard library as for firm documents (ADR-025) and .doc through LibreOffice when present (about 25 laws).
  Phase 4, detect-only: where robots.txt allows reading a listing but the text needs a person (Mexico City, whose
  Consejería disallows the PDF folder; Tijuana, León, Mérida; Oaxaca and San Luis Potosí when their sites answer), the canary
  reports "a newer file is listed" and the freshness report shows the law as manual with that signal; ingestion stays manual
  (never evaded). Mexico City and Mérida (anti-bot) stay fully manual.
  Rules for every phase: same robots.txt, one request per source, a block recorded and never evaded (ADR-017); a new version
  goes through the ADR-103 gate; the cite_id of an existing unit is never changed (invariant 3), so a grammar-only difference
  is a `--reparse` version (ADR-106); eval ids are re-pointed through the lineage when a law moves to a new version.
  Consequences: (+) a state reform is seen within a day for about 120 of the 139 manual Mexican laws if all phases land; the
  operator has one page to read; (-) each source's file name, listing and terms of use must be checked by a person; unknown
  validity dates remain (231), which the report now counts. Tripwire: a law whose automatic check has not succeeded for
  `--stale-days` (3) makes the report exit 1. Pending: phase 1 to 4; wiring the report into `dev-up.ps1 -WatchReforms` and
  the doctor; the 10 never-visited laws of ADR-110 at the next watcher run.

- ADR-112 (Accepted 2026-12-09, at the owner's request "terminar San Luis Potosí primero", after the owner placed eight
  official files in the inbox; the preparation and the cases decided by Claude under the owner's delegation): San Luis
  Potosí's Constitution and six codes are loaded from official files a person brought through the inbox.
  Context: ADR-097/110 recorded that congresoslp.gob.mx refuses connections; a SLP session saw federal law only. The
  owner downloaded the files from the site and placed them in `data/corpus/inbox/`; the program downloaded nothing.
  Options: (A) the files as Docling reads them; (B) a declared preparation of accents and broken headings only, as for
  Morelos, Nayarit and Mexico City; (C) copies elsewhere (rejected, ADR-053). Decision: B, as `slp`
  (scripts/prep_mx_state_text.py, MANIFEST.md). Docling returns decomposed accents and a few mangled headings
  ("ARTCULO", "ART 12.-", "ART.-5.-", "ART. 7 · .-"): NFC-composing and restoring those words only; without it most
  headings were not read. Loaded (live generation, 6 861 chunks, 0 over the window, same embedder, chunker version and
  thresholds; every document inbox-only): Constitution 459, Código Civil 2 893, Código Familiar 769, Código Penal 784,
  Código de Procedimientos Civiles 1 280 (from the official .doc, converted with LibreOffice), Código Fiscal 308,
  Código Procesal Administrativo 368. Not loaded: the 2017 Código de Procedimientos Penales (superseded by the
  federal CNPP) and an electoral law (not delivered). Known limits: Civil Code art. 877 printed twice ("(sic)") and
  art. 1400 (holographic will, a line with a form blank) stored as navigation (ADR-097, until the next version or
  rebuild). The citation grammar names the seven laws ("Código Procesal Administrativo" added to the CPA form).
  Evidence. Suite `evals/golden/golden_mx_states9_v1.jsonl` (10 ai-draft cases: homicide, lease, marriage age,
  governor requirements, an exact identifier, fiscal, administrative and civil procedure, a cross-lingual case and a
  refusal, with Chihuahua, Veracruz, Jalisco and Nuevo León articles as distractors): retrieval-only
  `golden-20261209T145825Z-adr112-mx-states9-retrieval` recall 8/9, leakage 0, refusal at the gate 1/1; full
  `golden-20261209T150256Z-adr112-mx-states9-full` (gemma4:26b): false refusal 2/9, refusal accuracy 1/1, citation
  precision 1.00, gold cited 6/7, regenerations 0, leakage 0. Regression, retrieval-only, 15 suites against the ADR-110
  runs: identical case by case except neighbouring units: ge3-019 (Veracruz/Chihuahua lease) gains SLP civil articles in its
  context. A first run of the branches suite returned empty hits for gb1-011 (a transient local socket error on the
  embedding call, ADR-078); repeated, identical. ge6-016 (a SLP refusal written while SLP had no law) still passes
  only the gate refusal. tau re-checked (probe set v3, `tau-20261209T151920Z`): AUC 0.905, at 0.58 covered answered
  88.2 %, absent refused 68.2 %, identical; 0.58 kept; doctor 62/62.
  Consequences: (+) 7 documents (a SLP session now stacks the state's own law); (-) all cases ai-draft; Oaxaca still
  has none; dates come from each file's header (Constitution 2026-09-28, Civil 2026-11-19, Familiar 2026-12-03, Penal
  2026-12-01, Fiscal 2025-12-24, Procesal Administrativo 2024-09-18, Procedimientos Civiles 2019-11-12 from the file
  name); a reform is seen only when a person brings the new file. Pending: a person reviews the site's terms of use and
  the dates; lawyer review of the 10 cases.

- ADR-113 (Accepted 2026-12-09, at the owner's instructions "sigue con la Fase 1 / 2 / 3 del ADR-111"; decided by Claude under
  the owner's delegation): ADR-111's phases 1-3 are built for the states whose official files can be read by code: 47 more
  Mexican laws are followed by the daily watcher, and the watcher reads a source's declared preparation, Word files and
  shared listing pages.
  Context: after ADR-111's report, 139 of the Mexican laws moved only when a person dropped a file. Options: (A) leave the
  plan Proposed; (B) build the phases for the sources that can be verified one by one; (C) every state at once without a per-law
  acceptance test. Decision: B. Acceptance for each law is two checks: the source's file at its official address has the
  bytes of the stored seed (`watch --only KEY --dry-run` says "same file"), and the declared preparation applied to a fresh
  parse of the stored file gives the checksum of the version in use (`scripts/verify_prep.py KEY`, read-only).
  Built. (1) Phase 1: `CorpusDoc.prep` (closed list of rules) and `app/ingestion/prep_mx.py` (the former script, now the
  library: `RULES`, `apply`; the command line is a thin wrapper); the watcher applies the rules after parsing. Durango (7,
  `page-headers`), Nayarit (7, `nayarit`) and Morelos (9, `morelos`) got their official URLs: 22 of 23 reproduce their stored
  checksum with the PDF's own file; CC_DGO differs only in table-rule lines of its newer parse. Real runs: only CC_DGO
  changed (a reform: 85 articles amended, 3 repealed); every other new file was the same legal text. (2) Phase 2: listings
  (ADR-066/069): Guanajuato (Penal, Fiscal, Procedimientos Civiles, Procedimiento y Justicia Administrativa), Baja California
  (Penal, Procedimientos Civiles, Fiscal, through its codes selector), Jalisco (Penal, Fiscal, Electoral) and Tabasco (six laws,
  one page, the year as the order and the month by URL); all 9 prepared ones reproduce their checksum. One listing page shared
  by several laws is now read once per run (`read_listing(..., cache)`, watcher and canary). (3) Phase 3: Word files
  (`app/ingestion/word.py`, LibreOffice headless with a private profile, the same reader the seeds used, the byte-order mark
  kept) for Baja California Sur (7), Tamaulipas (7, one file per law on its page: `order` is now optional) and Jalisco's Code
  of Civil Procedure; 15 of 15 reproduce their checksum. A file is a PDF or Word by signature too (Morelos serves
  ".../download").
  Found by running it, each fixed with a test: (a) a PDF without ".pdf" in its URL was decoded as text (Morelos); (b) the
  baseline of "same file" ignored the seed's file when a past check held no sha or the sha of an inbox text (the check recorded
  by a re-parse), and took only the first SHA256SUMS line of a law that keeps two files (Jalisco); (c) Guanajuato publishes
  the corrected text ("fe de erratas", FDE) as a later id than the reform file: the first pattern moved the Code of
  Administrative Procedure BACK one id (version 2025.11.03r141749); the pattern now includes FDE and the text of the errata
  file was re-ingested through the inbox (`--reparse`, version 2025.11.03r142240); (d) validators (ETag) of one file were sent
  for another when a listing moved to a newer one, which a server could answer with 304. Real run of a reform found by
  Phase 2: CC_BCS (6 amended, 1 added).
  Evidence. Report after the phases: 167 of 259 Mexican laws followed by themselves (were 120 of 259), 92 manual (were 139).
  Retrieval-only, 16 suites against `adr112-regress` runs: see the PLAN log line. 2 531 tests pass.
  Not done: Quintana Roo (the page does not list its laws in static HTML), Puebla (OJP file names carry ddmmyyyy, which the
  numeric `order` cannot rank), Colima (its list is a service), Michoacán (http only), Veracruz and Chiapas (read from the PDF's
  text layer, not Docling), Sonora (uuid downloads), Coahuila, Chihuahua, Guerrero, Nuevo León (their remaining laws), Phase 4
  (detect-only) and Mexico City, Mérida, Oaxaca, SLP (no readable listing). Wiring the report into `dev-up.ps1 -WatchReforms`
  and the doctor stays pending. Consequence: a reform of any of the 47 laws is ingested by the next daily run, gated by ADR-103;
  a person still reviews each site's terms of use.

- ADR-114 (Accepted 2026-12-10, at the owner's instruction "sigue con la Fase 4"; decided by Claude under the owner's
  delegation): ADR-111's phase 4, detect only. A law whose official LISTING page may be read but whose files may not (or need a
  preparation nobody has declared) is watched through the listing: the watcher and the canary report that a different file
  is listed, never download it, and ingestion stays a person's step.
  Context: after ADR-113, 92 Mexican laws were manual. For some of them the only signal missing was that a new file exists:
  Mexico City's Consejería disallows `/images/` in robots.txt (the PDFs) but its listing pages (`/index.php/leyes/codigos`,
  `/leyes/constitucion`) are not disallowed and link every file; Yucatán's codes page links its files with opaque hash
  names; Baja California's Electoral Law needs a preparation (`verify_prep.py`: DIFFERENT) that nobody declared. Options:
  (A) leave them manual; (B) fetch the new file anyway (rejected: robots.txt, never evaded; and a file with an undeclared
  preparation would be ingested wrongly); (C) read only the listing and report. Decision: C. `CorpusDoc.detect_only` +
  `listing_url`, `listing_pattern` (the law's own links) and `source_url` (the file held); `app/ingestion/listing.py::detection`
  compares the matching links with the held one and never ranks versions (a name's "15.4" is not an order): the held file
  alone is `unchanged`, any other matching link is `detected`, no match at all is a layout failure (never a guess). A
  source whose names are opaque hashes pins its held file as its own pattern: the file's disappearance from a page that
  still lists files is the signal. The outcome `detected` is stored in `source_checks` (migration 0028 widens the check);
  `app.ingestion.freshness` has a mode `detect` and a status `detected` (the report lists it, exit code 1, like a failing
  source) and `dev-up.ps1 -WatchReforms` now writes `data/corpus/freshness-latest.md` after each run. The canary reads the
  same listing (outcome ok, "a DIFFERENT file is listed") and sends no HEAD to the files. An inbox file still wins (a
  person bringing the new version is ingested as before). Applied to 10 laws: Mexico City 6 (Constitution, Civil, Penal,
  Civil Procedure, Fiscal, Ethics; held file names are the ones the owner brought, ADR-101), Yucatán 4 (Civil, Family, Penal,
  Fiscal codes; the held file of each was identified by downloading the listing's PDFs once and matching their sha256 with
  SHA256SUMS), Baja California's Electoral Law. Found while building: Baja California's Constitution and Law of
  Administrative Acts were manual only because nobody had tried: their listings (selectors 4 and 1) link exactly the held
  files and `verify_prep.py` says SAME, so they became fully automatic (listing mode); all 13 sources touched by this
  change checked `unchanged` against the real sites (a real run, recorded in `source_checks`).
  Evidence: 7 tests in `tests/test_detect_adr114.py` (comparison, pinned source, a different file recorded with no file
  requested, held file unchanged, a block never evaded, canary without HEAD, freshness mode and status, every detect-only
  law complete and its pattern matching its held file); canary and discovery tests adapted (a detect-only law is "ok", not
  "inbox"; Baja California's page is read once per selector: codes, constitution, laws, each a GET plus its POST). Report
  2026-12-10: 345 laws, 170 followed by themselves, 11 watched by detection, 164 manual, 0 detected, 0 failing.
  Not done: Quintana Roo (its site answers 403), Puebla (the OJP page the probe read lists two files only), Veracruz (no page
  listing its laws was found in the probe), Michoacán (http only), Colima, Sonora, Tijuana and León (services behind scripts), Mérida (anti-bot), SLP and
  Oaxaca (sites do not answer): they stay manual. Consequence: a reform of the 10 laws shows up in the report within a
  day; a person still brings the file. Pending: a person reviews the Consejería's terms of use for reading its listing.

- ADR-115 (Accepted 2026-12-10, "sigue con los ADRs pendientes"; decided by Claude under the owner's delegation; closes
  ADR-111's pending "wiring the report into the doctor"): The doctor reports the freshness of the followed laws.
  Context: the freshness report (ADR-111/114) was a file an operator had to open. Options: (A) leave it; (B) four
  doctor checks over the same `collect` rows: a different file listed (`detected`), a failing source, a stale check,
  a law never visited by the watcher; each WARN names up to eight keys and the command to run. Decision: B
  (`app/doctor.py::check_freshness`); a law not loaded says nothing; WARN, never FAIL (the doctor's FAIL means a broken
  invariant, and a source down is operational). Evidence: `tests/test_doctor.py` (nothing loaded passes; a loaded law
  never checked, blocked and detected each warn); live doctor 2026-12-10: 65 passed, 1 warning: 31 laws made
  automatic by ADR-113/114 not yet visited, which the next watcher run clears. No chunk, prompt or retrieval change.

- ADR-116 (Accepted 2026-12-10, at the owner's request "estructura este repo de una manera profesional"; the layout
  decided by Claude under the owner's delegation): Tests, corpus scripts and documents are grouped by area; entry
  points that something outside the repository calls by path stay where they are.
  Context: after many sessions the repository had 67 test files flat in `tests/` next to eleven test packages, nine
  corpus extraction scripts next to the developer tools in `scripts/`, and twelve documents plus ten thesis files
  flat in `docs/`, with no index of the documents, no contributor guide and no `.gitattributes` (line endings came
  from each machine's `core.autocrlf`). The README's repository map listed 15 of the 23 top-level areas.
  Options: (A) leave it; (B) move files by area and rewrite every reference, keeping in place what is called by path
  from outside the repository; (C) also split `app/` into sub-packages or a `src/` layout (rejected: every
  `python -m app.X` command in the docs, the launchers, the scheduled task, CI and the operators' habits would
  change for no gain in behaviour; `app/` is already one package per service boundary, architecture.md).
  Decision: B. Moved with `git mv` (history kept): the flat tests into 14 packages mirroring `app/` (`api`, `chat`,
  `agents`, `rag`, `corpus`, `ingestion`, `reforms`, `db`, `tenancy`, `ops`, `lan`, `news`, `orchestration`, beside
  the existing ones); the extraction and preparation scripts into `scripts/corpus/`; the documents into
  `docs/architecture`, `design`, `planning`, `product`, `evaluation`, `operations` (with `reports/`) and `research`
  (with `thesis/`). Every reference was rewritten: imports between tests (`tests.rag.test_retrieval`), `parents[N]`
  of moved files, `pyproject.toml`'s per-file ignores, the CI isolation step, the source registry's comments, the
  API's OCR message in both catalogs, the web guard that reads Brand.md, relative links inside the moved documents.
  Added: `docs/README.md` (index by folder), `CONTRIBUTING.md`, `scripts/README.md`, `.gitattributes` (`text=auto`;
  CRLF for `.cmd`, `.bat`, `.ps1`; LF for `.sh`; binaries declared), and a complete repository map in the README.
  Kept in place: `scripts/dev-up.ps1` (the Windows scheduled task of `-ScheduleReforms` and the two `.cmd` launchers
  call it by path; moving a script broke the task once before), the launchers at the root (double-clicked by
  non-technical users), `scripts/mutation_check.py` and `sync_agent_docs.py` (CI and every session call them),
  `app/`'s top-level command modules, `docs/img/` (linked from the README and the thesis), `docs/engineering/` (the
  synced source of `.claude/`), `evals/runs/` (cited by id), and the git-ignored local documents.
  Path mapping, for the older entries of this log and of PLAN.md, which keep the paths they were written with:
  tests/test_X.py -> tests/<area>/test_X.py, where <area> is: api (api, client_files, conversations,
  lawyer_features, matter_work, receipt, reviews), chat (chat_service, cheatsheet, impact), agents (compare, debate,
  pipeline_registry, planner), rag (arm_baselines, as_of, context_apartado, crossref_retrieval, explicit_reference,
  jurisdiction_predicate, local_first, retrieval), corpus (laws_toc, regimes, verify_branches,
  verify_expansion_2026_12/b/c, verify_extract, verify_federal_codes), ingestion (ingestion_store, ocr, seed),
  reforms (canary, corpus_discovery, detect_adr114, freshness, listing_watch, reform_moved, reform_watch, validity),
  db (audit, index_generations, jurisdictions_catalog, product_tables, roles, schema), tenancy (accounts, demo,
  offboarding, tenant_isolation), ops (doctor, trace_store, tripwires), lan (lan, lan_api), news (news),
  orchestration (model_profiles). scripts/{extract_ca_code, extract_ca_constitution, extract_fl_constitution,
  extract_us_constitution, extract_us_statutes, extract_uscode, pdf_text_layer, prep_mx_state_text,
  verify_prep}.py -> scripts/corpus/. docs/LegalAI-System-Architecture.md -> docs/architecture/; Brand.md ->
  docs/design/; PLAN.md, ROADMAP.md -> docs/planning/; PITCH.md -> docs/product/; EVALUACION-E2E.md ->
  docs/evaluation/; LOCAL_DEMO.md -> docs/operations/; docs/reports/ -> docs/operations/reports/; RESEARCH.md,
  lessons-from-library-rag.md -> docs/research/; docs/Thesis*.pdf and docs/thesis/ -> docs/research/thesis/.
  Evidence: `pytest --collect-only` collects the same 2 533 tests before and after (the node sets equal once the
  package prefix is removed); full suite 2 533 passed (a first run found that the `conftest.py` of the pure-logic packages
  `ingestion`, `rag`, `orchestration`, `prompts`, `storage` and `validation` switched off the database cleanup,
  so database tests moved into them leaked rows to the next test: 12 failed, 34 errors; the cleanup is now the
  fixture `db_cleanup`, and those packages still run it for any test that uses a database fixture,
  `tests/helpers.py::DB_FIXTURES`); ruff check and format clean (8 docstring lines the longer
  paths pushed past 100 characters rewrapped, two files that were unformatted before formatted, and the source
  registry's one-URL-per-line exemption from E501 declared in pyproject.toml); mypy strict clean (148 files); web
  guards 73/73 and tsc clean; no stale path outside the history files (grep). No behaviour change: no chunk,
  prompt, retrieval or validator change, so no golden run (invariant 2).
  Consequences: (+) a new test or script has an obvious home, and the docs have an index; (−) links into the old
  paths from outside the repository (bookmarks, an old clone's notes) break; this entry is their map.

- ADR-117 (Accepted 2026-12-10, option A chosen by the product owner): Lawyers elsewhere in Mexico test the app on
  this PC through Tailscale Funnel, behind a remote mode of the LAN gateway: a one-time access link, then their account.
  Amends ADR-014 and ADR-083: while remote mode is on, the app is reachable from the internet.
  Context: the owner wants demos and user tests with lawyers in several states, cannot install the app at their
  offices, has no budget for cloud hosting, and the lawyers have no IT staff. Options (checked 2026-12-10): (A) Tailscale
  Funnel: free, installed on this PC only, a fixed `https://<pc>.<tailnet>.ts.net` name, TLS ending on this PC; beta,
  with bandwidth limits Tailscale does not publish; (B) Cloudflare quick tunnels: no account, but Cloudflare documents
  that they carry no server-sent events (every answer is streamed that way) and the name changes on every start;
  (C) a named Cloudflare Tunnel: stable, needs a domain (~USD 10/year), and Cloudflare terminates TLS; (D) a port
  forwarded on the home router: exposes the home address and needs certificates (rejected). Decision: A.
  The hole it had to close: Funnel connects to a local port from 127.0.0.1, so pointing it at the web server, or at the
  LAN gateway, would make every visitor from the internet look like someone sitting at this PC (ADR-083 lets loopback
  in without pairing, and ADR-088's "Dispositivos" page trusts requests without the gateway mark). Built: a remote mode
  of the same gateway (`python -m app.lan remote`, `app/lan/access.py::decide_remote`, `build_app(public_host=)`), bound
  to `127.0.0.1:remote_port` (3190) only: the socket address is never a reason to let a request in; the Host must be
  the tunnel's public name (from `tailscale status --json`, or `remote_host`); every path but `/pair` needs a paired
  device; the device cookie is `Secure`; responses carry HSTS; the cross-site check expects `https://`; forwarded
  requests are marked `remote`, which the web turns into `x-legalai-origin: remote`, so the PC-only pages refuse them.
  Access is two locks, as on the LAN: a one-time link (`python -m app.lan pair --remote` or "Dispositivos" › "Crear
  enlace de acceso"), valid `remote_pairing_hours` (72: it is sent, not scanned) and spent on first use, then the
  person's account; devices paired this way are listed "por internet" and revoked at once. `dev-up.ps1 -Remote` starts
  the gateway, checks it listens on loopback only, runs `tailscale funnel --bg 3190` and prints a link; `-Stop` runs
  `tailscale funnel reset` first. The gateway keeps Windows awake while it runs (`SetThreadExecutionState`), since
  nobody elsewhere can wake the PC. Testers get one firm each (`app.accounts create-firm`), so RLS keeps their work
  apart.
  Evidence: 7 tests in `tests/lan/test_remote.py` (loopback never trusted, foreign and loopback Host refused, link
  once then login, `Secure` cookie and HSTS, `remote` mark, device token kept from the web server, revocation, the CLI
  without Tailscale, the page's remote links refused to a remote visitor); the LAN suites unchanged (22 pass); ruff,
  mypy, web guards 73/73 and tsc clean. Tailscale 1.106.4 installed with winget; its CLI syntax checked.
  Consequences: (+) a lawyer anywhere tries the app with a link and a password, nothing installed, at no cost;
  (−) the PC is reachable from the internet while the mode is on: the attack surface is the gateway's refusal page and
  `/pair`'s 128-bit one-time codes, then the login (which has no rate limit of its own, ADR-074: only authorised
  browsers reach it); (−) one GPU: answers queue, one at a time; (−) testers' questions and uploads reach this PC with
  no privacy notice or data-processing terms: demos with fictional matters only, said in the guide and on the page;
  (−) Funnel is a beta with unpublished bandwidth limits. Pending: the live check through the real tunnel (the owner's
  Tailscale sign-in comes first): answers streamed, an upload, a revoked device; a login rate limit before any wider
  pilot; a privacy notice before real client data is ever used.
  Live check 2026-12-10, through the real tunnel (`https://<pc>.<tailnet>.ts.net`, Funnel → 127.0.0.1:3190, started
  by the owner with `dev-up.ps1 -Remote`). Fetched from outside the tailnet over the public internet: 403 with the
  access-link page. From a client: unpaired `/`, `/login`, `/api/v1/me` 403, HSTS present, a spoofed
  `X-Forwarded-For: 127.0.0.1` 403, an invented code 403. A link from `pair --remote` redeemed once (303 to /login, a
  `Secure` cookie); the same link from a second client 403. Sign-in 200 and `/me` 200; a question streamed as
  `text/event-stream` (first event at once, answered in 92 s with 21 citations, LFT art. 47); a contract uploaded
  (202, ready) and deleted (204); the PC-only `/api/v1/lan/devices` 403 for a remote visitor; after `revoke`, `/me`
  and `/` 403 at once. The test conversation, file and devices were removed. Closes the live-check item; the login
  rate limit and the privacy notice stay pending.


- ADR-118 (Accepted 2026-12-10, at the owner's request after ADR-117's live check; the design decided by Claude under
  the owner's delegation): Failed sign-ins lock the (firm, email) pair for a while, and a spray across accounts is
  stopped; the check runs before the password is verified. Closes ADR-117's pending login rate limit.
  Context: with remote mode the sign-in form is reachable from the internet by any paired browser, and ADR-074 left
  it with no limit. Options: (A) rely on pairing alone (a one-time link is the first lock, but a link forwarded or a
  device lost gives unlimited guesses); (B) per client address (the API only sees the web server on loopback, and
  behind Funnel every visitor would share one address); (C) per (firm, email) as submitted, plus a global count of
  failures; (D) a CAPTCHA (a third-party service, rejected: no external calls from the page, style.md). Decision: C.
  `app/api/throttle.py::LoginThrottle`: `login_max_failures` (5) within `login_window_seconds` (900) lock the pair
  for `login_lockout_seconds` (900), right password or not; more than `login_global_failures_per_minute` (30)
  failures across every pair refuse every sign-in for the rest of that minute. The key is a SHA-256 of the
  normalized pair, whether or not the account exists (no oracle: an unknown account locks exactly like a real one;
  no list of addresses kept in memory). A success clears the pair's failures. The API answers 429 with Retry-After;
  the web's session route passes it on as `throttled` and the sign-in card says to wait about 15 minutes (Brand.md
  9.17). In-process state: the API is one process (ADR-025); a multi-process deployment keeps the counts in Redis.
  Evidence: `tests/api/test_login_throttle.py` (5: a pair locks after its failures and opens after the lockout,
  failures outside the window do not add up and a success resets, a spray is stopped for a minute, the API refuses a
  locked pair with the right password while a colleague signs in, an unknown account locks the same way).
  Consequences: (+) a guessed password stops after 5 tries per 15 minutes; (−) anyone who knows a firm's slug and a
  user's email can lock that user out for 15 minutes (accepted for a pilot of a few people; the operator can
  restart the API to clear it); (−) the global limit lets a spray delay everyone's sign-in by up to a minute.

- ADR-119 (Accepted 2026-12-10, at the owner's request; the mechanism and the text decided by Claude under the owner's
  delegation; the legal notice stays Pending): A visitor from the internet accepts a privacy notice of the testing
  period before using the app; the acceptance is recorded per user and version and enforced by the API.
  Closes ADR-117's pending privacy notice for the testing period, not the legal one.
  Context: remote testers' questions and uploads reach the operator's PC; nothing told them what is kept, who sees
  it or to use fictional cases only. A privacy notice under Mexico's LFPDPPP needs the responsible party's identity,
  domicile and a lawyer's review, which Claude cannot supply. Options: (A) a guide only (nothing records that a
  tester read it); (B) a notice page plus a recorded acceptance, enforced in the web only (a direct API call skips
  it); (C) B enforced by the API for requests that came through the internet; (D) also at this PC and on the home
  network (the operator would accept their own notice). Decision: C. `notice_acceptances` (migration 0029:
  tenant_id, user_id, version, accepted_at; tenant-private `private`, the app role may only SELECT and INSERT; in
  the isolation registry, its seed and the erase order). `GET /notice` is public (version, `privacy_operator`,
  `privacy_contact` from settings); `GET/POST /notice/acceptance` read and record the caller's own acceptance of the
  version the page showed (another version: 409 `notice_outdated`). `deps.principal` reads the acceptance in the same
  query as the user and, when the web marked the request `remote` (from the gateway's own mark, ADR-117), refuses
  every route except `/me` and `/notice/acceptance` with 403 `notice_required`. Web: `/privacidad`, public, linked
  from the sign-in card and the footer, its text in the catalogs (es-MX, en-US): who runs the test, what is kept
  (account, questions and answers, matters, notes, the extracted text of uploads and not the file, the audit log),
  where (that PC; HTTPS to it, Tailscale carries encrypted traffic), who sees it (the firm under RLS; the operator
  has technical access), what leaves the PC (nothing, unless the firm's admin turns on the Claude profile, ADR-024),
  use (the service only; never training, ADR-080), retention and deletion (offboarding on request, ADR-071/013),
  fictional cases only (no data-processing agreement protects professional secrecy), rights, and that the legal
  notice will come before real data. A checkbox ("Leí este aviso y usaré solo casos ficticios") enables "Aceptar y
  continuar"; `NoticeGate` takes an unaccepted remote visitor to the page (convenience; the API is the lock). A new
  text is a new `privacy_notice_version`, accepted again.
  Evidence: `tests/api/test_notice.py` (5: public notice; a remote visitor refused until accepting, `/me` open, an
  outdated version refused, acceptance idempotent; one user's acceptance does not open the app for a colleague;
  not required at the PC or on the LAN; acceptance needs a session), the isolation tests with the new table, browser
  checks 197/197 (redirect to the notice, the checkbox gating the button, axe light and dark, readable without a
  session, the link on the sign-in card).
  Consequences: (+) every remote tester is told, in plain words, to use fictional cases, and the firm has a record of
  who accepted which version; (−) this is a notice for a test with fictional data, not the LFPDPPP notice: before
  real client data, the owner publishes the legal notice (identity, domicile, purposes, ARCO channel, transfers)
  reviewed by a lawyer, plus data-processing terms per firm. Pending: `PRIVACY_OPERATOR` and `PRIVACY_CONTACT` in
  `.env` (until then the page names "la persona que le envió su enlace de acceso"); the legal notice.
- ADR-120 (Accepted 2026-12-10, at the owner's request "carga el Código Familiar de Michoacán"; the preparation and the
  cases decided by Claude under the owner's delegation): Michoacán's Código Familiar is loaded from the Congress' own file,
  read under a declared preparation, as an inbox-only source.
  Context: ADR-110 completed Michoacán's branches but its family code was missing (Michoacán split family law out of its
  Civil Code in 2015; CC_MICH art. 544 sends the reader to it), so a family question in a Michoacán session was answered
  from federal law or the Civil Code's cross-references, or refused. Options for the text: (A) the PDF as Docling reads
  it; (B) a declared preparation of headings only, as for Nayarit (ADR-100); (C) a copy elsewhere (rejected, ADR-053).
  Decision: B. Source: `http://congresomich.gob.mx/file/CODIGO-FAMILIAR-REF-5-DE-ABRIL-DE-2021.pdf` (211 pages; the
  site answers http only; robots.txt allows it; the listing offers only this version), sha256 in SHA256SUMS. Docling
  as for every PDF, then `michoacan` (`app/ingestion/prep_mx.py`): the letter-spaced "T R A N S I T O R I O S" read as
  "TRANSITORIOS"; after the editor's note ("[N. DE E. A CONTINUACIÓN SE TRANSCRIBEN LOS ARTÍCULOS TRANSITORIOS ..."),
  each later decree's bare "P.O. <date>." line opens its own transitorios block (without it every decree's "ÚNICO." /
  "PRIMERO." was text of art. 956); "Artículos 956." read as "Artículo 956.". 26 lines change; the grammar reads 1 245
  articles with no gap or duplicate, 26 transitorio units, 31 repealed. Loaded into the live generation with the same
  embedder, chunker version and thresholds: 1 314 chunks, 0 over the window, version label 2021.04.05 (the last reform
  in the file's name), `inbox_only` (http, and a preparation). The citation grammar names it from the registry
  (`verify_ext`: kind CFAM, state MICH), never as the Civil Code (test).
  Evidence. Suite `evals/golden/golden_mx_states10_v1.jsonl` (10 ai-draft cases: alimentos, divorce and loss of patria
  potestad with Sinaloa's, Morelos', Zacatecas' and the CCF's same-subject articles as distractors, concubinato,
  marriage requirements, administrative divorce, the characteristics of alimentos, "artículo 444" against CCF art. 444,
  a cross-lingual case and a refusal): retrieval-only `golden-20261211T014907Z-adr120-mx-states10-retrieval` recall 8/9,
  leakage 0, distractor rate 0.2 (CCF arts. 308 and 444 in the top 5 of a Michoacán session, which stacks federal law),
  refusal 1/1 at the gate. Full `golden-20261211T015448Z-adr120-mx-states10-full` (gemma4:26b): answered 8 of 9, refusal
  accuracy 1/1, citation precision 1.00, gold cited 7/8, regenerations 0, leakage 0. Misses: ge8-002 (effects of
  divorce) declined by the model with the gold at rank 4; ge8-009 (cross-lingual "right to receive support") answered
  from CC_MICH art. 544 (the right is not renounceable), not art. 443: grounded, incomplete. In ge8-001 two Civil Code
  articles that cross-refer to the family code rank above art. 443: legitimate competitors. Regression, retrieval-only,
  the two suites with Michoacán sessions against ADR-112's runs, case by case ignoring version suffixes
  (`golden-20261211T015614Z-adr120-regress-golden_states_v1`, `...015709Z-...-golden_mx_states8_v1`): identical except a
  family-code transitorio entering gs1-011's context (still gate-refused) and ge6-001, whose gold pointed to the CP_NL
  version the daily watcher retired on 2026-12-03 (same article at rank 5): a stale id, not this change. Re-pointed
  through the lineage: CP_NL art. 308 and CC_BCS art. 157 (`unchanged`), and by hand CONST_ZAC art. 75 (amended by the
  2026-11-28 reform, the same requirements article, ge1-013's gold and ge1-014's distractor). τ (`tau-20261211T020133Z`,
  probe set v3): identical rates, 0.58 kept (record updated by hand); doctor 67/67; pytest 2 557 passed; tests
  `tests/ingestion/test_michoacan_family_adr120.py`.
  Consequences: (+) a Michoacán session answers family questions from its own code (the demo firm of the walkthrough,
  docs/operations/DEMO-MICHOACAN.md, can show it); (−) all cases ai-draft; the file is the 2021 compilation the Congress
  publishes, so a later reform is seen only when a person brings the new file; the site is http only. Pending: a person
  reviews the site's terms of use and checks that no reform after 2021-04-05 is missing from the published file; lawyer
  review of the 10 cases.

- ADR-121 (Accepted 2026-12-13, at the owner's message "Ahora tienes los códigos y constitución de Oaxaca"; the reading,
  the preparation and the cases decided by Claude under the owner's delegation): Oaxaca's Constitution and five codes
  are loaded from official files a person brought through the inbox, read from the PDFs' own text layer in an
  `oaxaca` mode because Docling mixed lines of neighbouring articles.
  Context: ADR-110 recorded that the Congress of Oaxaca does not answer automated requests and that the only reachable
  copy of its Constitution (1998) is not law in force; an Oaxaca session saw federal law only. The owner downloaded
  eight files from www.congresooaxaca.gob.mx into `data/corpus/inbox/`; the program downloaded nothing. Loaded: the
  Constitution (last reform P.O. 2026-08-01), the Código Civil (2026-09-05), the Código Familiar (2026-09-26), the
  Código Penal (2026-10-10), the Código de Procedimientos Civiles (2021-03-13) and the Código Fiscal Municipal
  (2021-10-16; a state law governing municipal finances, the only fiscal code delivered). Not loaded: both Códigos de
  Procedimientos Penales delivered (2006 with a 2015 reform, and one with a 2016 reform), superseded by the CNPP, as
  for San Luis Potosí (ADR-112). Options for the text: (A) Docling, as for most PDFs; (B) the PDF's text layer
  (`scripts/corpus/pdf_text_layer.py`, as for Chiapas and Veracruz, ADR-096/110); (C) B with an Oaxaca mode.
  Measured, article by article (each text parsed, the page header removed, text compared): Docling put lines of one
  article into another in the Código Familiar (26 articles, e.g. 200-201, 278, 290-291, 840-841: "Artículo 840.- El
  testamento cerrado que carezca de alguna de las formalidades indicadas, Código.") and in the Código Penal (272-277),
  and left the Congress' page header in the middle of sentences; the plain text layer kept the order but glued the page
  header, every transitorio item and some cross-references ("... fijadas en el / Artículo 531. Si ...") into the wrong
  paragraphs. Decision: C. `pdf_text_layer.py --source oaxaca` drops the page header where it is printed (the first
  lines of every page), opens a paragraph at a capitalised numbered article heading, a transitorio item ("PRIMERO.-",
  "Artículo Primero:"), the editor's note, a decree's "P.O. <date>." line, a lone "Derogado." and the text after a
  whole reform note, and opens a mixed-case division ("Capítulo VI") only after a sentence end or a short heading line;
  the default reading is unchanged (Chiapas and Veracruz byte-identical). Then the declared preparation `oaxaca`
  (`app/ingestion/prep_mx.py`): transitorios headings normalised, one block per transcribed decree opened at its date
  line (its own heading after the date is not repeated), two kinds of broken heading restored ("Artículo 280 Se
  deroga." -> "Artículo 280.- Se deroga.", "Artículo l°.-" -> "Artículo 1°.-"). Against Docling, the result has the same
  article text wherever Docling read correctly (Código Fiscal Municipal 203/203 and Procedimientos Civiles 1 003/1 003
  identical) and the right order where it did not; the cost is that paragraphs inside one article are joined (text
  complete, fewer párrafo units), as for Chiapas. Every text reads every article it prints, with no duplicate: CONST 155
  articles, CC 2 983 (arts. 338, 2617 and 2669 are not printed in the official file; 1 139 repealed, the family
  matters moved to the Código Familiar in 2021), CFAM 1 077, CP 575, CPC 1 004, CFM 203; no live article sits under a
  repealed division. Loaded into the live generation with the same embedder, chunker version and thresholds: 8 906
  chunks (CONST 1 251, CC 3 490, CFAM 1 158, CP 1 485, CPC 1 207, CFM 315), 0 over the window, all `inbox_only`,
  labelled with their last reform's publication date. The watcher reads Oaxaca's header date ("Última reforma: Decreto
  ..., publicado en el Periódico Oficial ... de fecha 1 de agosto del 2026": the publication, never the approval date);
  no stored text's date changes. The citation grammar names the six laws with their state (`verify_ext`: state OAX,
  and a kind CFM so "Código Fiscal Municipal" is never read as a state "Código Fiscal").
  Evidence. Suite `evals/golden/golden_mx_states11_v1.jsonl` (12 ai-draft cases: homicide, lease, marriage age,
  alimentos and divorce with San Luis Potosí's, Veracruz', Nuevo León's, Michoacán's and the CCF's same-subject
  articles as distractors, concubinato, the governor's requirements, the claim, the prescription of a municipal tax
  credit, "artículo 349" against Baja California Sur's art. 349, a cross-lingual case and a refusal): retrieval-only
  `golden-20261213T154341Z-adr121-mx-states11-retrieval` recall 9/11, leakage 0; full
  `golden-20261213T155055Z-adr121-mx-states11-full` (gemma4:26b): 10 of 11 answered, refusal accuracy 1/1, citation
  precision 1.00, gold cited 7/10, regenerations 0, leakage 0. Misses: ge9-002 (lease, art. 2273) refused by the tau
  gate with its gold at rank 1 (the short-unit pattern of ADR-022/097); ge9-001 (homicide) answered from the
  qualified homicides, art. 285's one-line definition not retrieved, and the answer says no general definition was in
  its fragments (faithful, incomplete); ge9-011 (cross-lingual marriage age) answered from the Constitution's art. 12,
  which states the same rule (an alternative only a lawyer may credit). FOUND BY READING: ge9-005 (divorce) states the
  definition of CFAM art. 118, which was in its context, but cites CC art. 117, the article on the divorce record:
  a real, retrieved id that does not support its sentence. The validator proves provenance, not faithfulness (rag.md),
  so it accepted the answer; this is the gap ADR-034/060 name, left as is and recorded for the lawyer. Regression,
  retrieval-only: `golden_mx_states8_v1` (the only earlier suite with an Oaxaca session) against ADR-120's run
  (`golden-20261213T155226Z-adr121-regress-golden_mx_states8_v1`), case by case ignoring version suffixes: only ge6-015
  (an Oaxaca refusal) changes, now retrieving Oaxaca law and still refused by the gate; no other session can see the
  new laws (the predicate). tau (`tau-20261213T155553Z`, probe set v3): AUC 0.905, at 0.58 covered answered 88.2 %,
  absent refused 68.2 %, identical; 0.58 kept (record updated by hand); doctor 67/67; pytest 2 563 passed; tests
  `tests/ingestion/test_oaxaca_adr121.py` (header and openers of the mode, the preparation, the parse, the header date,
  the names).
  Consequences: (+) an Oaxaca session stacks its own Constitution and codes; (-) all cases ai-draft; no electoral,
  administrative-procedure or state fiscal law (not delivered); the Code of Civil Procedure is the 2021 compilation and
  the Código Fiscal Municipal the 2021 one; a reform is seen only when a person brings the new file (the site does not
  answer automation); paragraph boundaries inside an article are lost. Pending: a person reviews the site's terms of use
  and the version dates; lawyer review of the 12 cases, ge9-005's wrong citation included; the missing laws through the
  inbox.

- ADR-122 (Accepted 2026-12-21, at the owner's choice "empiezo con la 1" (the τ-gate refusals of short units); the
  option decided by Claude under the owner's delegation): The reranker scores the breadcrumb and the text, as the chunks
  were embedded, and τ is 0.60 calibrated on that score. Closes ADR-022's option B.
  Context: since ADR-097 every state suite lost cases to the τ gate with the gold already retrieved (rank 1-5): one-line
  units such as a homicide definition ("Comete el delito de homicidio el que priva de la vida a otro") or a lease
  definition score under 0.58 against a natural question, because the dense reranker compared the question with the bare
  `text` while the vector was embedded from breadcrumb + text (rag.md). The breadcrumb names the law, the chapter
  ("Del homicidio", "Del arrendamiento") and the article, which is what the question asks about. ADR-022 had measured
  breadcrumb + text (option B) on 25 cases, found it fixed gd2-025 and changed the score scale, and left it off until τ
  was recalibrated. Options: (A) leave it (one answer case in ten refused across the state suites); (B) lower τ alone
  (rejected: it opens the gate to absent topics, ADR-036); (C) breadcrumb + text in the reranker
  (`rerank_breadcrumb`) with τ recalibrated on the probe sets; (D) a different reranker (three lost already: ADR-014,
  037 A, 047). Decision: C.
  τ, probe set v3 (93 covered / 63 absent wordings): bare text `tau-20261213T155553Z` AUC 0.905, at 0.58 covered answered
  87.1 %, absent refused 68.3 %; breadcrumb `tau-20261221T231435Z` AUC 0.921, at 0.58 92.5 % / 69.8 %, at 0.60 90.3 % /
  77.8 %, gold at rank 1 for 53 of 93 covered wordings (44 before), top 5 77 = 77. Per topic (ADR-036): at 0.58 bare,
  9 of 31 covered topics have a wording refused and 11 of 21 absent topics one that passes; breadcrumb at 0.60, 8 of 31
  and 9 of 21. τ 0.60 chosen: it answers more covered wordings AND refuses more absent ones than today's operating point.
  Retrieval-only, the 18 suites (245 answer cases with gold, 29 refusal cases; `golden-20261221T23*-bcgate-base-*` vs
  `...-bcgate-bc60-*`, case by case ignoring version suffixes): gold found 203 -> 222; answer cases refused by the gate
  24 -> 2; gold rank better in 65 cases, worse in 11; refusal cases passing the gate 12 -> 12 (gb1-015 and ge2-018 in,
  gt-002 and gd2-020 out); leakage 0 in every suite. Lost gold: gc1-010 (cross-lingual Mexico City marriage age: CCF
  art. 148 ranks first) and gd2-017 (its top 5 is Ley de Amparo suspension articles, legitimate competitors).
  Full runs, gemma4:26b, the 18 suites (`golden-20261222T*-adr122-full-*`) against each suite's previous full run:
  33 cases better, 7 worse (exact McNemar p = 4e-5); answer cases answered 208 -> 238 of 246; refusal cases refused
  26 -> 23 of 28; citation precision 1.00 and leakage 0 in every suite; regenerations at most 0.10 per suite. The
  state suites carry the gain: false refusal mx_states4 0.35 -> 0, mx_states5 0.45 -> 0, mx_states6 0.45 -> 0,
  mx_states8 0.21 -> 0, mx_states9 0.22 -> 0, US states2 0.16 -> 0, US branches 0.12 -> 0. The 7 worse, read one by one:
  gb1-015 (English question on the ISR rate, now gate-refused, gold rank 2 -> 4); ge8-009 (cross-lingual, refused by
  the validator, was answered from the wrong article); gc1-007 (declined by the model, was answered from art. 980
  instead of 255); gd2-025 (historical session, declined, same context rank); ge2-018 (Tijuana speed limits, written as
  a refusal: answered from the Bando's 30 km/h school-zone rule, grounded but not the general limit the question asks,
  the completeness risk of ADR-095's gs1-025); ge3-018 and gt-003 are stale evals, not errors: ge3-018 (homicide in
  Veracruz, written as a refusal before ADR-110 loaded Veracruz's Penal Code) is answered from arts. 129-132 of that
  code, and gt-003 (LFT art. 47 as of 2026-11-20, written as a refusal) is answered from the version whose header date
  ADR-109 read (valid from 2026-05-14). Both left for a lawyer. A first branches and multi-issue full run errored
  (Postgres stopped by a restart) and was repeated; the errored runs are kept as `...-adr122-errored-dbdown-...`.
  Eval upkeep, found by the runs: ge3-019 (lease in San Luis Potosí, written as a refusal before ADR-112) re-pointed to
  CCSLP art. 2227; 32 gold and distractor ids re-pointed through the lineage (all `unchanged`) to the versions the daily
  watcher loaded since 2026-12-07 (California Labor Code 2026.12.14, Jalisco, Aguascalientes, US Code, Texas Penal
  Code), whose old suffixes had made "gold cited" fall in golden_v2 and states_v1 although the same articles were
  cited. Checks: pytest 2 563 passed (the τ provenance test now reads the label from `rerank_label`); ruff clean;
  doctor 67/67.
  Consequences: (+) about thirty answers per 250 cases that the gate refused with the right fragment in hand are now
  given, with the same validator; the gate separates covered from absent topics better (AUC 0.905 -> 0.921); (−) a
  few more answers to questions the corpus covers only in part (ge2-018), which the validator cannot see; English
  questions over Spanish law score a little lower (gb1-015); every earlier τ comparison was on the bare-text score.
  Pending: lawyer review of ge2-018, ge3-018 and gt-003; the cross-lingual cases (ADR-079).

- ADR-123 (Accepted 2026-12-22, at the owner's request "sigue con la automatización de las leyes estatales"; decided by
  Claude under the owner's delegation): 22 more state laws are followed by the daily watcher, which can now read a PDF
  from its own text layer and rank file names that carry a day-month-year date; one more is watched by detection.
  Context: after ADR-113/114, 97 of the 266 Mexican laws in the registry moved only when a person brought a file (11 of
  them watched by detection). The freshness report (ADR-111) listed why. Three causes could be fixed in code or by
  finding the source: (a) laws marked inbox-only only because their declared preparation did not exist in the
  registry when they were loaded (Coahuila 2, Nuevo León 2, Chihuahua 2, Guerrero 2, Chiapas 2, Guanajuato 2);
  (b) laws whose stored text was read from the PDF's own text layer, which the watcher could not do (Chiapas 3,
  Veracruz 7, ADR-096/110); (c) Veracruz names each reform NAME + ddmmyyyy, which a numeric `order` ranks wrongly
  (27112026 > 17122026). Options: (A) leave them manual; (B) fix each cause and accept a law only if its official file
  is byte-identical to the stored one (or the listing names it as the newest) AND its declared reading reproduces the
  checksum of the version in use (`scripts/corpus/verify_prep.py`), the ADR-113 acceptance test; (C) also automate
  sources whose listing cannot rank versions (Puebla) or whose reading does not reproduce (rejected: a wrong reading
  would enter as a reform the ADR-103 gate does not catch). Decision: B.
  Built: `app/ingestion/pdf_text.py` (the text-layer reader, moved from the script, which is now its command line);
  `CorpusDoc.reader` (`docling` default, `text_layer`, `text_layer:oaxaca`) used by the watcher and by
  `verify_prep.py`; `listing._order` ranks groups `d`, `m`, `y` as a date (a two-digit year is 20yy). Sources found in
  the official sites, each confirmed by sha256 against the stored raw file: Coahuila coa02.pdf (Civil) and
  coa08_Nuevo_Codigo.pdf (Penal); Nuevo León's Civil Procedure and Administrative Justice files on hcnl.gob.mx; Chihuahua
  archivosCodigos/62 and 63; Guerrero's Penal Code and its electoral law (found on the "leyes ordinarias" page);
  Guanajuato's Constitution and electoral law (the newest S3 id on each law's page, prefixes CPELYSG_ and LIPEEG_);
  Chiapas LEY_0002/0003/0009 (text layer) and LEY_0007/0012 (Docling + `leading-notes`); Veracruz's seven laws from its
  two listing pages (Inicio.php?p=le, ?p=co). Evidence: `verify_prep.py` SAME for all 22 (12 through Docling, 10
  through the text layer); the watcher's dry run "same file as the version in use" for 20 and "a different file is
  available" for Veracruz's Constitution and Penal Code, whose reforms of 2026-12-17 the watcher then ingested
  (CONST_VER 2026.12.17: 509 units unchanged, 9 amended, 2 added, 1 removed; CP_VER 2026.12.17: 910 unchanged, 3 amended,
  5 added; vectors reused for unchanged text; neither held by ADR-103). 11 eval ids re-pointed through the lineage (all
  `unchanged`). Retrieval-only, the four suites with sessions in those states (`golden-20261222T*-adr123-*` vs
  `...-bcgate-bc60-*`): identical case by case ignoring version suffixes, except ge6-005, whose gold id now matches after
  the re-pointing; leakage 0. Tests: `tests/reforms/test_reader_adr123.py` (the date ranks as a date, the held Veracruz
  file is the newest when nothing newer is listed, every text-layer source has an https file, the watcher reads such a
  source from the text layer and never calls Docling); the canary and discovery tests know the 22 followed laws.
  Detect only: Tabasco's Code of Civil Procedure is on the laws page (under the older /wp/ folder), but today's Docling
  prints the code's title on every page, which the stored text never had, and no declared preparation reproduces it:
  the watcher reports a different file and a person brings it.
  Not done (each recorded in MANIFEST.md): Jalisco's Constitution and administrative procedure law (every page of its
  Biblioteca Virtual answered a server error on 2026-12-22); Puebla (its Constitution page also links the 1825, 1861
  and 2021 texts and its codes page is paginated among codes of conduct: a listing would give false alerts); Michoacán
  (http only, ADR-017); Colima, Quintana Roo, Sonora, Tijuana, León, Mérida and Yucatán (lists behind services or
  opaque names); Mexico City (ADR-114); Oaxaca and San Luis Potosí (their sites do not answer automation).
  Consequences: (+) the report goes from 169 to 191 of 266 Mexican laws followed by themselves, 75 manual of which 12
  are watched by detection; two real Veracruz reforms were found and loaded the day the route was built; (−) a Docling
  upgrade that changes how these PDFs are read would make the next reform's text differ from its seed's reading (the
  same risk as every Docling source since ADR-113); Veracruz's names may change form (a layout failure is reported,
  never a guess). Pending: a person reviews each site's terms of use; Jalisco when its site answers; Puebla by
  detection if a per-law page with only the current file is found.

- ADR-124 (Accepted 2026-12-30, at the owner's report that the ETL canary fails every day; decided by Claude under the
  owner's delegation): The canary lists as "offsite" the hosts that never answer GitHub's addresses, and Morelos'
  files are requested with the Referer of the compilation's own site.
  Context: the daily canary (ADR-029) has failed every run since 2026-11-30, so its tracking issue (#39) received a
  comment a day and stopped meaning anything. The run of 2026-12-30 (`52805735800`) reported 50 of 336 sources with
  problems, all real outcomes, not a defect of the exit code: (a) 41 laws on six hosts (data.consejeria.cdmx.gob.mx,
  legislacion.edomex.gob.mx, congresodetlaxcala.gob.mx, www.cbcs.gob.mx, www.congreso-hidalgo.gob.mx,
  www.congresogto.gob.mx) whose robots.txt gives no answer at all to GitHub's runners, on every run since they were
  added; the watcher on the demo machine read the same files the same day (source_checks of 2026-12-27 and 2026-12-30:
  `unchanged`), and from this PC five of the six answered at once (the State of Mexico's host answers intermittently
  from here too); (b) Morelos' 9 laws: since between 11:02 and 17:46 UTC of 2026-12-30, marcojuridico.morelos.gob.mx
  answers a download that does not come from its own pages with a redirect to a 404 page (protection against links
  from other sites); with the Referer of the site the 9 files come back byte-identical to the stored ones
  (SHA256SUMS). robots.txt of the host is absent (404: everything allowed, RFC 9309). The next local watcher run would
  have failed on them too. Options for (a): (A) keep failing (the alarm stays useless); (B) self-hosted runner on the
  demo machine (ADR-029 B, rejected then for running GitHub's jobs on the machine with the database); (C) a closed,
  measured list of hosts whose SILENCE (no connection, no robots.txt) is reported as "offsite", listed and not a
  failure, while any HTTP status or a changed page from them is still a failure, and the demo machine's watcher keeps
  checking them (a failure there reaches `doctor`, ADR-115). Veracruz's host (www.legisver.gob.mx, followed since
  ADR-123, so never checked by the canary on master) was silent the same way on this branch's first GitHub run
  (`52845353528`) while it answered from this PC and the local watcher read it that morning; it is the seventh host,
  on one run's evidence. For (b): (A) make the 9 laws inbox-only; (B) declare the
  site's own page as the Referer of those files, as a browser following its link sends it. Decision: C and B.
  Built: `canary.OFFSITE_HOSTS` and `canary.offsite()` (outcome "offsite", "🌎 solo desde México"; the headline says
  how many sources GitHub could not reach); `CorpusDoc.referer` (None everywhere but the 9 Morelos laws:
  `_MOR_REF`), sent by `UrllibFetcher.get(..., referer=)` on the watcher's download, the canary's HEAD and
  `watch --check-urls`; the workflow's closing comment follows the new headline. Evidence: 7 tests in
  `tests/reforms/test_offsite_adr124.py` (silence from a listed host is offsite and the report says so; a 404, a
  changed page or another host stay failures; the listed hosts are hosts of the registry; the canary marks a silent
  listed host; the 9 Morelos laws, and only they, carry the Referer, and the canary sends it; the fetcher sends a
  Referer only when asked; the watcher downloads with it); the live canary on the 50 laws from this PC: 43 ok, the
  State of Mexico's 7 offsite (its host silent at that moment); the canary on GitHub for this branch
  (`52845353528`, before Veracruz was listed): 7 of 342 sources with problems, all Veracruz, and 43 offsite; full
  suite 2 574 passed.
  Consequences: (+) the canary fails again only for something GitHub can actually see; Morelos is followed again;
  (−) a real outage of an offsite host is no longer seen by the canary, only by the watcher on the demo machine (when it
  is off, nothing sees it); a host is added to the list only with the same evidence (silent from GitHub on every run,
  read by the local watcher); sending a Referer is a header the source asks for, not a way around a refusal: the
  file is the one the site's own pages link, and robots.txt allows it. Pending: a person reviews Morelos' terms of
  use; the State of Mexico's host if it stays silent from Mexico too.

- ADR-125 (Accepted 2026-12-31, at the owner's request "sigue con los ADRs pendientes"; decided by Claude under the
  owner's delegation): Colima's seven laws and Sonora's eight are followed by the watcher through the lists their
  official pages are built from (the services the owner authorized on 2026-12-01), and a listing ranks dates whose
  month is written in Spanish.
  Context: ADR-111 phase 2 left both states manual (ADR-123: "lists behind services or opaque names"), so a reform of
  any of their 15 laws was seen only when a person brought the file. Colima's legislation page builds each section's
  list from its own `plantilla_datos.php` (`v=constitucion|codigos|leyesestatales`); each reform is a new file named
  by its date with a Spanish month ("Constitucion_21noviembre2026.pdf", "codigo_procedimiento_civiles_17JUL2021.pdf",
  "codigo_fiscal_estatal_12JULIO2025_.pdf"). Sonora's laws page is built from the Congress' public JSON service
  (`publico/ley?...&expand=archivos`), whose record for each law (`idLey`) names its current PDF and Word by an
  opaque uuid (`publico/descarga?uuid=`). robots.txt allows every URL read (both hosts).
  Options: (A) keep them manual; (B) detect only (ADR-114: the person still brings the file); (C) follow them: for
  Colima, the ADR-066 listing with a date pattern whose month may be a name; for Sonora, a declared record of the
  JSON list (`CorpusDoc.listing_api = (idLey, "pdf"|"doc")`) instead of turning the JSON into made-up links. Decision: C.
  Built: `listing._order` reads a month name by its first three letters (`ene` ... `dic`, `set` for "setiembre"; a
  name that is no month leaves the link unranked: never a guessed date); `listing.api_listed` returns the law's file
  only when the answer is that JSON, the list is not cut short (`paginacion.total` above the records returned), the
  law has exactly one record, it is not repealed and its id is a uuid (else a layout failure); `listing.find_listed`
  is what the watcher and the canary call, and a JSON result must still match `listing_pattern` and be https. The
  registry declares, for each Sonora law, the format its stored text was read from (Word: Constitution, Penal, Fiscal,
  electoral law; PDF: the other four), so the next version is read the same way; Colima's Civil Procedure Code
  declares `plural-headings`; Colima's municipal fiscal code (`COD_FISC_...`) is not matched.
  Evidence: the 15 files the lists link today are byte-identical to the stored ones (SHA256SUMS); the live canary from
  this PC: 15 ok, "newest listed file"; `watch --dry-run`: 15 "same file as the version in use"; `verify_prep.py`:
  SAME for Sonora's 8 and for 6 of Colima's 7. CC_COL differs in one unit only: the stored text reads "Artículo.
  669.-" (ADR-098's stray period) where today's Docling reads "Artículo 669.-" (structure identical, 4 361 nodes), so
  the next reform would have reported art. 669 as amended for a period; it was re-read now through the ADR-106 route
  (`watch --reparse CC_COL`, its own stored PDF): version 2025.05.17r104246, 3 166 units unchanged, 1 amended (art.
  669), 3 167 of 3 168 vectors reused; the two gold ids of `golden_mx_states4_v1` re-pointed through the lineage
  (same text); retrieval-only `golden-20261231T190412Z-adr125` vs `golden-20261222T070934Z-adr123-golden_mx_states4_v1`:
  no case flipped, leakage 0. Tests: `tests/reforms/test_colima_adr125.py` (20: every law of
  both states followed; the held file is the newest on today's codes list; a Spanish month ranks by date; "setiembre"
  is September; an unreadable month is never ranked; the municipal fiscal code is not the state's; a new uuid is the
  law's new file; a missing, doubled or repealed record, a non-uuid id, a cut-short list or an HTML answer is a
  layout failure; a link off the pattern is refused; the watcher follows a JSON list to the new file); full suite
  2 594 passed.
  Consequences: (+) the report goes from 191 to 206 of 266 Mexican laws followed by themselves; (−) a Docling upgrade
  can make a future reform's reading differ from the stored one (the risk of every Docling source since ADR-113);
  Sonora's uuids say nothing about the version, so a re-upload of the same text with a new uuid is downloaded and
  found "new file, same legal text"; whether both hosts answer GitHub's addresses is known only after the canary's
  first run (if silent, they join `OFFSITE_HOSTS` with ADR-124's evidence). Pending: a person reviews both sites'
  terms of use.

JWT → middleware sets app.tenant_id → SessionContext validated → jurisdiction predicate →
hybrid search (prefiltered) → RRF → rerank → τ check → parent expansion → prompt composer →
LiteLLM → citation validator → audit log → response.
Never reorder: predicate BEFORE vector search, validator AFTER generation, always.
