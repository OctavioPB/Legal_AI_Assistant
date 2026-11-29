"""ADR-071 to ADR-074 — commercial accounts: one admin per firm, seats from a subscription, users
that can be disabled, and sessions that can be revoked.

* `users.status` ('active' | 'disabled'), `disabled_at`, `token_version`: a disabled user cannot log
  in, and every token carries the `token_version` it was issued with; disabling a user or resetting
  a password bumps it, so an unexpired token stops working on its next request (ADR-074).
* One administrator per firm (ADR-072): a partial unique index over the ACTIVE users whose role is
  'admin' or the legacy 'owner' (an alias of admin, kept because this migration runs under FORCE RLS
  and cannot rewrite user rows: multi-tenancy.md).
* `plans` (global catalog, no tenant data) and `tenant_subscriptions` (one row per firm: plan, seats,
  status), RLS template `provisioned`: the firm reads its own row, only `legalai_provisioner` writes.
* Seats (ADR-073): a trigger on `users` refuses to make a user ACTIVE when the firm's active users
  already fill its subscription's seats; serialized per firm with a transaction advisory lock. A
  firm without a subscription row (a local or internal installation) has no seat limit.

Revision ID: 0022
Revises: 0021
"""

from alembic import op

from app.db import rls

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE users
            ADD COLUMN status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled')),
            ADD COLUMN disabled_at timestamptz,
            ADD COLUMN token_version integer NOT NULL DEFAULT 0 CHECK (token_version >= 0),
            ADD CONSTRAINT users_disabled_at_ck CHECK ((status = 'disabled') = (disabled_at IS NOT NULL))
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX users_one_admin_per_tenant ON users (tenant_id) "
        "WHERE role IN ('owner','admin') AND status = 'active'"
    )
    op.execute(
        """
        CREATE TABLE plans (
            code            text PRIMARY KEY CHECK (code ~ '^[a-z][a-z0-9-]{1,31}$'),
            name            text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
            seats_included  integer NOT NULL CHECK (seats_included >= 1),
            features        jsonb NOT NULL DEFAULT '{}'::jsonb,
            active          boolean NOT NULL DEFAULT true
        );
        INSERT INTO plans (code, name, seats_included, features) VALUES
            ('esencial', 'Esencial', 3, '{"compare": false, "debate": false, "impact": false, "remote": false}'),
            ('despacho', 'Despacho', 10, '{"compare": true, "debate": true, "impact": true, "remote": false}'),
            ('corporativo', 'Corporativo', 25, '{"compare": true, "debate": true, "impact": true, "remote": true}'),
            ('dedicado', 'Dedicado', 25, '{"compare": true, "debate": true, "impact": true, "remote": true}');
        """
    )
    op.execute("GRANT SELECT ON plans TO legalai_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON plans TO legalai_provisioner")
    op.execute(
        """
        CREATE TABLE tenant_subscriptions (
            tenant_id   uuid PRIMARY KEY REFERENCES tenants(id),
            plan_code   text NOT NULL REFERENCES plans(code),
            seats       integer NOT NULL CHECK (seats >= 1),
            status      text NOT NULL DEFAULT 'active'
                        CHECK (status IN ('trial','active','past_due','cancelled')),
            updated_at  timestamptz NOT NULL DEFAULT now(),
            updated_by  text NOT NULL CHECK (length(updated_by) BETWEEN 1 AND 120)
        )
        """
    )
    for stmt in rls.statements("provisioned", "tenant_subscriptions"):
        op.execute(stmt)
    op.execute("GRANT SELECT ON tenant_subscriptions TO legalai_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON tenant_subscriptions TO legalai_provisioner")
    op.execute(
        """
        CREATE FUNCTION users_enforce_seats() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            cap integer;
            used integer;
        BEGIN
            IF NEW.status <> 'active' OR (TG_OP = 'UPDATE' AND OLD.status = 'active') THEN
                RETURN NEW;
            END IF;
            -- one writer per firm at a time: two simultaneous invitations for the last seat
            PERFORM pg_advisory_xact_lock(hashtextextended('seats:' || NEW.tenant_id::text, 0));
            SELECT seats INTO cap FROM tenant_subscriptions WHERE tenant_id = NEW.tenant_id;
            IF cap IS NULL THEN
                RETURN NEW;  -- no subscription: a local or internal installation, no seat limit
            END IF;
            SELECT count(*) INTO used FROM users
             WHERE tenant_id = NEW.tenant_id AND status = 'active' AND id <> NEW.id;
            IF used + 1 > cap THEN
                RAISE EXCEPTION 'seat limit reached: % of % seats in use', used, cap
                    USING ERRCODE = 'check_violation', HINT = 'seats_exhausted';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER users_enforce_seats BEFORE INSERT OR UPDATE OF status ON users
            FOR EACH ROW EXECUTE FUNCTION users_enforce_seats();
        """
    )


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
