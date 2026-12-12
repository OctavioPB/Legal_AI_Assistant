"""ADR-119: the privacy notice of the testing period, and who accepted which version.

`GET /notice` is public (the page is read before signing in): the version and who runs this
installation, from settings. The TEXT of the notice lives in the web's catalogs (es-MX / en-US), as
every user-facing string does; a change of text is a new `privacy_notice_version`.

`GET/POST /notice/acceptance` read and record the caller's own acceptance of the CURRENT version.
A visitor from the internet (origin `remote`) is refused everywhere else until it exists
(`deps.principal`); at this PC and on the home network the operator is the user, so it is shown,
not required.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Header, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.api.deps import CodedError, PrincipalDep, StateDep
from app.db.session import tenant_transaction

router = APIRouter()


class NoticeOut(BaseModel):
    version: str
    operator: str | None
    contact: str | None


class AcceptanceOut(BaseModel):
    version: str
    accepted_at: datetime | None
    required: bool  # True when this request came from the internet (ADR-117)


class AcceptanceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=1, max_length=40)


@router.get("/notice", response_model=NoticeOut)
def notice(st: StateDep) -> NoticeOut:
    s = st.settings
    return NoticeOut(
        version=s.privacy_notice_version, operator=s.privacy_operator, contact=s.privacy_contact
    )


def _accepted_at(st: StateDep, p: PrincipalDep) -> datetime | None:
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        found: datetime | None = conn.execute(
            text("SELECT accepted_at FROM notice_acceptances WHERE user_id = :u AND version = :v"),
            {"u": p.user_id, "v": st.settings.privacy_notice_version},
        ).scalar()
    return found


@router.get("/notice/acceptance", response_model=AcceptanceOut)
def acceptance(
    p: PrincipalDep, st: StateDep, x_legalai_origin: Annotated[str | None, Header()] = None
) -> AcceptanceOut:
    return AcceptanceOut(
        version=st.settings.privacy_notice_version,
        accepted_at=_accepted_at(st, p),
        required=x_legalai_origin == "remote",
    )


@router.post("/notice/acceptance", response_model=AcceptanceOut)
def accept(
    body: AcceptanceIn,
    p: PrincipalDep,
    st: StateDep,
    x_legalai_origin: Annotated[str | None, Header()] = None,
) -> AcceptanceOut:
    # the page sends the version it SHOWED: a text changed meanwhile is not accepted unread
    if body.version != st.settings.privacy_notice_version:
        raise CodedError(status.HTTP_409_CONFLICT, "notice_outdated")
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        conn.execute(
            text(
                "INSERT INTO notice_acceptances (tenant_id, user_id, version) VALUES (:t, :u, :v) "
                "ON CONFLICT (user_id, version) DO NOTHING"
            ),
            {"t": p.tenant_id, "u": p.user_id, "v": body.version},
        )
    return AcceptanceOut(
        version=body.version, accepted_at=_accepted_at(st, p), required=x_legalai_origin == "remote"
    )
