"""Accounts of a firm (ADR-071 to ADR-074): users, the firm's single administrator, seats.

The rules live in the database (migration 0022): one ACTIVE admin per firm (partial unique index),
seats from the firm's subscription (trigger), disabled users cannot log in, and every token carries
the user's `token_version`, so disabling a user or resetting a password revokes their sessions on
the next request. This module is the one way the operator's command (`app.accounts`) and the firm
administrator's API change users; both run user writes as `legalai_app` under the firm's anchor.

Passwords are random, returned ONCE to the caller and stored only as a scrypt hash.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass

from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError

from app.api.auth import hash_password

ROLES = ("admin", "member")
ADMIN_ROLES = ("owner", "admin")  # 'owner' is the pre-0022 name of the admin (migration 0022)


class AccountError(Exception):
    """A request the account rules refuse; `code` is a stable key for the API and the CLI."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass(frozen=True)
class UserRow:
    id: uuid.UUID
    email: str
    display_name: str
    role: str
    status: str
    preferred_language: str


@dataclass(frozen=True)
class Seats:
    plan: str | None
    seats: int | None  # None: no subscription (local install), no limit
    active: int

    @property
    def available(self) -> int | None:
        return None if self.seats is None else max(0, self.seats - self.active)


def new_password() -> str:
    return secrets.token_urlsafe(12)


def _translate(exc: IntegrityError) -> AccountError:
    msg = str(exc.orig) if exc.orig is not None else str(exc)
    if "seat limit reached" in msg:
        return AccountError("seats_exhausted", msg.split("\n")[0])
    if "users_one_admin_per_tenant" in msg:
        return AccountError("admin_exists", "the firm already has an active administrator")
    if "users_email_uq" in msg:
        return AccountError("email_taken", "a user with that email exists in this firm")
    return AccountError("integrity", msg.split("\n")[0])


def seats(conn: Connection) -> Seats:
    """The anchored firm's plan, seats and active users."""
    sub = conn.execute(text("SELECT plan_code, seats FROM tenant_subscriptions")).one_or_none()
    active = conn.execute(text("SELECT count(*) FROM users WHERE status = 'active'")).scalar_one()
    return Seats(sub.plan_code if sub else None, sub.seats if sub else None, int(active))


def list_users(conn: Connection) -> list[UserRow]:
    rows = conn.execute(
        text(
            "SELECT id, email, display_name, role, status, preferred_language FROM users "
            "ORDER BY (role IN ('owner','admin')) DESC, status, email"
        )
    ).all()
    return [UserRow(*r) for r in rows]


def _user(conn: Connection, email: str) -> UserRow:
    r = conn.execute(
        text(
            "SELECT id, email, display_name, role, status, preferred_language FROM users "
            "WHERE email = :e"
        ),
        {"e": email.strip().lower()},
    ).one_or_none()
    if r is None:
        raise AccountError("user_not_found", email)
    return UserRow(*r)


def add_user(
    conn: Connection, tenant_id: uuid.UUID, email: str, display_name: str, *,
    role: str = "member", language: str = "es-MX",
) -> tuple[UserRow, str]:  # fmt: skip
    """A new ACTIVE user with a random password (returned once). Refused when the seats are full,
    when `role='admin'` and the firm has an active admin, or when the email exists."""
    if role not in ROLES:
        raise AccountError("bad_role", role)
    password = new_password()
    try:
        with conn.begin_nested():
            row = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, email, display_name, role, password_hash, "
                    "preferred_language) VALUES (:t, :e, :d, :r, :h, :l) "
                    "RETURNING id, email, display_name, role, status, preferred_language"
                ),
                {
                    "t": tenant_id,
                    "e": email.strip().lower(),
                    "d": display_name.strip(),
                    "r": role,
                    "h": hash_password(password),
                    "l": language,
                },
            ).one()
    except IntegrityError as exc:
        raise _translate(exc) from exc
    return UserRow(*row), password


def set_active(conn: Connection, email: str, active: bool) -> UserRow:
    """Disable (revokes every session at once) or re-enable a user (needs a free seat). The firm's
    administrator cannot be disabled here: the operator replaces them (`replace_admin`)."""
    u = _user(conn, email)
    if not active and u.role in ADMIN_ROLES:
        raise AccountError("admin_cannot_be_disabled", "replace the administrator first")
    try:
        with conn.begin_nested():
            conn.execute(
                text(
                    "UPDATE users SET status = :s, disabled_at = CASE WHEN :s = 'disabled' "
                    "THEN now() END, token_version = token_version + CASE WHEN :s = 'disabled' "
                    "THEN 1 ELSE 0 END WHERE id = :id"
                ),
                {"s": "active" if active else "disabled", "id": u.id},
            )
    except IntegrityError as exc:
        raise _translate(exc) from exc
    return _user(conn, email)


def reset_password(conn: Connection, email: str) -> str:
    """A new random password (returned once); every open session of the user ends."""
    u = _user(conn, email)
    password = new_password()
    conn.execute(
        text(
            "UPDATE users SET password_hash = :h, token_version = token_version + 1 WHERE id = :id"
        ),
        {"h": hash_password(password), "id": u.id},
    )
    return password


def replace_admin(conn: Connection, new_admin_email: str) -> tuple[UserRow | None, UserRow]:
    """The firm's administrator becomes `new_admin_email` (an existing active user of the firm);
    the previous one becomes a member and their sessions end. One transaction, so the firm is never
    left with two administrators (the unique index) or none at the end."""
    new = _user(conn, new_admin_email)
    if new.status != "active":
        raise AccountError("user_disabled", new_admin_email)
    old = conn.execute(
        text("SELECT email FROM users WHERE role IN ('owner','admin') AND status = 'active'")
    ).scalar_one_or_none()
    if old == new.email:
        return None, new
    if old is not None:
        conn.execute(
            text(
                "UPDATE users SET role = 'member', token_version = token_version + 1 "
                "WHERE email = :e"
            ),
            {"e": old},
        )
    conn.execute(
        text("UPDATE users SET role = 'admin', token_version = token_version + 1 WHERE id = :id"),
        {"id": new.id},
    )
    return (_user(conn, old) if old else None), _user(conn, new.email)


__all__ = [
    "ADMIN_ROLES",
    "AccountError",
    "Seats",
    "UserRow",
    "add_user",
    "list_users",
    "replace_admin",
    "reset_password",
    "seats",
    "set_active",
]
