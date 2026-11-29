"""ADR-059 — reform-impact notes of a matter.

* `matter_impact_notes`: one row per note a member asked for: a unit the matter cited (`cite_id`, the
  version it cited) that a reform amended, repealed or removed, where it leads today
  (`current_cite_id`, NULL when removed), and the model's validated note about what changed. It is
  client work, so it is tenant-private and as visible as its matter: `private` + the RESTRICTIVE
  `matter_child` template. Deleting the matter deletes its notes. A refused note is stored too (the
  system's reason key, no model text): the refusal is a first-class output.

Revision ID: 0021
Revises: 0020
"""

from alembic import op

from app.db import rls

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE matter_impact_notes (
            id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id        uuid NOT NULL,
            matter_id        uuid NOT NULL,
            created_by       uuid NOT NULL,
            created_at       timestamptz NOT NULL DEFAULT now(),
            language         text NOT NULL CHECK (language IN ('es','en')),
            model_profile    text NOT NULL CHECK (length(model_profile) BETWEEN 1 AND 40),
            cite_id          text NOT NULL CHECK (length(cite_id) BETWEEN 1 AND 200),
            current_cite_id  text CHECK (length(current_cite_id) <= 200),
            change           text NOT NULL CHECK (change IN ('amended','derogated','removed')),
            published_on     date,
            status           text NOT NULL CHECK (status IN ('answered','refused')),
            content          text CHECK (length(content) <= 12000),
            citations        jsonb NOT NULL DEFAULT '[]'::jsonb,
            refusal_reason   text CHECK (length(refusal_reason) <= 80),
            request_id       uuid,
            CONSTRAINT matter_impact_notes_answer_ck CHECK (
                (status = 'answered') = (content IS NOT NULL AND refusal_reason IS NULL)),
            CONSTRAINT matter_impact_notes_matter_fk FOREIGN KEY (matter_id, tenant_id)
                REFERENCES matters (id, tenant_id) ON DELETE CASCADE,
            CONSTRAINT matter_impact_notes_user_fk FOREIGN KEY (created_by, tenant_id)
                REFERENCES users (id, tenant_id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX matter_impact_notes_matter_idx ON matter_impact_notes "
        "(tenant_id, matter_id, created_at DESC)"
    )
    kinds: tuple[rls.TemplateKind, ...] = ("private", "matter_child")
    for kind in kinds:
        for stmt in rls.statements(kind, "matter_impact_notes"):
            op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, DELETE ON matter_impact_notes TO legalai_app")


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
