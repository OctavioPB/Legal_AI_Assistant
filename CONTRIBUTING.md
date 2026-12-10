# Contributing

The rules that bind every change are in [docs/engineering/DEVELOPMENT.md](docs/engineering/DEVELOPMENT.md)
(invariants, commands) and the decision log in [docs/engineering/architecture.md](docs/engineering/architecture.md).
This page is the short path through them.

## Set up

```bash
uv sync                                   # Python 3.12 dependencies (locked)
docker compose up -d postgres redis       # PostgreSQL 16 + pgvector, Redis (loopback only)
uv run alembic upgrade head               # migrations
cd web && npm install                     # the web app
```

For the full local stack with models (Ollama, bge-m3, the drafting model) use
`powershell -ExecutionPolicy Bypass -File scripts/dev-up.ps1`; see [docs/operations/LOCAL_DEMO.md](docs/operations/LOCAL_DEMO.md).

## Checks before a commit

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy app                                         # strict
uv run pytest                                           # needs the database up: an unreachable DB fails, never skips
uv run pytest tests/tenancy/test_tenant_isolation.py tests/rag/test_jurisdiction_predicate.py   # must pass always
cd web && npm test && npx tsc --noEmit                  # UI guards
uv run python -m app.doctor                             # executable invariants
```

A change to prompts, the chunker, embeddings, retrieval parameters or the router also needs the golden suite
before and after, both numbers recorded (`docs/engineering/procedures/eval-runner.md`). One or two cases of
difference is noise: say so.

## Where things go

| Area | Code | Tests |
|---|---|---|
| HTTP routes (thin) | `app/api/` | `tests/api/` |
| Retrieval | `app/rag/` | `tests/rag/` |
| Citation validator | `app/validation/` | `tests/validation/` |
| Prompts (versioned, pinned) | `app/prompts/` | `tests/prompts/` |
| Parsing, grammars, chunker, embedder | `app/ingestion/` | `tests/ingestion/` |
| Reform watcher, canary, listings, freshness | `app/ingestion/` | `tests/reforms/` |
| Conversations, sheets, impact notes | `app/chat/` | `tests/chat/` |
| Pipelines | `app/agents/` | `tests/agents/` |
| Corpus readers (lineage, verifier, regimes) | `app/corpus/` | `tests/corpus/` |
| Schema, roles, RLS, generations | `app/db/` | `tests/db/` |
| Firms, accounts, offboarding | `app/tenancy/`, `app/accounts.py` | `tests/tenancy/` |
| Doctor, tripwires, traces | `app/doctor.py`, `app/ops/`, `app/observability/` | `tests/ops/` |
| Evaluation harness | `evals/` | `tests/evals/` |
| Official text extraction | `scripts/corpus/` | `tests/ingestion/` |

Shared test doubles are in `tests/fakes.py` (deterministic embedder, reranker, LLM); fixtures in
`tests/fixtures/`. Tests run with sockets disabled except loopback; only `@pytest.mark.live` reaches models.

## Rules worth repeating

- Every bug fix ships with a regression test; every parsing bug becomes a fixture first.
- A non-trivial choice is an ADR, appended to the log; an accepted ADR is never edited, only superseded.
- UI work conforms to [docs/design/Brand.md](docs/design/Brand.md); user-facing strings live in the
  es-MX and en-US catalogs.
- Never commit `.env`, `.demo-credentials` or other secrets.
- Edit the engineering docs under `docs/engineering/`, then run `python scripts/sync_agent_docs.py`.

## Commits

Conventional commits (`feat(scope): ...`, `fix(...)`, `chore(...)`, `eval(...)`); prompt changes use
`prompt(scope): ...` and name the eval run.
