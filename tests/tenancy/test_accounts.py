"""ADR-071 to ADR-074: one administrator per firm, seats from the subscription, disabled users and
revocable sessions, the firm administrator's API and the operator's command."""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from app import accounts as cli
from app.db.session import tenant_transaction
from app.main import create_app
from app.tenancy import accounts as acc
from tests.api.test_api import PASSWORD, SECRET, add_user, make_state


def subscribe(prov: Engine, tenant: uuid.UUID, seats: int, plan: str = "despacho") -> None:
    with prov.begin() as c:
        c.execute(
            text(
                "INSERT INTO tenant_subscriptions (tenant_id, plan_code, seats, updated_by) "
                "VALUES (:t, :p, :n, 'test') ON CONFLICT (tenant_id) DO UPDATE SET seats = :n"
            ),
            {"t": tenant, "p": plan, "n": seats},
        )


@pytest.fixture
def client(app_engine, provisioner_engine, tenant_a):  # type: ignore[no-untyped-def]
    with provisioner_engine.begin() as c:
        c.execute(text("UPDATE tenants SET slug = 'firm-a' WHERE id = :t"), {"t": tenant_a})
    add_user(app_engine, tenant_a, "ana@a.mx", "admin")
    with TestClient(create_app(make_state(app_engine, object()))) as cl:
        yield cl


def bearer(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    r = client.post("/auth/login", json={"tenant": "firm-a", "email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


# ── the rules in the database ────────────────────────────────────────────────────────────────────
def test_a_firm_has_exactly_one_active_administrator(
    app_engine: Engine, tenant_a: uuid.UUID
) -> None:
    add_user(app_engine, tenant_a, "ana@a.mx", "admin")
    with pytest.raises(DBAPIError, match="users_one_admin_per_tenant"):
        add_user(app_engine, tenant_a, "otra@a.mx", "admin")
    with pytest.raises(DBAPIError, match="users_one_admin_per_tenant"):  # the legacy name counts
        add_user(app_engine, tenant_a, "otra@a.mx", "owner")
    with tenant_transaction(app_engine, tenant_a) as c, pytest.raises(acc.AccountError) as e:
        acc.add_user(c, tenant_a, "tercera@a.mx", "T", role="admin")
    assert e.value.code == "admin_exists"


def test_seats_are_enforced_by_the_database_and_freed_by_disabling(
    app_engine: Engine, provisioner_engine: Engine, tenant_a: uuid.UUID
) -> None:
    subscribe(provisioner_engine, tenant_a, 2)
    with tenant_transaction(app_engine, tenant_a) as c:
        acc.add_user(c, tenant_a, "ana@a.mx", "Ana", role="admin")
        acc.add_user(c, tenant_a, "b@a.mx", "B")
        assert acc.seats(c).available == 0
        with pytest.raises(acc.AccountError) as e:
            acc.add_user(c, tenant_a, "c@a.mx", "C")
        assert e.value.code == "seats_exhausted"
        acc.set_active(c, "b@a.mx", False)  # frees a seat
        acc.add_user(c, tenant_a, "c@a.mx", "C")
        with pytest.raises(acc.AccountError) as e:  # re-enabling needs a free seat too
            acc.set_active(c, "b@a.mx", True)
        assert e.value.code == "seats_exhausted"


def test_a_firm_without_a_subscription_has_no_seat_limit(
    app_engine: Engine, tenant_a: uuid.UUID
) -> None:
    with tenant_transaction(app_engine, tenant_a) as c:
        for i in range(5):
            acc.add_user(c, tenant_a, f"u{i}@a.mx", "U")
        assert acc.seats(c).seats is None and acc.seats(c).available is None


def test_a_firm_cannot_raise_its_own_seats(
    app_engine: Engine, provisioner_engine: Engine, tenant_a: uuid.UUID, tenant_b: uuid.UUID
) -> None:
    subscribe(provisioner_engine, tenant_a, 2)
    subscribe(provisioner_engine, tenant_b, 9)
    with tenant_transaction(app_engine, tenant_a) as c:
        assert c.execute(text("SELECT seats FROM tenant_subscriptions")).scalars().all() == [2]
    with (
        pytest.raises(DBAPIError, match="permission denied"),
        tenant_transaction(app_engine, tenant_a) as c,
    ):
        c.execute(text("UPDATE tenant_subscriptions SET seats = 100"))


# ── sessions ─────────────────────────────────────────────────────────────────────────────────────
def test_disabling_a_user_ends_their_open_session_and_their_login(
    client, app_engine, tenant_a
) -> None:  # type: ignore[no-untyped-def]
    add_user(app_engine, tenant_a, "b@a.mx")
    h = bearer(client, "b@a.mx")
    assert client.get("/me", headers=h).status_code == 200
    with tenant_transaction(app_engine, tenant_a) as c:
        acc.set_active(c, "b@a.mx", False)
    assert client.get("/me", headers=h).status_code == 401  # the token has not expired
    r = client.post(
        "/auth/login", json={"tenant": "firm-a", "email": "b@a.mx", "password": PASSWORD}
    )
    assert r.status_code == 401


def test_a_password_reset_ends_old_sessions_and_the_new_password_works(
    client, app_engine, tenant_a
) -> None:  # type: ignore[no-untyped-def]
    add_user(app_engine, tenant_a, "b@a.mx")
    old = bearer(client, "b@a.mx")
    with tenant_transaction(app_engine, tenant_a) as c:
        new_password = acc.reset_password(c, "b@a.mx")
    assert client.get("/me", headers=old).status_code == 401
    assert client.get("/me", headers=bearer(client, "b@a.mx", new_password)).status_code == 200


def test_a_token_issued_before_session_versions_still_works(client, app_engine, tenant_a) -> None:  # type: ignore[no-untyped-def]
    """Tokens of the running deployment carry no "tv": they are version 0 until revoked."""
    uid = add_user(app_engine, tenant_a, "b@a.mx")
    secret = SECRET
    now = datetime.now(UTC)
    legacy = jwt.encode({"sub": str(uid), "tenant_id": str(tenant_a), "role": "member",
                         "iat": int(now.timestamp()), "exp": int((now + timedelta(hours=1)).timestamp())},
                        secret, algorithm="HS256")  # fmt: skip
    assert client.get("/me", headers={"Authorization": f"Bearer {legacy}"}).status_code == 200


def test_replacing_the_administrator_demotes_the_old_one_and_ends_both_sessions(
    client, app_engine, tenant_a
) -> None:  # type: ignore[no-untyped-def]
    add_user(app_engine, tenant_a, "b@a.mx")
    h_ana = bearer(client, "ana@a.mx")
    with tenant_transaction(app_engine, tenant_a) as c:
        old, new = acc.replace_admin(c, "b@a.mx")
    assert old is not None and (old.email, old.role) == ("ana@a.mx", "member")
    assert (new.email, new.role) == ("b@a.mx", "admin")
    assert client.get("/me", headers=h_ana).status_code == 401
    assert client.get("/firm/users", headers=bearer(client, "ana@a.mx")).status_code == 403
    assert client.get("/firm/users", headers=bearer(client, "b@a.mx")).status_code == 200


# ── the firm administrator's API ────────────────────────────────────────────────────────────────
def test_the_firm_admin_manages_members_within_the_seats(
    client, app_engine, provisioner_engine, tenant_a
) -> None:  # type: ignore[no-untyped-def]
    subscribe(provisioner_engine, tenant_a, 2)
    h = bearer(client, "ana@a.mx")
    got = client.get("/firm/users", headers=h).json()
    assert (got["plan"], got["seats"], got["active"], got["available"]) == ("despacho", 2, 1, 1)
    r = client.post(
        "/firm/users", json={"email": "Jorge@A.mx", "display_name": "Lic. Jorge"}, headers=h
    )
    assert r.status_code == 201, r.text
    assert r.json()["user"]["email"] == "jorge@a.mx" and r.json()["user"]["role"] == "member"
    assert (
        client.get("/me", headers=bearer(client, "jorge@a.mx", r.json()["password"])).status_code
        == 200
    )
    full = client.post("/firm/users", json={"email": "x@a.mx", "display_name": "X"}, headers=h)
    assert full.status_code == 409 and full.json()["code"] == "seats_exhausted"
    assert client.post("/firm/users/jorge@a.mx/disable", headers=h).json()["status"] == "disabled"
    assert (
        client.post("/firm/users/ana@a.mx/disable", headers=h).json()["code"]
        == "admin_cannot_be_disabled"
    )
    reset = client.post("/firm/users/jorge@a.mx/reset-password", headers=h)
    assert reset.status_code == 200 and len(reset.json()["password"]) >= 12
    # the admin adds members only: the payload has no role, and an extra field is refused
    bad = client.post(
        "/firm/users", json={"email": "y@a.mx", "display_name": "Y", "role": "admin"}, headers=h
    )
    assert bad.status_code == 422


def test_only_the_administrator_reaches_the_firm_users(client, app_engine, tenant_a) -> None:  # type: ignore[no-untyped-def]
    add_user(app_engine, tenant_a, "b@a.mx")
    h = bearer(client, "b@a.mx")
    assert client.get("/firm/users", headers=h).status_code == 403
    assert (
        client.post(
            "/firm/users", json={"email": "z@a.mx", "display_name": "Z"}, headers=h
        ).status_code
        == 403
    )
    assert client.get("/firm/users").status_code == 401


def test_a_firm_admin_never_sees_another_firms_users(
    client, app_engine, tenant_a, tenant_b
) -> None:  # type: ignore[no-untyped-def]
    add_user(app_engine, tenant_b, "bruno@b.mx", "admin")
    emails = {
        u["email"]
        for u in client.get("/firm/users", headers=bearer(client, "ana@a.mx")).json()["users"]
    }
    assert emails == {"ana@a.mx"}
    assert (
        client.post(
            "/firm/users/bruno@b.mx/disable", headers=bearer(client, "ana@a.mx")
        ).status_code
        == 404
    )


# ── the operator's command ──────────────────────────────────────────────────────────────────────
@pytest.fixture
def operator(monkeypatch: pytest.MonkeyPatch, settings, migrated_db):  # type: ignore[no-untyped-def]
    """`app.accounts` against the test database."""
    test_settings = settings.model_copy(update={"legalai_db_name": migrated_db})
    monkeypatch.setattr(cli, "get_settings", lambda: test_settings)

    def run(*args: str) -> tuple[int, str]:
        out = io.StringIO()
        return cli.main(list(args), out=out), out.getvalue()

    return run


def test_the_operator_creates_a_firm_with_its_admin_and_lists_counts_only(operator) -> None:  # type: ignore[no-untyped-def]
    code, out = operator("create-firm", "--slug", "perez", "--name", "Pérez y Asociados", "--plan",
                         "esencial", "--admin-email", "Ana@Perez.mx", "--admin-name", "Lic. Ana")  # fmt: skip
    assert code == 0 and "password:" in out and "ana@perez.mx" in out
    code, out = operator("list", "--slug", "perez")
    assert code == 0 and "plan=esencial" in out and "seats=3" in out and "active=1" in out
    assert "admin=ana@perez.mx" in out
    code, out = operator("create-firm", "--slug", "perez", "--name", "X", "--plan", "esencial",
                         "--admin-email", "b@perez.mx", "--admin-name", "B")  # fmt: skip
    assert code == 2 and "firm_exists" in out
    code, out = operator("set-plan", "--slug", "perez", "--seats", "0")
    assert code != 0


def test_the_operator_cannot_lower_seats_below_the_active_users(operator) -> None:  # type: ignore[no-untyped-def]
    operator("create-firm", "--slug", "ruiz", "--name", "Ruiz", "--plan", "esencial",
             "--admin-email", "a@ruiz.mx", "--admin-name", "A")  # fmt: skip
    operator("add-user", "--slug", "ruiz", "--email", "b@ruiz.mx", "--name", "B")
    code, out = operator("set-plan", "--slug", "ruiz", "--seats", "1")
    assert code == 2 and "seats_below_active" in out
    code, out = operator("set-plan", "--slug", "ruiz", "--plan", "despacho")
    assert code == 0 and "plan despacho" in out


def test_offboarding_reports_every_declared_store_and_needs_the_slug_twice(operator) -> None:  # type: ignore[no-untyped-def]
    operator("create-firm", "--slug", "baja", "--name", "Baja", "--plan", "esencial",
             "--admin-email", "a@baja.mx", "--admin-name", "A")  # fmt: skip
    code, out = operator("offboard", "--slug", "baja", "--confirm", "otra")
    assert code == 2 and "refused" in out
    code, out = operator("offboard", "--slug", "baja", "--confirm", "baja")
    assert code == 0, out
    for kind in ("postgres", "object_storage", "cache", "traces", "llm_gateway", "job_queue"):
        assert kind in out
    assert "retained (ADR-013)" in out
