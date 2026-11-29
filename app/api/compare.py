"""ADR-057 + ADR-061: compare one question across the jurisdictions the user picked, as a background
run with persisted step state.

`POST /compare/runs` validates every jurisdiction against the catalog (a bad request is a 422 before
anything is stored or any model is called), stores the run as `queued` and hands it to the single
pipeline thread. The page polls `GET /compare/runs/{id}`: a cell is shown only after the validator
accepted or refused it, never as text in flight. `POST .../cancel` stops the run before its next
cell; `DELETE` removes it (its cells' audit rows stay, ADR-013).
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field

from app.agents.compare import CompareError, CompareRequest, load_cells
from app.agents.runs import (
    RunOut,
    active_runs,
    cancel_run,
    compare_steps,
    create_run,
    delete_run,
    execute_compare,
    get_run,
    list_runs,
)
from app.api.deps import CodedError, PrincipalDep, StateDep
from app.api.routes import stream_error_code
from app.prompts.composer import Persona
from app.rag.context import UnknownJurisdictionError

router = APIRouter(prefix="/compare")
log = logging.getLogger(__name__)


class CompareBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=4000)
    jurisdiction_ids: list[int] = Field(min_length=2, max_length=8)
    persona: Persona
    language: Literal["es", "en"] = "es"


def _request(body: CompareBody) -> CompareRequest:
    try:
        return CompareRequest(
            query=body.query.strip(), jurisdiction_ids=tuple(body.jurisdiction_ids),
            persona=body.persona, language=body.language,
        )  # fmt: skip
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "compare_distinct") from None


@router.post("/runs", status_code=status.HTTP_202_ACCEPTED)
def start_run(body: CompareBody, p: PrincipalDep, st: StateDep) -> RunOut:
    req = _request(body)
    try:
        cells = load_cells(
            st.engine, p.tenant_id, p.user_id, req, st.settings.compare_max_jurisdictions
        )
    except CompareError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, exc.code) from None
    except UnknownJurisdictionError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown jurisdiction") from None
    if (
        active_runs(st.engine, p.tenant_id, p.user_id, st.started_at)
        >= st.settings.pipeline_max_active_per_user
    ):
        raise CodedError(status.HTTP_429_TOO_MANY_REQUESTS, "compare_queue_full")
    st.limits.check(str(p.tenant_id), str(p.user_id))  # the first cell's turn: fail fast
    labels = [(ctx.jurisdiction_id, label) for ctx, label in cells]
    run_id = create_run(st.engine, p.tenant_id, p.user_id, "compare",
                        json.loads(req.model_dump_json()), compare_steps(labels))  # fmt: skip
    first = [True]

    def before_cell() -> None:  # one rate-limit token per answered cell
        if first[0]:
            first[0] = False
            return
        st.limits.check(str(p.tenant_id), str(p.user_id))

    def job() -> None:
        try:
            execute_compare(
                st.engine, p.tenant_id, p.user_id, run_id, req, st.chat,
                before_cell=before_cell, error_code=stream_error_code,
            )  # fmt: skip
        except Exception:  # execute_compare records every outcome; this is a bug, never silent
            log.exception("compare run %s failed outside the pipeline", run_id)

    st.pipelines.submit(job)
    out = get_run(st.engine, p.tenant_id, p.user_id, run_id, st.started_at)
    assert out is not None
    return out


@router.get("/runs")
def runs(p: PrincipalDep, st: StateDep) -> list[RunOut]:
    return list_runs(
        st.engine, p.tenant_id, p.user_id, st.started_at, st.settings.pipeline_runs_listed
    )


@router.get("/runs/{run_id}")
def run(run_id: uuid.UUID, p: PrincipalDep, st: StateDep) -> RunOut:
    out = get_run(st.engine, p.tenant_id, p.user_id, run_id, st.started_at)
    if out is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    return out


@router.post("/runs/{run_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
def cancel(run_id: uuid.UUID, p: PrincipalDep, st: StateDep) -> RunOut:
    if not cancel_run(st.engine, p.tenant_id, p.user_id, run_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    out = get_run(st.engine, p.tenant_id, p.user_id, run_id, st.started_at)
    assert out is not None
    return out


@router.delete("/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(run_id: uuid.UUID, p: PrincipalDep, st: StateDep) -> Response:
    if not delete_run(st.engine, p.tenant_id, p.user_id, run_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
