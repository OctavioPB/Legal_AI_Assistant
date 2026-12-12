# Documentation

Documents by topic. The engineering rules and the decision log are the binding ones; the rest explain,
plan or record.

| Folder | Document | What it is |
|---|---|---|
| [engineering/](engineering/) | [DEVELOPMENT.md](engineering/DEVELOPMENT.md) | The development guide: what, why, how to run every command, the non-negotiable invariants |
| | [architecture.md](engineering/architecture.md) | Service boundaries, interfaces and the decision log (ADR-001 onward, append-only) |
| | [multi-tenancy.md](engineering/multi-tenancy.md) · [jurisdictions.md](engineering/jurisdictions.md) | Row-level security and roles; the jurisdiction catalog and its stacking rules |
| | [rag.md](engineering/rag.md) · [prompts.md](engineering/prompts.md) · [style.md](engineering/style.md) | Chunker, retrieval and validator rules; prompt layers and versioning; code conventions |
| | [procedures/](engineering/procedures/) | Step-by-step procedures: eval runner, golden run, prompt lab, legal chunking, new jurisdiction, decision records |
| [architecture/](architecture/) | [LegalAI-System-Architecture.md](architecture/LegalAI-System-Architecture.md) | The full design blueprint (the source of truth for design) |
| [design/](design/) | [Brand.md](design/Brand.md) | The interface's source of truth; every UI change conforms to it |
| [planning/](planning/) | [PLAN.md](planning/PLAN.md) · [ROADMAP.md](planning/ROADMAP.md) | Workstreams, tasks and the dated work log; features out of scope, with the anti-roadmap |
| [product/](product/) | [PITCH.md](product/PITCH.md) | Purpose of the product and its engineering summary |
| [evaluation/](evaluation/) | [EVALUACION-E2E.md](evaluation/EVALUACION-E2E.md) | End-to-end cases and their review by lawyers |
| [operations/](operations/) | [LOCAL_DEMO.md](operations/LOCAL_DEMO.md) | Running the local demo: models, OCR, LAN mode, scheduled reform watch |
| | [DEMO-MICHOACAN.md](operations/DEMO-MICHOACAN.md) | Guion (es) para mostrar la app a un abogado, sobre el despacho demo de Morelia que carga `scripts/demo/seed_michoacan.py` |
| | [reports/](operations/reports/) | Freshness reports of the corpus (ADR-111), kept as dated snapshots |
| [research/](research/) | [RESEARCH.md](research/RESEARCH.md) · [lessons-from-library-rag.md](research/lessons-from-library-rag.md) | Literature behind the proposed ADRs; lessons imported from the sibling project |
| | [thesis/](research/thesis/) | The academic write-up of the project (PDF and HTML, Spanish and English) |
| [img/](img/) | | Screenshots used by the README and the thesis |

`docs/engineering/` is also copied into a coding agent's local, untracked `.claude/` folder by
`python scripts/sync_agent_docs.py`; edit the files here, never the copy.

Paths changed on 2026-12-10 (ADR-116). Older entries of the decision log and the work log name the earlier
paths; the mapping is in ADR-116.
