"""The firm administrator's users (ADR-072/073/074): list with seats, add members, disable,
re-enable and reset passwords, within the seats the firm bought.

Only the firm's administrator (`require_admin`) reaches these routes; everything runs under the
firm's anchor (RLS) through `app.tenancy.accounts`, the same code as the operator's command. The
administrator adds MEMBERS only: the firm's single administrator is set and replaced by the
operator (`app.accounts replace-admin`). A new or reset password is returned once in the response
and never stored in clear.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.auth import Principal
from app.api.deps import CodedError, StateDep, require_admin
from app.db.session import tenant_transaction
from app.tenancy import accounts as acc

router = APIRouter(prefix="/firm/users")
AdminDep = Annotated[Principal, Depends(require_admin)]
_STATUS = {
    "seats_exhausted": status.HTTP_409_CONFLICT,
    "email_taken": status.HTTP_409_CONFLICT,
    "admin_cannot_be_disabled": status.HTTP_409_CONFLICT,
    "user_not_found": status.HTTP_404_NOT_FOUND,
}


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    role: Literal["admin", "member"]
    status: Literal["active", "disabled"]
    preferred_language: str


class UsersOut(BaseModel):
    plan: str | None
    seats: int | None
    active: int
    available: int | None
    users: list[UserOut]


class NewUserIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # the same rule as the column (users.email: lower case, "x@y"); no extra dependency
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    display_name: str = Field(min_length=1, max_length=120)
    preferred_language: Literal["es-MX", "en-US"] = "es-MX"


class PasswordOut(BaseModel):
    user: UserOut
    password: str  # shown once


def _out(u: acc.UserRow) -> UserOut:
    role = "admin" if u.role in acc.ADMIN_ROLES else "member"
    return UserOut(id=u.id, email=u.email, display_name=u.display_name, role=role,  # type: ignore[arg-type]
                   status=u.status, preferred_language=u.preferred_language)  # type: ignore[arg-type]  # fmt: skip


def _refuse(exc: acc.AccountError) -> CodedError:
    return CodedError(_STATUS.get(exc.code, status.HTTP_422_UNPROCESSABLE_CONTENT), exc.code)


@router.get("", response_model=UsersOut)
def list_users(p: AdminDep, st: StateDep) -> UsersOut:
    with tenant_transaction(st.engine, p.tenant_id) as conn:
        s = acc.seats(conn)
        users = acc.list_users(conn)
    return UsersOut(plan=s.plan, seats=s.seats, active=s.active, available=s.available,
                    users=[_out(u) for u in users])  # fmt: skip


@router.post("", response_model=PasswordOut, status_code=status.HTTP_201_CREATED)
def add_member(body: NewUserIn, p: AdminDep, st: StateDep) -> PasswordOut:
    try:
        with tenant_transaction(st.engine, p.tenant_id) as conn:
            user, password = acc.add_user(
                conn, p.tenant_id, body.email, body.display_name,
                role="member", language=body.preferred_language,
            )  # fmt: skip
    except acc.AccountError as exc:
        raise _refuse(exc) from exc
    return PasswordOut(user=_out(user), password=password)


def _toggle(email: str, active: bool, p: Principal, st: StateDep) -> UserOut:
    try:
        with tenant_transaction(st.engine, p.tenant_id) as conn:
            return _out(acc.set_active(conn, email, active))
    except acc.AccountError as exc:
        raise _refuse(exc) from exc


@router.post("/{email}/disable", response_model=UserOut)
def disable(email: str, p: AdminDep, st: StateDep) -> UserOut:
    """The user's sessions end at once (ADR-074); their work stays with their matters."""
    return _toggle(email, False, p, st)


@router.post("/{email}/enable", response_model=UserOut)
def enable(email: str, p: AdminDep, st: StateDep) -> UserOut:
    return _toggle(email, True, p, st)


@router.post("/{email}/reset-password", response_model=PasswordOut)
def reset(email: str, p: AdminDep, st: StateDep) -> PasswordOut:
    try:
        with tenant_transaction(st.engine, p.tenant_id) as conn:
            password = acc.reset_password(conn, email)
            user = next(u for u in acc.list_users(conn) if u.email == email.strip().lower())
    except acc.AccountError as exc:
        raise _refuse(exc) from exc
    return PasswordOut(user=_out(user), password=password)
