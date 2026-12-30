# Engineering overview

> Technical reference for [Legal AI Assistant](../../README.md).

## The contract

| Rule | How it is enforced |
|---|---|
| A legal claim needs a citation to a retrieved fragment | A validator parses every `[cite: ID]` and rejects ids that were not shown to the model in this query. One regeneration, then refusal. |
| Quoted statute text must be verbatim | Quotations are compared with the cited fragment after folding accents, case and whitespace. |
| No answer without evidence | A calibrated threshold on the rerank score refuses before any model call. |
| The model never verifies itself | Refusal text, citation existence, quotation checks and coverage are code. |
| One firm never sees another firm's data | Row-level security with `FORCE`, fail-closed policies, and a test that seeds two firms with overlapping content. |
| A jurisdiction never leaks into another | A SQL pre-filter built in one function from a closed catalog. Selecting a municipality adds its state and the federation, never a sibling. |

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
[docs/engineering/architecture.md](architecture.md). The full design is in
[docs/architecture/LegalAI-System-Architecture.md](../../docs/architecture/LegalAI-System-Architecture.md), which opens with
a table of where the build departs from it.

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
[docs/operations/LOCAL_DEMO.md](../../docs/operations/LOCAL_DEMO.md).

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
migrations, with the production roles. CI ([.github/workflows/ci.yml](../../.github/workflows/ci.yml)) runs
lint, types, the whole backend suite on a real PostgreSQL, the web guards, a production build and the
browser checks on every pull request. A daily read-only canary
([.github/workflows/etl-canary.yml](../../.github/workflows/etl-canary.yml)) checks every official and news source.

## Documentation

An index of every document, by topic, is in [docs/README.md](../../docs/README.md). How to set up, test and
contribute: [CONTRIBUTING.md](../../CONTRIBUTING.md).

| Document | What it is |
|---|---|
| [docs/research/thesis/Thesis-v3.pdf](../../docs/research/thesis/Thesis-v3.pdf) | Academic review, third edition (31 pages): 94 decisions, 33 laws in eight branches, seven suites with exact intervals, the verification receipt, the interface rebuilt for lawyers, grading by lawyers, a gateway defect the tests could not see, threats to validity |
| [docs/research/thesis/Thesis-v3-esp.pdf](../../docs/research/thesis/Thesis-v3-esp.pdf) | The third edition in Spanish |
| [docs/research/thesis/Thesis-v2.pdf](../../docs/research/thesis/Thesis-v2.pdf) | Academic review, second edition (27 pages): 64 decisions, 15 laws, five suites with exact intervals, agent features, a live data defect traced and fixed, threats to validity |
| [docs/research/thesis/Thesis-v2-esp.pdf](../../docs/research/thesis/Thesis-v2-esp.pdf) | The second edition in Spanish |
| [docs/research/thesis/Thesis.pdf](../../docs/research/thesis/Thesis.pdf) | Academic review, first edition (22 pages): context, business value, engineering, the 29 decisions and their evidence, evaluation, an end-to-end case and an honest conclusion on the project's value |
| [docs/research/thesis/Thesis-esp.pdf](../../docs/research/thesis/Thesis-esp.pdf) | The first edition in Spanish |
| [docs/product/PITCH.md](../../docs/product/PITCH.md) | The problem, the solution, why it can be trusted, the engineering spec and the current state |
| [docs/architecture/LegalAI-System-Architecture.md](../../docs/architecture/LegalAI-System-Architecture.md) | The full design blueprint: data model, multi-tenancy, retrieval, prompts, validation. Opens with where the build departs from it |
| [docs/engineering/architecture.md](architecture.md) | Component map and the append-only log of the 94 architecture decisions (ADR) |
| [docs/engineering/DEVELOPMENT.md](DEVELOPMENT.md) | The non-negotiable invariants, every command, and the per-session workflow |
| [docs/engineering/rag.md](rag.md) | Chunker rules, retrieval defaults, and the citation validator specification |
| [docs/engineering/multi-tenancy.md](multi-tenancy.md) | Row-level-security policies, roles, anchors and the tenant isolation test |
| [docs/engineering/jurisdictions.md](jurisdictions.md) | Jurisdiction catalog semantics and the predicate builder contract |
| [docs/engineering/prompts.md](prompts.md) | Prompt layers, versioning, pinning and injection rules |
| [docs/engineering/style.md](style.md) | Code, test and i18n conventions |
| [docs/planning/PLAN.md](../../docs/planning/PLAN.md) | Workstreams and tasks from zero to demo, with a dated log of what was done |
| [docs/evaluation/EVALUACION-E2E.md](../../docs/evaluation/EVALUACION-E2E.md) | The end-to-end labor case and how a lawyer reviews it |
| [evals/e2e/README.md](../../evals/e2e/README.md) | How to run an end-to-end case and build the review packet |
| [evals/golden/README.md](../../evals/golden/README.md) | The golden set: schema, status and commands |
| [docs/operations/LOCAL_DEMO.md](../../docs/operations/LOCAL_DEMO.md) | Running the demo on one machine, with troubleshooting |
| [docs/design/Brand.md](../../docs/design/Brand.md) | The source of truth for the interface: colour, type, components, screens |
| [docs/research/RESEARCH.md](../../docs/research/RESEARCH.md) | Techniques proposed to close the review's weaknesses (applicability, faithfulness, calibrated refusal, statistics, retrieval, value study) to improve speed and precision, and to retrieve the law as of a date, with sources and ADR-031 to ADR-050 |
| [docs/planning/ROADMAP.md](../../docs/planning/ROADMAP.md) | Future work in three horizons, and the anti-roadmap of what will not be built |
| [docs/research/lessons-from-library-rag.md](../../docs/research/lessons-from-library-rag.md) | Lessons imported from the sibling project, and what was deliberately not imported |
| [docs/engineering/procedures/](procedures/) | Working procedures: eval runner, prompt lab, decision records, legal chunking, onboarding a jurisdiction, running the golden suite |
| [LICENSE](../../LICENSE) | Proprietary, all rights reserved |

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
