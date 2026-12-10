"""ADR-057: one question compared across the jurisdictions the user picked.

Each jurisdiction is a CELL answered by the ordinary single-answer path (`answer_query`): its own
tenant transaction, its own SessionContext loaded from the closed catalog, its own retrieval under
the jurisdiction predicate, tau gate, validator and system refusal, its own audit row and trace. A
cell can only cite what ITS retrieval returned, so a citation of another jurisdiction is an invalid
id by construction. Nothing here asks a model to compare: the side-by-side view and the list of
where support was found are built by code from the cells. The question text never chooses or
changes a jurisdiction (ADR-055 (1)).

v1 answers every cell with the `conversar` workflow, an existing pinned prompt: no new prompt.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import Engine

from app.agents.budget import Budget
from app.chat.service import ChatDeps, ChatRequest, ChatResult, answer_query, jurisdiction_display
from app.db.session import tenant_transaction
from app.prompts.composer import Persona
from app.rag.context import SessionContext, load_session_context

CellStatus = Literal["answered", "refused", "not_run", "error"]
COMPARE_WORKFLOW: Literal["conversar"] = "conversar"


class CompareError(ValueError):
    """A request the pipeline will not start (a key the API maps to 422)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class CompareRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    query: str
    jurisdiction_ids: tuple[int, ...]
    persona: Persona
    language: Literal["es", "en"] = "es"

    @field_validator("jurisdiction_ids")
    @classmethod
    def _distinct(cls, v: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(v)) != len(v):
            raise ValueError("jurisdictions must be distinct")
        return v


class CompareCell(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction_id: int
    label: str  # catalog names of the stacked scope, e.g. "Federal (México) + Jalisco"
    status: CellStatus
    result: ChatResult | None = None
    reason: str | None = None  # not_run / error: a key ("budget_time", "rate_limited", ...)
    # ADR-054 in a comparison: every citation of an answered cell is a federal-matters-only code
    # (CCF/CPF) although the column is a state. Computed from the citations, shown in the column and
    # in the summary: the column is not the state's own law.
    only_federal_scope: bool = False


class CompareResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    comparison_id: uuid.UUID
    query: str
    cells: tuple[CompareCell, ...]


def only_federal_scope(result: ChatResult) -> bool:
    """An answered cell whose every citation is a federal-matters-only code (ADR-054 notice)."""
    return (
        result.status == "answered"
        and bool(result.citations)
        and all(c.applicability in ("federal_scope", "federal_scope_us") for c in result.citations)
    )


def load_cells(
    engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, req: CompareRequest, max_cells: int
) -> list[tuple[SessionContext, str]]:
    """Every jurisdiction is checked against the catalog BEFORE any model call: an unknown id fails
    the whole request (UnknownJurisdictionError), never one cell after others were answered."""
    if not 2 <= len(req.jurisdiction_ids) <= max_cells:
        raise CompareError("compare_count")
    out: list[tuple[SessionContext, str]] = []
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        for jid in req.jurisdiction_ids:
            ctx = load_session_context(conn, tenant_id, jid, language=req.language)
            out.append((ctx, jurisdiction_display(conn, ctx)))
    return out


def _stage_events(emit: Callable[[str, object], None], index: int) -> Callable[[str], None]:
    def on_stage(stage: str) -> None:
        emit("stage", {"index": index, "stage": stage})

    return on_stage


def compare(
    engine: Engine,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    req: CompareRequest,
    deps: ChatDeps,
    *,
    on_event: Callable[[str, object], None] | None = None,
    before_cell: Callable[[], None] | None = None,
    error_code: Callable[[Exception], str] = lambda _e: "internal",
    clock: Callable[[], float] | None = None,
) -> CompareResult:
    """Answers each cell in turn. `before_cell` (the API's rate limit) may raise: the remaining
    cells are then not run. A failure inside one cell is that cell's error; the others still run."""
    emit = on_event or (lambda _n, _d: None)
    s = deps.settings
    cells_in = load_cells(engine, tenant_id, user_id, req, s.compare_max_jurisdictions)
    budget = (
        Budget(len(cells_in), s.pipeline_max_seconds, clock)
        if clock
        else Budget(len(cells_in), s.pipeline_max_seconds)
    )
    chat = ChatRequest(query=req.query, persona=req.persona, workflow=COMPARE_WORKFLOW)
    cells: list[CompareCell] = []
    stop: str | None = None
    for i, (ctx, label) in enumerate(cells_in):
        stop = stop or budget.exhausted()
        if stop is None and before_cell is not None:
            try:
                before_cell()
            except Exception as exc:
                stop = error_code(exc)
        if stop is not None:
            cell = CompareCell(jurisdiction_id=ctx.jurisdiction_id, label=label,
                               status="not_run", reason=stop)  # fmt: skip
            cells.append(cell)
            emit("cell", {"index": i, **cell.model_dump(mode="json")})
            continue
        budget.take()
        emit("cell_start", {"index": i, "jurisdiction_id": ctx.jurisdiction_id, "label": label})
        try:
            with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
                result = answer_query(conn, ctx, chat, deps, _stage_events(emit, i))
            cell = CompareCell(jurisdiction_id=ctx.jurisdiction_id, label=label,
                               status=result.status, result=result,
                               only_federal_scope=only_federal_scope(result))  # fmt: skip
        except Exception as exc:  # one cell failing never hides the others
            cell = CompareCell(jurisdiction_id=ctx.jurisdiction_id, label=label,
                               status="error", reason=error_code(exc))  # fmt: skip
        cells.append(cell)
        emit("cell", {"index": i, **cell.model_dump(mode="json")})
    return CompareResult(comparison_id=uuid.uuid4(), query=req.query, cells=tuple(cells))
