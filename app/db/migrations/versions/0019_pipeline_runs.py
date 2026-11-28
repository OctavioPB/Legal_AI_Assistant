"""ADR-061 — pipelines run in the background with their step state persisted.

* `pipeline_runs`: one row per run of a multi-step pipeline (today only `compare`, ADR-057). It holds
  client work (the question, every validated cell), so it is tenant-private and personal: `private`
  + the RESTRICTIVE `personal` template (its author, or the members of its matter; nothing without the
  user anchor). `matter_id` is optional and NULL in v1 (a comparison is not filed under a matter yet);
  it exists so the `personal` template applies unchanged. Deleting the user or the matter deletes
  the run.
* `steps` holds one entry per cell, rewritten after each cell ends (outside the cell's transaction).
  The cell and stage in flight are kept in the process's memory, not here: writing them would need a
  second connection while the cell's transaction is open, and they mean nothing after a restart.
  A run interrupted by a restart is reported as such on read (like client files, ADR-025): nothing
  here changes in the database for it.
* Cancellation is a flag the worker reads before each cell: a started cell always ends validated or
  refused (ADR-055 (5)), never cut.

Revision ID: 0019
Revises: 0018
"""

from alembic import op

from app.db import rls

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE pipeline_runs (
            id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id         uuid NOT NULL,
            user_id           uuid NOT NULL,
            matter_id         uuid,
            kind              text NOT NULL CHECK (kind IN ('compare')),
            status            text NOT NULL DEFAULT 'queued'
                              CHECK (status IN ('queued','running','done','cancelled','failed')),
            request           jsonb NOT NULL,
            steps             jsonb NOT NULL DEFAULT '[]'::jsonb,
            error_key         text CHECK (length(error_key) <= 80),
            cancel_requested  boolean NOT NULL DEFAULT false,
            created_at        timestamptz NOT NULL DEFAULT now(),
            started_at        timestamptz,
            finished_at       timestamptz,
            CONSTRAINT pipeline_runs_size_ck CHECK (
                length(request::text) <= 20000 AND length(steps::text) <= 2000000),
            CONSTRAINT pipeline_runs_user_fk FOREIGN KEY (user_id, tenant_id)
                REFERENCES users (id, tenant_id) ON DELETE CASCADE,
            CONSTRAINT pipeline_runs_matter_fk FOREIGN KEY (matter_id, tenant_id)
                REFERENCES matters (id, tenant_id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX pipeline_runs_user_idx ON pipeline_runs (tenant_id, user_id, created_at DESC)"
    )
    kinds: tuple[rls.TemplateKind, ...] = ("private", "personal")
    for kind in kinds:
        for stmt in rls.statements(kind, "pipeline_runs"):
            op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON pipeline_runs TO legalai_app")


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
