"""Application state and request dependencies. Thin: auth and delegation, no business logic."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import Engine, text

from app.api.auth import Principal, TokenError, decode_token
from app.api.throttle import LoginThrottle
from app.chat.service import ChatDeps
from app.db.session import tenant_transaction
from app.orchestration.resilient import TenantUserLimits
from app.settings import Settings


class InlineJobs:
    """Runs a job in the caller's thread: tests, and anything that must finish before returning."""

    def submit(self, job: Callable[[], None]) -> None:
        job()


class WorkerJobs:
    """ONE background thread (ADR-025): parsing and embedding a file are CPU-heavy on a local
    machine, so uploads queue behind each other instead of starving the answers."""

    def __init__(self, name: str = "client-files") -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)

    def submit(self, job: Callable[[], None]) -> None:
        self._pool.submit(job)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


class CodedError(Exception):
    """A refusal the client should translate: answered as {"detail": code, "code": code}."""

    def __init__(self, status_code: int, code: str) -> None:
        super().__init__(code)
        self.status_code, self.code = status_code, code


@dataclass
class AppState:
    settings: Settings
    engine: Engine  # the application role: DML under RLS, never DDL
    chat: ChatDeps
    limits: TenantUserLimits
    jobs: InlineJobs | WorkerJobs = field(default_factory=InlineJobs)
    # ADR-061: pipeline runs get their own single thread, so a comparison of several minutes never
    # holds an upload back (and the reverse); one run at a time, the rest queue.
    pipelines: InlineJobs | WorkerJobs = field(default_factory=InlineJobs)
    # ADR-025 runs client-file jobs in THIS process: a job still `processing` from before this
    # moment was lost in a restart and can never finish.
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    # The PDF layout parser (Docling, created on first use) and the OCR page reader (ADR-030);
    # None = the real ones. Tests inject fakes here.
    pdf_parser: Any = None
    page_reader: Any = None
    # ADR-118: failed sign-ins per (firm, email); None = built from the settings
    login_throttle: LoginThrottle | None = None

    def __post_init__(self) -> None:
        if self.login_throttle is None:
            self.login_throttle = LoginThrottle.from_settings(self.settings)


def state(request: Request) -> AppState:
    st: AppState = request.app.state.legal
    return st


StateDep = Annotated[AppState, Depends(state)]


def principal(
    st: StateDep,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_legalai_origin: Annotated[str | None, Header()] = None,
) -> Principal:
    """Verify the bearer token and load the user under the TOKEN's tenant (RLS applies).

    ADR-119: a request that came from the internet (the web marks it `remote`, from the gateway's
    own mark) is refused with `notice_required` until this user accepted the current privacy notice,
    except the two routes the notice page itself needs."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    try:
        user_id, tenant_id, _role, version = decode_token(authorization[7:].strip(), st.settings)
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token") from exc
    with tenant_transaction(st.engine, tenant_id) as conn:
        row = conn.execute(
            _USER_SQL,
            {"id": user_id, "v": st.settings.privacy_notice_version},
        ).one_or_none()
    # Deleted user, a token for a tenant that no longer owns it, or a firm suspended after the
    # token was issued: a still-unexpired token must not outlive the suspension.
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown user")
    # ADR-074: a disabled user (status, in the query) or a token older than a password reset
    if row.token_version != version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session revoked")
    if x_legalai_origin == "remote" and not row.accepted and request.url.path not in NOTICE_EXEMPT:
        raise CodedError(status.HTTP_403_FORBIDDEN, "notice_required")
    return Principal(
        user_id=row.id, tenant_id=tenant_id, role=row.role, email=row.email,
        display_name=row.display_name, preferred_language=row.preferred_language,
        token_version=row.token_version,
    )  # fmt: skip


# ADR-119: the routes a remote visitor may call before accepting the notice (the notice page's own)
NOTICE_EXEMPT = frozenset({"/me", "/notice/acceptance"})

_USER_SQL = text(
    "SELECT u.id, u.role, u.email, u.display_name, u.preferred_language, u.token_version, "
    "EXISTS (SELECT 1 FROM notice_acceptances n WHERE n.user_id = u.id AND n.version = :v) "
    "AS accepted "
    "FROM users u JOIN tenants t ON t.id = u.tenant_id "
    "WHERE u.id = :id AND t.status = 'active' AND u.status = 'active'"
)

PrincipalDep = Annotated[Principal, Depends(principal)]


def require_admin(p: PrincipalDep) -> Principal:
    if p.role not in ("owner", "admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin role required")
    return p
