"""ADR-114 — the watcher may record `detected`: the official listing shows a file other than the one held.

Detect-only sources (ADR-111 phase 4) are never downloaded; their check ends `detected` when a
person has a new file to bring through the inbox.

Revision ID: 0028
Revises: 0027
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE source_checks DROP CONSTRAINT source_checks_outcome_check")
    op.execute(
        "ALTER TABLE source_checks ADD CONSTRAINT source_checks_outcome_check CHECK (outcome IN "
        "('unchanged','ingested','failed','blocked','skipped','indexed','collected','detected'))"
    )


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
