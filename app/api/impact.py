"""Reform-impact notes of a matter (ADR-059). Any member of the matter asks for one from a reform
alert and reads them (RLS `matter_child`: as visible as the matter). Generation streams stages like
the key-points sheet, then ONE `result` event with the stored note."""

from __future__ import annotations

import json
import queue
import threading
import uuid
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, text

from app.api.deps import CodedError, PrincipalDep, StateDep
from app.api.models import check_profile
from app.api.routes import log, stream_error_code
from app.chat.impact import ImpactError, build_impact_note, cited_by_matter
from app.corpus.lineage import successions
from app.db.session import tenant_transaction
from app.orchestration.profiles import ProfileKey
from app.rag.context import UnknownJurisdictionError

router = APIRouter(prefix="/matters/{matter_id}/impact")


class ImpactIn(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    cite_id: str = Field(min_length=1, max_length=200)
    language: Literal["es", "en"] = "es"
    model_profile: ProfileKey | None = None  # ADR-024; None = the server's local default


class ImpactOut(BaseModel):
    id: uuid.UUID
    matter_id: uuid.UUID
    created_at: datetime
    created_by_name: str | None
    language: str
    model_profile: str
    cite_id: str
    current_cite_id: str | None
    change: str
    published_on: date | None
    status: Literal["answered", "refused"]
    content: str | None
    refusal_reason: str | None
    citations: list[dict[str, str | None]]


_COLS = (
    "n.id, n.matter_id, n.created_at, u.display_name AS created_by_name, n.language, "
    "n.model_profile, n.cite_id, n.current_cite_id, n.change, n.published_on, n.status, "
    "n.content, n.refusal_reason, n.citations"
)


def _out(r: Any) -> ImpactOut:
    return ImpactOut(
        **{k: getattr(r, k) for k in ImpactOut.model_fields if k != "citations"},
        citations=list(r.citations),
    )


def _visible_matter(conn: Connection, matter_id: uuid.UUID) -> None:
    if conn.execute(text("SELECT 1 FROM matters WHERE id = :m"), {"m": matter_id}).first() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "matter not found")


@router.get("", response_model=list[ImpactOut])
def list_notes(matter_id: uuid.UUID, p: PrincipalDep, st: StateDep) -> list[ImpactOut]:
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        _visible_matter(conn, matter_id)
        rows = conn.execute(
            text(
                f"SELECT {_COLS} FROM matter_impact_notes n "
                "LEFT JOIN users u ON u.id = n.created_by "
                "WHERE n.matter_id = :m ORDER BY n.created_at DESC, n.id LIMIT 50"
            ),
            {"m": matter_id},
        ).all()
    return [_out(r) for r in rows]


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(
    matter_id: uuid.UUID, note_id: uuid.UUID, p: PrincipalDep, st: StateDep
) -> Response:
    """Its author, or the matter's owner, deletes a note (the audit row stays, ADR-013)."""
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        _visible_matter(conn, matter_id)
        r = conn.execute(
            text(
                "DELETE FROM matter_impact_notes n WHERE n.id = :n AND n.matter_id = :m AND "
                "(n.created_by = app_user_id() OR EXISTS (SELECT 1 FROM matters x WHERE x.id = :m "
                "AND x.created_by = app_user_id()))"
            ),
            {"n": note_id, "m": matter_id},
        )
    if r.rowcount != 1:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "note not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/stream")
def generate(
    matter_id: uuid.UUID, body: ImpactIn, p: PrincipalDep, st: StateDep
) -> StreamingResponse:
    """Refused BEFORE the stream (and before any model call) when the matter did not cite the unit
    or no reform changed it: 422 `impact_not_cited` / `impact_no_reform`."""
    profile = body.model_profile or st.settings.model_profile_default
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:  # fail fast
        _visible_matter(conn, matter_id)
        if not cited_by_matter(conn, matter_id, body.cite_id):
            raise CodedError(status.HTTP_422_UNPROCESSABLE_CONTENT, "impact_not_cited")
        succ = successions(conn, [body.cite_id]).get(body.cite_id)
        if succ is None or succ.change not in ("amended", "derogated", "removed"):
            raise CodedError(status.HTTP_422_UNPROCESSABLE_CONTENT, "impact_no_reform")
        check_profile(conn, st.chat.profiles, profile)  # ADR-024: servable and allowed by the firm
    st.limits.check(str(p.tenant_id), str(p.user_id))
    deps = st.chat.for_profile(profile)
    events: queue.Queue[tuple[str, Any] | None] = queue.Queue()

    def work() -> None:
        try:
            with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
                res = build_impact_note(
                    conn,
                    p.tenant_id,
                    p.user_id,
                    matter_id,
                    body.cite_id,
                    body.language,
                    deps,
                    lambda s: events.put(("stage", s)),
                )
                nid = conn.execute(
                    text(
                        "INSERT INTO matter_impact_notes (tenant_id, matter_id, created_by, "
                        "language, model_profile, cite_id, current_cite_id, change, published_on, "
                        "status, content, citations, refusal_reason, request_id) VALUES (:t, :m, "
                        ":u, :lang, :prof, :cite, :cur, :chg, :pub, :status, :content, "
                        "CAST(:cites AS jsonb), :reason, :rid) RETURNING id"
                    ),
                    {
                        "t": p.tenant_id,
                        "m": matter_id,
                        "u": p.user_id,
                        "lang": body.language,
                        "prof": deps.model_profile,
                        "cite": res.cite_id,
                        "cur": res.current_cite_id,
                        "chg": res.change,
                        "pub": res.published_on,
                        "status": res.status,
                        "content": res.content,
                        "reason": res.refusal_reason,
                        "cites": json.dumps(
                            [c.model_dump() for c in res.citations], ensure_ascii=False
                        ),
                        "rid": res.request_id,
                    },
                ).scalar_one()
                stored = conn.execute(
                    text(
                        f"SELECT {_COLS} FROM matter_impact_notes n "
                        "LEFT JOIN users u ON u.id = n.created_by WHERE n.id = :n"
                    ),
                    {"n": nid},
                ).one()
            events.put(("result", _out(stored).model_dump(mode="json")))
        except ImpactError as exc:
            events.put(("error", {"code": exc.code}))
        except UnknownJurisdictionError:
            events.put(("error", {"code": "unknown_jurisdiction"}))
        except Exception as exc:
            code = stream_error_code(exc)
            if code == "internal":
                log.exception("impact note stream failed")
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
