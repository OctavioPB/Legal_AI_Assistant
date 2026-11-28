"""ADR-057: compare one question across the jurisdictions the user picked (SSE).

Events: `cell_start` {index, jurisdiction_id, label}, `stage` {index, stage}, `cell` {index, ...},
then ONE `result` (the whole comparison) or ONE `error` {code}. Like /chat/stream, no model text is
streamed: a cell is shown only after the validator accepted or refused it.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
from collections.abc import Iterator
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.agents.compare import CompareError, CompareRequest, compare, load_cells
from app.api.deps import PrincipalDep, StateDep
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


@router.post("/stream")
def compare_stream(body: CompareBody, p: PrincipalDep, st: StateDep) -> StreamingResponse:
    req = _request(body)
    # Every jurisdiction is checked before the stream starts: a bad request is a 422, not an event.
    try:
        load_cells(st.engine, p.tenant_id, p.user_id, req, st.settings.compare_max_jurisdictions)
    except CompareError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, exc.code) from None
    except UnknownJurisdictionError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown jurisdiction") from None
    st.limits.check(str(p.tenant_id), str(p.user_id))  # the first cell's turn: fail fast
    events: queue.Queue[tuple[str, Any] | None] = queue.Queue()
    first = [True]

    def before_cell() -> None:  # one rate-limit token per answered cell
        if first[0]:
            first[0] = False
            return
        st.limits.check(str(p.tenant_id), str(p.user_id))

    def work() -> None:
        try:
            result = compare(
                st.engine, p.tenant_id, p.user_id, req, st.chat,
                on_event=lambda name, data: events.put((name, data)),
                before_cell=before_cell, error_code=stream_error_code,
            )  # fmt: skip
            events.put(("result", result.model_dump(mode="json")))
        except Exception as exc:
            code = stream_error_code(exc)
            if code == "internal":
                log.exception("compare stream failed")
            events.put(("error", {"code": code}))
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def gen() -> Iterator[str]:
        while (item := events.get()) is not None:
            name, data = item
            yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        gen(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )
