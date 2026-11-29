# ruff: noqa: E501  (an operator command: argparse wiring and report lines kept whole)
"""The operator's account command (ADR-071 to ADR-074): firms, subscriptions, users, offboarding.

    uv run python -m app.accounts plans
    uv run python -m app.accounts create-firm --slug perez --name "Pérez y Asociados" --plan despacho \
        --seats 10 --admin-email ana@perez.mx --admin-name "Lic. Ana Pérez" [--save FILE]
    uv run python -m app.accounts list [--slug perez]
    uv run python -m app.accounts add-user --slug perez --email jorge@perez.mx --name "Lic. Jorge" [--save FILE]
    uv run python -m app.accounts set-plan --slug perez [--plan corporativo] [--seats 25] [--status past_due]
    uv run python -m app.accounts replace-admin --slug perez --email jorge@perez.mx
    uv run python -m app.accounts disable-user|enable-user --slug perez --email jorge@perez.mx
    uv run python -m app.accounts reset-password --slug perez --email jorge@perez.mx [--save FILE]
    uv run python -m app.accounts suspend|activate --slug perez
    uv run python -m app.accounts offboard --slug perez --confirm perez [--erase-audit]

Firms and subscriptions are written by `legalai_provisioner` (the only role that may); users by
`legalai_app` under the firm's anchor (RLS), through `app.tenancy.accounts`, the same code the firm
administrator's API uses. The operator never reads a firm's content: `list` shows counts only.
Passwords are shown ONCE; with `--save` they go to a file you keep out of git and delete after
handing them over. `offboard` is the reviewed superuser step of multi-tenancy.md (ADR-013).
"""

from __future__ import annotations

import argparse
import getpass
import sys
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, text

from app.db.session import PUBLIC_CORPUS_TENANT_ID, tenant_transaction
from app.settings import Settings, get_settings
from app.tenancy import accounts as acc
from app.tenancy.stores import DECLARED_KINDS, NotDeployedStore, PostgresStore, StoreRegistry

NOT_DEPLOYED = {
    "object_storage": "originals are never stored (ADR-025); no object store in this installation",
    "cache": "rate limits live in the API process; Redis holds no tenant data",
    "traces": "in the API process's memory: restart the API to drop them",
    "llm_gateway": "no LiteLLM gateway in this installation (ADR-003 not built)",
    "job_queue": "no Celery queue in this installation (jobs run in API threads, ADR-025/061)",
}


def _operator() -> str:
    return f"operator:{getpass.getuser()}"


def _tenant(prov: Engine, slug: str) -> uuid.UUID:
    tid = (
        prov.connect().execute(text("SELECT id FROM tenants WHERE slug = :s"), {"s": slug}).scalar()
    )
    if tid is None or tid == PUBLIC_CORPUS_TENANT_ID:
        raise acc.AccountError("firm_not_found", slug)
    return uuid.UUID(str(tid))


def _record(slug: str, email: str, password: str, save: Path | None, out: Any) -> None:
    record = f"firm:     {slug}\nemail:    {email}\npassword: {password}\n"
    out.write(record + "(shown once; only its hash is stored)\n")
    if save:
        save.write_text(record, encoding="utf-8")
        out.write(f"also written to {save}: keep it out of git, delete it after handing it over\n")


def create_firm(
    s: Settings, slug: str, name: str, plan: str, seats: int | None, admin_email: str,
    admin_name: str, lang: str,
) -> str:  # fmt: skip
    """Firm + subscription + its administrator (seats default to the plan's). Returns the admin's
    password. Refuses an existing slug (`set-plan`, `add-user` change an existing firm)."""
    prov = create_engine(s.provisioner_url())
    app = create_engine(s.app_url())
    try:
        with prov.begin() as c:
            plan_row = c.execute(
                text("SELECT seats_included FROM plans WHERE code = :p AND active"), {"p": plan}
            ).one_or_none()
            if plan_row is None:
                raise acc.AccountError("plan_not_found", plan)
            if c.execute(text("SELECT 1 FROM tenants WHERE slug = :s"), {"s": slug}).first():
                raise acc.AccountError("firm_exists", slug)
            tid = c.execute(
                text("INSERT INTO tenants (slug, name) VALUES (:s, :n) RETURNING id"),
                {"s": slug, "n": name},
            ).scalar_one()
            c.execute(
                text(
                    "INSERT INTO tenant_subscriptions (tenant_id, plan_code, seats, updated_by) "
                    "VALUES (:t, :p, :n, :by)"
                ),
                {"t": tid, "p": plan, "n": seats or plan_row.seats_included, "by": _operator()},
            )
        with tenant_transaction(app, tid) as c:
            _, password = acc.add_user(c, tid, admin_email, admin_name, role="admin", language=lang)
        return password
    finally:
        prov.dispose()
        app.dispose()


def set_plan(
    s: Settings, slug: str, plan: str | None, seats: int | None, status: str | None
) -> str:
    prov = create_engine(s.provisioner_url())
    app = create_engine(s.app_url())
    try:
        tid = _tenant(prov, slug)
        with tenant_transaction(app, tid) as c:
            used = acc.seats(c).active
        if seats is not None and seats < used:
            raise acc.AccountError(
                "seats_below_active",
                f"{used} active users: disable some before lowering to {seats}",
            )
        with prov.begin() as c:
            cur = c.execute(
                text(
                    "SELECT plan_code, seats, status FROM tenant_subscriptions WHERE tenant_id = :t"
                ),
                {"t": tid},
            ).one_or_none()
            p = plan or (cur.plan_code if cur else None)
            if p is None:
                raise acc.AccountError("plan_required", "this firm has no subscription yet")
            n = seats or (cur.seats if cur else c.execute(
                text("SELECT seats_included FROM plans WHERE code = :p"), {"p": p}).scalar_one())  # fmt: skip
            st = status or (cur.status if cur else "active")
            c.execute(
                text(
                    "INSERT INTO tenant_subscriptions (tenant_id, plan_code, seats, status, "
                    "updated_by) VALUES (:t, :p, :n, :st, :by) ON CONFLICT (tenant_id) DO UPDATE "
                    "SET plan_code = :p, seats = :n, status = :st, updated_at = now(), "
                    "updated_by = :by"
                ),
                {"t": tid, "p": p, "n": n, "st": st, "by": _operator()},
            )
        return f"{slug}: plan {p}, {n} seats, {st} ({used} active users)"
    finally:
        prov.dispose()
        app.dispose()


def list_firms(s: Settings, slug: str | None) -> list[str]:
    """Firms with plan, seats, status and counts of users: nothing of their content."""
    prov = create_engine(s.provisioner_url())
    app = create_engine(s.app_url())
    try:
        with prov.connect() as c:
            rows = c.execute(
                text(
                    "SELECT t.id, t.slug, t.name, t.status, s.plan_code, s.seats, s.status AS sub "
                    "FROM tenants t LEFT JOIN tenant_subscriptions s ON s.tenant_id = t.id "
                    "WHERE t.id <> :pub AND (CAST(:slug AS text) IS NULL OR t.slug = :slug) "
                    "ORDER BY t.slug"
                ),
                {"pub": PUBLIC_CORPUS_TENANT_ID, "slug": slug},
            ).all()
        out = []
        for r in rows:
            with tenant_transaction(app, r.id) as c:
                users = acc.list_users(c)
            admin = next(
                (u.email for u in users if u.role in acc.ADMIN_ROLES and u.status == "active"), "-"
            )
            active = sum(u.status == "active" for u in users)
            out.append(f"{r.slug:<24} {r.status:<10} plan={r.plan_code or '-':<12} "
                       f"seats={r.seats or '-':<4} active={active:<4} disabled={len(users) - active:<3} "
                       f"sub={r.sub or '-':<10} admin={admin}")  # fmt: skip
        return out
    finally:
        prov.dispose()
        app.dispose()


def set_firm_status(s: Settings, slug: str, status: str) -> None:
    prov = create_engine(s.provisioner_url())
    try:
        tid = _tenant(prov, slug)
        with prov.begin() as c:
            c.execute(
                text("UPDATE tenants SET status = :st WHERE id = :t"), {"st": status, "t": tid}
            )
    finally:
        prov.dispose()


def with_firm(s: Settings, slug: str, fn: Any) -> Any:
    """Run `fn(conn, tenant_id)` as the app role under the firm's anchor."""
    prov = create_engine(s.provisioner_url())
    app = create_engine(s.app_url())
    try:
        tid = _tenant(prov, slug)
        with tenant_transaction(app, tid) as c:
            return fn(c, tid)
    finally:
        prov.dispose()
        app.dispose()


def offboard(s: Settings, slug: str, erase_audit: bool, out: Any) -> bool:
    prov = create_engine(s.provisioner_url())
    admin = create_engine(s.superuser_url())
    try:
        tid = _tenant(prov, slug)
        stores: list[Any] = [
            PostgresStore(engine=admin, audit="erase" if erase_audit else "retain")
        ]
        stores += [NotDeployedStore(name=k, kind=k, reason=NOT_DEPLOYED[k])
                   for k in DECLARED_KINDS if k != "postgres"]  # fmt: skip
        report = StoreRegistry(stores).offboard(tid)
        for name, n in report.removed.items():
            out.write(f"  {name:<16} removed {n:>7}  remaining {report.remaining[name]}\n")
        for st in stores[1:]:
            out.write(f"  {st.name:<16} {st.reason}\n")
        out.write(f"audit log: {'erased' if erase_audit else 'retained (ADR-013)'}; firm tombstoned "
                  f"as suspended\n")  # fmt: skip
        return bool(report.clean)
    finally:
        prov.dispose()
        admin.dispose()


def main(argv: Sequence[str] | None = None, out: Any = sys.stdout) -> int:
    ap = argparse.ArgumentParser(prog="app.accounts", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plans")
    c = sub.add_parser("create-firm")
    c.add_argument("--slug", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--plan", required=True)
    c.add_argument("--seats", type=int)
    c.add_argument("--admin-email", required=True)
    c.add_argument("--admin-name", required=True)
    c.add_argument("--lang", default="es-MX", choices=("es-MX", "en-US"))
    c.add_argument("--save", type=Path)
    ls = sub.add_parser("list")
    ls.add_argument("--slug")
    a = sub.add_parser("add-user")
    for f in ("--slug", "--email", "--name"):
        a.add_argument(f, required=True)
    a.add_argument("--lang", default="es-MX", choices=("es-MX", "en-US"))
    a.add_argument("--save", type=Path)
    p = sub.add_parser("set-plan")
    p.add_argument("--slug", required=True)
    p.add_argument("--plan")
    p.add_argument("--seats", type=int)
    p.add_argument("--status", choices=("trial", "active", "past_due", "cancelled"))
    for name in ("replace-admin", "disable-user", "enable-user", "reset-password"):
        x = sub.add_parser(name)
        x.add_argument("--slug", required=True)
        x.add_argument("--email", required=True)
        if name == "reset-password":
            x.add_argument("--save", type=Path)
    for name in ("suspend", "activate"):
        sub.add_parser(name).add_argument("--slug", required=True)
    o = sub.add_parser("offboard")
    o.add_argument("--slug", required=True)
    o.add_argument("--confirm", required=True, help="the slug again")
    o.add_argument("--erase-audit", action="store_true", help="also erase the audit log (ADR-013)")
    ns = ap.parse_args(argv)
    s = get_settings()
    try:
        if ns.cmd == "plans":
            with create_engine(s.provisioner_url()).connect() as conn:
                for r in conn.execute(
                    text(
                        "SELECT code, name, seats_included, features, active FROM plans ORDER BY seats_included"
                    )
                ):
                    out.write(f"{r.code:<12} {r.name:<12} seats={r.seats_included:<4} active={r.active} {r.features}\n")  # fmt: skip
        elif ns.cmd == "create-firm":
            pw = create_firm(
                s, ns.slug, ns.name, ns.plan, ns.seats, ns.admin_email, ns.admin_name, ns.lang
            )
            _record(ns.slug, ns.admin_email.lower(), pw, ns.save, out)
        elif ns.cmd == "list":
            for line in list_firms(s, ns.slug):
                out.write(line + "\n")
        elif ns.cmd == "add-user":
            _, pw = with_firm(
                s, ns.slug, lambda c, t: acc.add_user(c, t, ns.email, ns.name, language=ns.lang)
            )
            _record(ns.slug, ns.email.lower(), pw, ns.save, out)
        elif ns.cmd == "set-plan":
            out.write(set_plan(s, ns.slug, ns.plan, ns.seats, ns.status) + "\n")
        elif ns.cmd == "replace-admin":
            old, new = with_firm(s, ns.slug, lambda c, t: acc.replace_admin(c, ns.email))
            out.write(
                f"administrator: {new.email} (was {old.email if old else 'none'}; their sessions ended)\n"
            )
        elif ns.cmd in ("disable-user", "enable-user"):
            u = with_firm(
                s, ns.slug, lambda c, t: acc.set_active(c, ns.email, ns.cmd == "enable-user")
            )
            out.write(f"{u.email}: {u.status}\n")
        elif ns.cmd == "reset-password":
            pw = with_firm(s, ns.slug, lambda c, t: acc.reset_password(c, ns.email))
            _record(ns.slug, ns.email.lower(), pw, ns.save, out)
        elif ns.cmd in ("suspend", "activate"):
            set_firm_status(s, ns.slug, "suspended" if ns.cmd == "suspend" else "active")
            out.write(
                f"{ns.slug}: {'suspended (its sessions end now)' if ns.cmd == 'suspend' else 'active'}\n"
            )
        elif ns.cmd == "offboard":
            if ns.confirm != ns.slug:
                out.write("refused: --confirm must repeat the slug\n")
                return 2
            return 0 if offboard(s, ns.slug, ns.erase_audit, out) else 1
    except acc.AccountError as exc:
        out.write(f"refused: {exc}\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
