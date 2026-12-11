# Scripts

Tools run by hand or by the launchers. Library code lives in `app/`; a script is a thin entry point.

| Script | What it does |
|---|---|
| `dev-up.ps1` | Starts, checks or stops the local stack (`-Status`, `-Stop`, `-Lan`, `-WatchReforms`, `-ScheduleReforms`). The Windows scheduled task and the `.cmd` launchers at the repo root call it by this path: do not move it. |
| `sync_agent_docs.py` | Copies `docs/engineering/` into the agent's untracked `.claude/` folder. |
| `mutation_check.py` | Mutation check of `app/validation/` (ADR-038 A); run in CI. |
| `corpus/` | Extraction and declared preparation of official legal texts (see below). |
| `embed_adapt/` | The embedder-adaptation experiment of ADR-046 (rejected; kept to re-test). |
| `demo/` | `seed_michoacan.py` builds the fictional Morelia demo firm through the real API; `documents.py` writes its synthetic Word documents (guide: `docs/operations/DEMO-MICHOACAN.md`). |

## corpus/

Each turns an official source into the plain-text dump the grammars read, without changing a word of the
law. Every file they produce is listed, with its source and sha256, in `data/corpus/MANIFEST.md`.

| Script | Source |
|---|---|
| `extract_us_statutes.py` | State statute files: Texas, Florida, Arizona, Washington, Illinois, New Mexico (ADR-053, 095, 096) |
| `extract_uscode.py` | United States Code release points in USLM XML (ADR-095) |
| `extract_ca_code.py` · `extract_ca_constitution.py` | California's official bulk archive (ADR-026, 095) |
| `extract_us_constitution.py` · `extract_fl_constitution.py` | The US and Florida constitutions (ADR-095) |
| `pdf_text_layer.py` | A PDF's own text layer, when Docling mixed its lines (ADR-096) |
| `prep_mx_state_text.py` | Command-line wrapper of the declared preparations in `app/ingestion/prep_mx.py` (ADR-095 to 113) |
| `verify_prep.py` | Read-only check that a preparation reproduces the checksum of the version in use (ADR-113) |

Run them from the repo root, e.g. `uv run python -I scripts/corpus/extract_uscode.py <usc.xml> <out.txt> --title 8`.
