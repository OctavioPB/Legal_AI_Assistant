# Legal AI Assistant — development guide (paths below are from the repo root)

The tracked source of the project's engineering rules. A coding agent's local `.claude/` folder is not
versioned; `python scripts/sync_agent_docs.py` copies these files into it.

## WHAT

Multi-tenant Legal AI SaaS for lawyers in **Mexico (primary)** and **USA (secondary)**.
Two workflows: **Dossier Builder** (grounded legal research with verifiable citations)
and **Adversarial Counterpart** (opposing-counsel sparring). Fully bilingual (es-MX / en-US).

Zero-hallucination contract: the LLM may only assert legal content present in retrieved
fragments, every legal claim carries a `[cite: CITE_ID]`, and a structured refusal
(`<insuficiente>`) is a first-class output — never an error.

## WHY (key architectural decisions — do not relitigate casually)

- **Postgres is the security AND truth perimeter.** One database (PostgreSQL 16) holds
  relational data, vectors (`pgvector` HNSW) and full-text (`tsvector`). Reason: RLS covers
  all three with a single verifiable isolation mechanism. No external vector DB until
  scale demands it (>50M chunks) — a second store means a second isolation boundary to keep
  in sync.
- **Multi-tenancy = pooled model + RLS** (`FORCE ROW LEVEL SECURITY`, `SET LOCAL
  app.tenant_id` per transaction). Public laws live under the synthetic `PUBLIC_CORPUS`
  tenant; client files under the firm's real tenant. Attorney-client privilege is why this
  lives in the DB, not in app code.
- **Jurisdiction filtering is HARD SQL pre-filtering, never post-filtering.** Columns
  `country / level / state_code / municipality / is_current` are typed + indexed on
  `chunks`. Selecting a municipality stacks UP (municipal + its state + federal), never
  sideways (never a sibling state). Logic lives ONLY in `build_jurisdiction_predicate()`.
- **Chunking follows legal structure, not token windows.** Docling parses PDF layout →
  legal normalizer maps to node types (libro/título/capítulo/artículo/fracción/inciso,
  or US §/subsection) in an `ltree`. Retrieval unit = deepest self-contained node
  (fracción); context unit = parent artículo (parent expansion). Chunk text is prefixed
  with its hierarchy breadcrumb before embedding.
- **Hybrid search is mandatory:** semantic (Cohere embed-v3 multilingual, cross-lingual
  by design) + lexical (`tsvector`) fused with RRF, then cross-encoder rerank. Legal IDs
  ("art. 123 apartado B", "§ 1983") are lexical signals embeddings blur.
- **LiteLLM proxy routes task aliases, not providers** (`drafting-primary`,
  `adversarial-primary`, `cheap-utility`). Which model backs an alias is decided by
  golden-dataset metrics (citation precision, refusal accuracy), not vibes.
- **Prompts are versioned code**, composed in layers: fixed anti-hallucination core →
  workflow → persona → session ({Language}/{Jurisdiction} from closed catalogs only —
  never free user text inside a system prompt).
- **Post-generation citation validator** rejects any `[cite: X]` not in the retrieved set
  of THAT query; one regeneration retry, then refusal. See `docs/engineering/rag.md`.

## HOW (uv-managed)

```bash
uv sync                                   # install deps (locked)
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000   # API (local only); `fastapi dev app/main.py` also works
docker compose up -d postgres redis       # infra (pg16 + pgvector)
uv run alembic upgrade head               # migrations (separate role, BYPASSRLS-free app role)
uv run celery -A app.workers worker -Q ingestion   # ingestion workers   [NOT BUILT YET: WS2.T01]

uv run python -m app.doctor               # executable invariants: RLS/roles/extensions/versions/aliases (WS0.T09)
"Iniciar Legal AI.cmd" / "Detener Legal AI.cmd"   # double-click launchers for non-technical users (wrap dev-up.ps1)
powershell -ExecutionPolicy Bypass -File scripts/dev-up.ps1 -Lan; uv run python -m app.lan pair|devices|revoke <id>   # ADR-083: LAN mode (off by default), paired devices on the home network
powershell -ExecutionPolicy Bypass -File scripts/dev-up.ps1 -Remote; uv run python -m app.lan pair --remote   # ADR-117: lawyers elsewhere through Tailscale Funnel (off by default; one-time https link + account)
powershell -ExecutionPolicy Bypass -File scripts/dev-up.ps1 [-Status|-Stop [-All]]   # idempotent: tools, ports, compose, migrate, models+pins, doctor, seed, demo user, build, launch (WS0.T10; no .sh yet)
uv run mypy app                           # strict typing
uv run python -m app.prompts.composer verify       # prompt versions match their pinned hashes
uv run python -m evals.prompt_sandbox --case gd-0001   # render the full composed prompt

uv run pytest                             # full suite: needs `docker compose up -d postgres redis` (an unreachable DB FAILS, never skips);
                                          # sockets disabled except loopback; LLM/embedder are fakes
uv run pytest tests/tenancy/test_tenant_isolation.py       # cross-tenant leak test (must pass ALWAYS)
uv run pytest tests/rag/test_jurisdiction_predicate.py # property tests for the hard pre-filter

uv run python -m evals.run --suite golden [--tag x] [--retrieval-only] [--preflight-only]   # golden suite (required for prompt PRs); --compare A B; evals.review_sheet --run <id>
uv run python -m evals.run --file evals/golden/golden_states_v1.jsonl [--retrieval-only]   # ADR-053: the four MX and three US states added 2026-11-28
uv run python -m evals.run --file evals/golden/golden_federal_codes_v1.jsonl [--retrieval-only]   # ADR-076: CCOM, LGSM, LGTOC, CNPP, CNPCF
uv run python -m evals.run --file evals/golden/golden_branches_v1.jsonl [--retrieval-only]   # ADR-092: amparo, administrative, immigration, tax, electoral laws
PLANNER_WORKFLOWS='["conversar","dossier_builder"]' uv run python -m evals.run --file evals/golden/golden_multi_issue_v1.jsonl   # ADR-056: planner (off by default, not adopted)
uv run python -I scripts/corpus/extract_us_statutes.py tx|fl|az|az-const|wa|wa-const|il <src> <out.txt> [--prefix pe]   # official state statute files -> the US grammar's dump format (ADR-053, 095, 096)
uv run python scripts/corpus/extract_us_statutes.py nm|nm-const <chapter.pdf> <out.txt>   # New Mexico NMSA chapters / Constitution from NMOneSource PDFs (ADR-096; needs pypdfium2)
uv run python scripts/corpus/pdf_text_layer.py <in.pdf> <out.txt>   # a PDF's own text layer when Docling mixed its lines (ADR-096, MANIFEST.md)
uv run python -I scripts/corpus/extract_uscode.py <usc.xml> <out.txt> --title 8 --select /us/usc/t8/ch12   # US Code release point (USLM) -> dump format (ADR-095)
uv run python -I scripts/corpus/extract_us_constitution.py | extract_fl_constitution.py ; PYTHONPATH=. uv run python scripts/corpus/extract_ca_constitution.py <pubinfo.zip> <out>   # constitutions (ADR-095)
uv run python -I scripts/corpus/prep_mx_state_text.py bare-articles|yucatan|history-items|repealed-run|titled-articles|leading-notes|decree-notes|plural-headings|dotted-index|page-headers|ojp-front|morelos|nayarit|cdmx <in> <out>   # declared per-source preparation of a state text (ADR-095, MANIFEST.md)
uv run python -m evals.run --file evals/golden/golden_mx_states2_v1.jsonl | golden_us_branches_v1.jsonl [--retrieval-only]   # ADR-095: six more states + Mérida; US law by branch
uv run python -m evals.run --file evals/golden/golden_mx_states3_v1.jsonl | golden_us_states2_v1.jsonl [--retrieval-only]   # ADR-096: five more states, Tijuana, León; IL, WA, NM, AZ
uv run python -m evals.run --file evals/golden/golden_mx_states4_v1.jsonl [--retrieval-only]   # ADR-097: DGO, QROO, COL, CAMP, GRO, PUE
uv run python -m evals.run --file evals/golden/golden_mx_states5_v1.jsonl [--retrieval-only]   # ADR-098: TAB, HGO, TLAX
uv run python -m evals.run --file evals/golden/golden_mx_states6_v1.jsonl [--retrieval-only]   # ADR-100: NAY, MOR, CDMX refusals
uv run python -m evals.run --file evals/golden/golden_mx_states7_v1.jsonl [--retrieval-only]   # ADR-101: Mexico City (inbox)
uv run python -m evals.run --suite golden --model-profile qwen|gemma|claude   # ADR-024: measure a profile; copy the headline numbers to config/model_measurements.yaml
# Claude profile (ADR-024, remote, opt-in): ANTHROPIC_API_KEY in .env + `uv add anthropic` + firm admin enables it in Ajustes
uv run python -m app.ingestion.seed [--only LFT]   # embed + load the demo corpus (needs `ollama pull bge-m3`; ~18 min for all 15)
uv run python -m app.orchestration.pins [--check]  # (re)pin the local models from the Ollama runtime / detect drift
uv run python -m app.ingestion.rebuild status|build [--note T] [--tree-fallback]|fill N|activate N|rollback|prune N   # ADR-006: next index generation built aside, switched atomically (superuser step)
uv run python -m app.demo                          # demo firm + user (random password shown once -> .demo-credentials)
uv run python -m evals.reviews summary|agreement|candidates ana.json=lawyer:ana [luis.json=lawyer:luis] [--out f.jsonl]   # ADR-094: lawyers' grades, downloaded by each lawyer from Ajustes
uv run python -m app.accounts create-firm|list|add-user|set-plan|replace-admin|disable-user|enable-user|reset-password|suspend|activate|offboard ...   # ADR-071: the operator's account command (one admin per firm, seats per plan)
uv run python -m evals.calibrate_tau [--reranker cross] [--write]   # calibrate the refusal threshold from the probe sets (also sweeps the m-fragment gate, ADR-007; records the index generation)
TYPED_RECORDS_WORKFLOWS='[]' uv run python -m evals.run --suite golden --tag x   # ADR-033: typed records are the default for Dossier Builder on local clients; '[]' measures free text
uv run pytest -m live                              # real local models (Ollama must be running)
uv run python -m app.ingestion.watch [--only LFT] [--dry-run] [--check-urls] [--if-stale 20] [--no-indexes] [--accept-moved KEY] [--reparse KEY]   # reform watcher (ADR-017/026; the ONLY job with network: official URLs of corpus.py + indexes.py; a version whose articles swapped texts is held, ADR-103; --reparse: the version in use's source dropped in the inbox enters as a new version when a grammar fix reads it differently, ADR-106)
uv run python -m evals.e2e.run_case laboral_01 --credentials .demo-credentials [--keep] && uv run python -m evals.e2e.review evals/e2e/runs/<run>.json   # end-to-end case + lawyer review packet (docs/evaluation/EVALUACION-E2E.md)
uv run python -m evals.e2e.debate laboral_01 --credentials .demo-credentials [--rounds 3] | --rescore <run.json>   # ADR-058: automatic debates scored by code
uv run --no-project --isolated python -m app.ingestion.canary [--report r.md]   # ADR-029: read-only check of every official/news source with the real readers (daily in .github/workflows/etl-canary.yml)
uv run python -m app.news.pipeline [--dry-run]     # ADR-027: legal news feed (30 items, fixed rules, sources' own text); runs after the watcher in -WatchReforms
uv run python -m app.ingestion.discover list [--status new] [--search aguas] | approve DIP_FED:LGAg --domain environmental --by NAME | dismiss ...   # ADR-026: laws found in official indexes; approval = operator only
powershell -File scripts/dev-up.ps1 -ScheduleReforms | -UnscheduleReforms | -WatchReforms [-DryRun]   # daily 03:00 Windows task / run the reform check now
# firm documents (ADR-025): uploaded from the web (/documentos) -> POST /files; no CLI. One background thread, status in `client_files`
uv run python -m app.ingestion.cli parse|clean|chunks ...   # `ingest <pdf>` is NOT BUILT YET (WS2.T01/T06); store.ingest_document is the library entry point
uv run ruff check --fix && uv run ruff format      # lint/format

cd web && npm install && npm run dev      # frontend (Next.js), http://localhost:3000
cd web && npm test && npx tsc --noEmit    # UI guards (catalog parity, literals, external URLs, Brand.md tokens/contrast)
cd web && npm run build && (API_URL=http://127.0.0.1:8999 npx next start -H 127.0.0.1 -p 3101 &) && BASE_URL=http://127.0.0.1:3101 npm run e2e   # UI shell in Edge, API unreachable on purpose: i18n, a11y (axe), CSP, keyboard
cd web && npm run e2e:full                # Edge + real API + local models on :3100 (minutes)
```

## Non-negotiable invariants

1. Never write a query path that bypasses RLS or takes `state_code`/`municipality` from
   free text (catalog lookups only).
2. Never merge changes to prompts, chunker, embeddings or router without running the
   golden eval suite. Prompt files live in `app/prompts/` and are immutable per version.
3. `cite_id` is immutable once ingested. Reforms create a new version and flip
   `is_current`; nothing is deleted.
4. The refusal path is a feature. Do not "improve helpfulness" by weakening it.
5. **Never mix vectors or chunks from different versions.** Every chunk records
   `embedding_model`, `embedding_revision`, `chunker_version` and the chunking thresholds it was
   built with; retrieval filters on the ACTIVE embedding version and ingestion refuses to write a
   different one into the live set. A model/chunker/threshold change = full re-embed built aside
   and swapped in, never in place (ADR-006).
6. **The system verifies the model; the model never verifies itself.** Refusal text, citation
   existence, verbatim-quote checks and coverage are code, not instructions. A refusal is never
   "the model explaining in its own words that nothing was found" (ADR-007).

## Per-session workflow

1. Read `docs/planning/PLAN.md`; find the first pending task (`[ ]`/`[~]`) of the active workstream.
2. If the task needs a decision not in the ADR log, propose it (options + cost + recommendation)
   and wait for the user's choice before implementing. Use the `decision-record` skill.
3. Implement with tests. Run `pytest`, `ruff`, and the isolation test.
4. If you touched prompts, chunker, embeddings, retrieval params or the router: golden eval
   BEFORE and AFTER, both numbers recorded (`eval-runner` skill). 1–2 cases of difference is noise
   — say so, do not claim an improvement.
5. Mark the task in `docs/planning/PLAN.md` and add a dated line to its Log.
6. If the code contradicts an accepted ADR, point it out; never silently fix it either way.
7. The rules, the ADR log and the procedures are edited under `docs/engineering/` (tracked); then
   `python scripts/sync_agent_docs.py` refreshes the agent's local, untracked `.claude/` copy.

## Lessons carried over from Library-RAG (details: `docs/research/lessons-from-library-rag.md`)

Measured on a sibling local-RAG project (same zero-hallucination contract). Treat as known pitfalls.

- **Measure each piece, keep only what earns its place.** Baseline arms separately (semantic →
  +lexical → +RRF → +rerank) before tuning. Plausible ideas lost when measured there: map-reduce
  as default synthesis (fidelity 0.87 → 0.58, stopped abstaining), equal-weight fusion of
  rewritten/translated queries (−6 to −11 pts recall). See ADR-008/009.
- **Small eval sets are noisy.** With ~25–70 cases, one case ≈ 1.5–4 points. Report per category;
  a gain that sinks one category (e.g. exact-term lookups) is a regression in disguise.
- **Golden sets drift toward what the system already does well.** Cases written by the model from
  the corpus inherit its vocabulary. Lawyers author or approve cases; every case carries
  `authored_by` / `reviewed_by`. A reference error looks like a system error (recall 0.43 → 0.81
  once missing alternative sources were credited): fix the eval before optimizing.
- **Eval tooling has bugs too.** Review sheets must show the FULL text of each cited fragment
  (a 400-char truncation made faithfulness unverifiable); the harness itself has tests.
- **Small/cheap models copy placeholders and invent citations** when allowed to add unmarked
  content. The validator rejects orphan placeholders (`[cite: X]`, `[cite: CITE_ID]`), and any
  model addition must be marked (`[razonamiento estratégico]`), never silently uncited.
- **A citation that exists ≠ a faithful paraphrase.** Check quoted statute text verbatim against
  the cited fragment (accent/case/whitespace-folded, ≥ N consecutive words). Residual risk (right
  cite, inverted summary) is declared in the blueprint §12, not hidden.
- **Embedding windows truncate silently.** `chunk max_tokens` must not exceed the embedder's input
  limit; oversized chunks are logged and measured, never assumed fine.
- **Navigation is not content.** Índices, tablas de contenido and similar chunks are flagged and
  excluded at query time; big codes win lexical arms by title weight — tune the breadcrumb weight
  with evidence, do not guess.
- **Calibrate τ by hand first** with two probe sets (covered vs absent topics) and several
  wordings per topic: scores swing 0.06 vs 0.82 for synonyms of the same subject.
- **Invariants must be executable.** Library-RAG's `doctor` turns rules into checks (extension
  loads, accent folding works, model digest matches, context is large enough). Ours checks roles,
  FORCE RLS, extensions, active embedding generation, pinned aliases; CI and demos run it.
- **Pin models from the provider's docs, not from memory.** Verified name, version and date go
  in settings; the resolved id is stored with every eval run and trace.
- **Make runs reproducible.** Stable tie-breaks, commit + `dirty` flag, per-case results, and
  repeated runs for LLM-dependent categories; otherwise a "gain" may be run-to-run variance.
- **One ingest per source, failures isolated, rebuilds aside.** Lock with lease, per-document
  transactions, `failed[]` without aborting, post-ingest integrity check, unchanged re-run = free.
- **Thresholds named in an ADR must be watched.** Library-RAG passed its own "revisit at 200k
  chunks" tripwire (≈697k) without noticing. Ops tracks every ADR tripwire (WS7.T05).

## Progressive disclosure — read on demand, not upfront

- `docs/engineering/architecture.md` — component map, service boundaries, ADR log
- `docs/engineering/multi-tenancy.md` — RLS policies, roles, tenant test harness
- `docs/engineering/rag.md` — chunker rules, retrieval params, citation validator spec
- `docs/engineering/jurisdictions.md` — catalog semantics, predicate builder contract
- `docs/engineering/prompts.md` — layer composition, versioning, injection rules
- `docs/engineering/style.md` — Python/SQL conventions, i18n rules
- `docs/engineering/procedures/eval-runner.md` — how to run/extend the golden dataset; before/after protocol
- `docs/engineering/procedures/prompt-lab.md` — prompt iteration workflow (never edit prod templates)
- `docs/engineering/procedures/decision-record.md` — how to propose/write/supersede ADRs
- `docs/engineering/procedures/legal-chunking.md` — legal-structure chunker procedure, fixtures, versioning
- `docs/research/lessons-from-library-rag.md` — lessons imported from the sibling project, with sources
- `docs/architecture/LegalAI-System-Architecture.md` — full blueprint (source of truth for design)

- `docs/README.md` — index of every document by folder; `CONTRIBUTING.md` — setup, checks, where code and tests go (ADR-116)
- `docs/planning/PLAN.md` — workstreams y tasks de 0 a demo
- `docs/design/Brand.md` — fuente de verdad de UI/Frontend (obligatoria para todo PR de UI)
- `docs/planning/ROADMAP.md` — features futuros fuera de scope (con anti-roadmap)
- `docs/product/PITCH.md` — propósito de la solución + spec de ingeniería
- `docs/evaluation/EVALUACION-E2E.md` — casos de extremo a extremo y su revisión por abogados (E2E-LAB-01)
