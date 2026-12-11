"""ADR-119 — who accepted which version of the privacy notice of the testing period, and when.

One row per (user, notice version). Tenant-private (`private`): the firm may see that its people
accepted; the row holds only ids, a version label and a time. The user writes their own row through
the API; nothing ever updates one (a new text is a new version, accepted again). Deleting the user
deletes their rows; offboarding erases them with the firm.

Revision ID: 0029
Revises: 0028
"""

from alembic import op

from app.db import rls

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE notice_acceptances (
            tenant_id    uuid NOT NULL,
            user_id      uuid NOT NULL,
            version      text NOT NULL CHECK (length(version) BETWEEN 1 AND 40),
            accepted_at  timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, version),
            CONSTRAINT notice_acceptances_user_fk FOREIGN KEY (user_id, tenant_id)
                REFERENCES users (id, tenant_id) ON DELETE CASCADE
        )
        """
    )
    for stmt in rls.statements("private", "notice_acceptances"):
        op.execute(stmt)
    op.execute("GRANT SELECT, INSERT ON notice_acceptances TO legalai_app")


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
