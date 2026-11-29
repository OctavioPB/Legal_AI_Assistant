"""ADR-061: a pipeline run in the background, its step state persisted in `pipeline_runs`.

The run is created (status `queued`) in the request, executed by ONE background thread, and read
back by polling. Every write is under RLS with the user anchor of the person who started it, so the
worker can only touch that person's row. After each cell ends, its validated result is written, so a
page reload shows every finished cell; a cell in flight is shown only as progress, never as text.

Cancellation and deletion are read before each cell: the cell already started ends validated or
refused (ADR-055 (5)) and the remaining ones are `not_run` with reason `cancelled`. A run that was
queued or running when the process stopped can never finish: it is reported `interrupted` on read.
"""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine, text

from app.agents.budget import Budget
from app.agents.compare import CompareRequest, compare
from app.agents.debate import StepFn, run_debate
from app.chat.service import ChatDeps
from app.db.session import tenant_transaction

RunStatus = Literal["queued", "running", "done", "cancelled", "failed", "interrupted"]
RunKind = Literal["compare", "debate"]
ACTIVE = ("queued", "running")

# The cell and stage in flight, per run, in THIS process only. Writing them to the row would need a
# second connection while the cell's own transaction is open, and they mean nothing after a restart.
_progress: dict[uuid.UUID, dict[str, Any]] = {}
_progress_lock = threading.Lock()


def _set_progress(run_id: uuid.UUID, value: dict[str, Any] | None) -> None:
    with _progress_lock:
        if value is None:
            _progress.pop(run_id, None)
        else:
            _progress[run_id] = value


def _get_progress(run_id: uuid.UUID) -> dict[str, Any]:
    with _progress_lock:
        return dict(_progress.get(run_id, {}))


class RunCancelledError(Exception):
    """Raised before a cell when the run was cancelled or deleted: the rest are not run."""


class RunOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: uuid.UUID
    kind: RunKind
    status: RunStatus
    query: str  # the question compared, or the argument debated
    jurisdiction_ids: list[int]  # compare only
    conversation_id: uuid.UUID | None = None  # debate only (ADR-058)
    rounds: int | None = None  # debate only
    stop_reason: str | None = None  # debate: why it ended before its last round
    # compare: CompareCell dumps or {jurisdiction_id, label, status: pending};
    # debate: {round, action, status, seq?, reason?}
    cells: list[dict[str, Any]]
    progress: dict[str, Any]  # compare {index, stage}; debate {round, action}
    error_key: str | None
    created_at: datetime
    finished_at: datetime | None


_COLS = "id, kind, status, request, steps, error_key, created_at, finished_at, conversation_id"


def create_run(
    engine: Engine,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: RunKind,
    request: dict[str, Any],
    steps: list[dict[str, Any]],
    conversation_id: uuid.UUID | None = None,
) -> uuid.UUID:
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        run_id: uuid.UUID = conn.execute(
            text(
                "INSERT INTO pipeline_runs (tenant_id, user_id, kind, request, steps, "
                "conversation_id) VALUES (:t, :u, :k, CAST(:r AS jsonb), CAST(:s AS jsonb), :c) "
                "RETURNING id"
            ),
            {
                "t": tenant_id,
                "u": user_id,
                "k": kind,
                "c": conversation_id,
                "r": json.dumps(request, ensure_ascii=False),
                "s": json.dumps(steps, ensure_ascii=False),
            },
        ).scalar_one()
    return run_id


def compare_steps(labels: list[tuple[int, str]]) -> list[dict[str, Any]]:
    return [{"jurisdiction_id": j, "label": lab, "status": "pending"} for j, lab in labels]


def active_debate(
    engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, conv_id: uuid.UUID, since: datetime
) -> uuid.UUID | None:
    """The debate of this conversation still queued or running in THIS process, if any."""
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        rid: uuid.UUID | None = conn.execute(
            text(
                "SELECT id FROM pipeline_runs WHERE conversation_id = :c AND kind = 'debate' "
                "AND status IN ('queued','running') AND created_at >= :since "
                "ORDER BY created_at DESC LIMIT 1"
            ),
            {"c": conv_id, "since": since},
        ).scalar_one_or_none()
    return rid


def latest_debate(
    engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, conv_id: uuid.UUID, since: datetime
) -> RunOut | None:
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        row = conn.execute(
            text(
                f"SELECT {_COLS} FROM pipeline_runs WHERE conversation_id = :c AND kind = 'debate' "
                "ORDER BY created_at DESC, id LIMIT 1"
            ),
            {"c": conv_id},
        ).one_or_none()
    return None if row is None else _out(row, since)


def active_runs(engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, since: datetime) -> int:
    """Runs of this user still queued or running in THIS process (older ones were lost)."""
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        n: int = conn.execute(
            text(
                "SELECT count(*) FROM pipeline_runs WHERE user_id = :u "
                "AND status IN ('queued','running') AND created_at >= :since"
            ),
            {"u": user_id, "since": since},
        ).scalar_one()
    return n


def _update(
    engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, run_id: uuid.UUID, sql: str,
    *, where: str = "true", **params: Any,
) -> bool:  # fmt: skip
    """`sql` and `where` are literals of this module, never request text; values are bound."""
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        r = conn.execute(text(f"UPDATE pipeline_runs SET {sql} WHERE id = :id AND {where}"),
                         {"id": run_id, **params})  # fmt: skip
        return r.rowcount == 1


def _cancelled(engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, run_id: uuid.UUID) -> bool:
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        flag = conn.execute(
            text("SELECT cancel_requested FROM pipeline_runs WHERE id = :id"), {"id": run_id}
        ).scalar_one_or_none()
    return flag is None or bool(flag)  # deleted = cancelled


def execute_compare(
    engine: Engine,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID,
    req: CompareRequest,
    deps: ChatDeps,
    *,
    before_cell: Callable[[], None] | None = None,
    error_code: Callable[[Exception], str] = lambda _e: "internal",
    clock: Callable[[], float] | None = None,
) -> None:
    """The background job. Never raises: every outcome ends in the row's status."""
    started = _update(engine, tenant_id, user_id, run_id, "status = 'running', started_at = now()",
                      where="status = 'queued'")  # fmt: skip
    if not started:
        return  # deleted while queued
    if _cancelled(engine, tenant_id, user_id, run_id):
        _update(engine, tenant_id, user_id, run_id, "status = 'cancelled', finished_at = now()")
        return
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        sql = text("SELECT steps FROM pipeline_runs WHERE id = :id")
        steps: list[dict[str, Any]] = list(conn.execute(sql, {"id": run_id}).scalar_one())

    def on_event(name: str, data: Any) -> None:
        if name in ("cell_start", "stage"):
            _set_progress(run_id, {"index": data["index"], "stage": data.get("stage", "start")})
        elif name == "cell":
            i = data["index"]
            steps[i] = {k: v for k, v in data.items() if k != "index"}
            _update(engine, tenant_id, user_id, run_id, "steps = CAST(:s AS jsonb)",
                    s=json.dumps(steps, ensure_ascii=False))  # fmt: skip

    def guard() -> None:
        if _cancelled(engine, tenant_id, user_id, run_id):
            raise RunCancelledError
        if before_cell is not None:
            before_cell()

    def code(exc: Exception) -> str:
        return "cancelled" if isinstance(exc, RunCancelledError) else error_code(exc)

    try:
        result = compare(engine, tenant_id, user_id, req, deps, on_event=on_event,
                         before_cell=guard, error_code=code, clock=clock)  # fmt: skip
    except Exception as exc:
        _update(engine, tenant_id, user_id, run_id,
                "status = 'failed', error_key = :e, finished_at = now()",
                e=error_code(exc)[:80])  # fmt: skip
        return
    finally:
        _set_progress(run_id, None)
    final = "cancelled" if any(c.reason == "cancelled" for c in result.cells) else "done"
    _update(engine, tenant_id, user_id, run_id, "status = :st, finished_at = now()", st=final)


def execute_debate(
    engine: Engine,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID,
    argument: str,
    rounds: int,
    step: StepFn,
    *,
    max_seconds: float,
    repeat_ratio: float,
    before_step: Callable[[], None] | None = None,
    error_code: Callable[[Exception], str] = lambda _e: "internal",
    clock: Callable[[], float] | None = None,
) -> None:
    """ADR-058, the background job. `step` runs and STORES one step in its own transaction (the
    API builds it from the conversation); this function owns the run row. Never raises."""
    started = _update(engine, tenant_id, user_id, run_id, "status = 'running', started_at = now()",
                      where="status = 'queued'")  # fmt: skip
    if not started:
        return
    budget = Budget(2 * rounds, max_seconds, clock) if clock else Budget(2 * rounds, max_seconds)

    def guard() -> None:
        if _cancelled(engine, tenant_id, user_id, run_id):
            raise RunCancelledError
        if before_step is not None:
            before_step()

    def code(exc: Exception) -> str:
        return "cancelled" if isinstance(exc, RunCancelledError) else error_code(exc)

    def on_start(rnd: int, action: str) -> None:
        _set_progress(run_id, {"round": rnd, "action": action})

    def on_step(steps: list[dict[str, object]]) -> None:
        _update(engine, tenant_id, user_id, run_id, "steps = CAST(:s AS jsonb)",
                s=json.dumps(steps, ensure_ascii=False))  # fmt: skip

    try:
        steps, stop = run_debate(argument, rounds, step, budget=budget, repeat_ratio=repeat_ratio,
                                 before_step=guard, error_code=code, on_start=on_start,
                                 on_step=on_step)  # fmt: skip
    except Exception as exc:
        _update(engine, tenant_id, user_id, run_id,
                "status = 'failed', error_key = :e, finished_at = now()",
                e=error_code(exc)[:80])  # fmt: skip
        return
    finally:
        _set_progress(run_id, None)
    final = "cancelled" if stop == "cancelled" else "done"
    _update(engine, tenant_id, user_id, run_id,
            "status = :st, error_key = :e, finished_at = now(), steps = CAST(:s AS jsonb)",
            st=final, e=stop, s=json.dumps(steps, ensure_ascii=False))  # fmt: skip


def _out(row: Any, since: datetime) -> RunOut:
    status: RunStatus = row.status
    if status in ACTIVE and row.created_at < since:
        status = "interrupted"  # queued or running when the process stopped: it can never finish
    req = row.request
    debate = row.kind == "debate"
    return RunOut(
        id=row.id, kind=row.kind, status=status, query=req["query"],
        jurisdiction_ids=list(req.get("jurisdiction_ids", [])), cells=list(row.steps),
        conversation_id=row.conversation_id, rounds=req.get("rounds") if debate else None,
        stop_reason=row.error_key if debate and status == "done" else None,
        progress=_get_progress(row.id) if status in ACTIVE else {},
        error_key=None if debate and status == "done" else row.error_key,
        created_at=row.created_at, finished_at=row.finished_at,
    )  # fmt: skip


def get_run(
    engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, run_id: uuid.UUID, since: datetime
) -> RunOut | None:
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        row = conn.execute(
            text(f"SELECT {_COLS} FROM pipeline_runs WHERE id = :id"), {"id": run_id}
        ).one_or_none()
    return None if row is None else _out(row, since)


def list_runs(
    engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, since: datetime, limit: int,
    kind: RunKind = "compare",
) -> list[RunOut]:  # fmt: skip
    """The caller's own runs of one kind, newest first (a matter member does not see them here)."""
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        rows = conn.execute(
            text(
                f"SELECT {_COLS} FROM pipeline_runs WHERE user_id = :u AND kind = :k "
                "ORDER BY created_at DESC, id LIMIT :n"
            ),
            {"u": user_id, "n": limit, "k": kind},
        ).all()
    return [_out(r, since) for r in rows]


def cancel_run(engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, run_id: uuid.UUID) -> bool:
    """Asks a queued or running run to stop before its next cell. False: not this user's run."""
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        found = conn.execute(
            text("SELECT status FROM pipeline_runs WHERE id = :id AND user_id = :u"),
            {"id": run_id, "u": user_id},
        ).scalar_one_or_none()
        if found is None:
            return False
        conn.execute(
            text(
                "UPDATE pipeline_runs SET cancel_requested = true "
                "WHERE id = :id AND status IN ('queued','running')"
            ),
            {"id": run_id},
        )
    return True


def delete_run(engine: Engine, tenant_id: uuid.UUID, user_id: uuid.UUID, run_id: uuid.UUID) -> bool:
    """Only the author deletes a run (a running one stops before its next cell)."""
    with tenant_transaction(engine, tenant_id, user_id=user_id) as conn:
        r = conn.execute(
            text("DELETE FROM pipeline_runs WHERE id = :id AND user_id = :u"),
            {"id": run_id, "u": user_id},
        )
        return r.rowcount == 1
