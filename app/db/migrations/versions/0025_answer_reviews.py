"""ADR-094 — a lawyer's review of a stored answer.

One row per (answer, reviewer): three closed answers (is each claim what its source says / does the cited law
apply to the facts / is anything important missing: yes, partial, no) and an optional note. It is the firm's
work about a client conversation, so it is tenant-private and exactly as visible as its conversation
(`private` + the RESTRICTIVE `message` template); deleting the conversation deletes its reviews. The operator
never reads this table: a lawyer downloads their own reviews from the page and hands the file over.

Revision ID: 0025
Revises: 0024
"""

from alembic import op

from app.db import rls

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

GRADE = "('yes','partial','no')"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE TABLE answer_reviews (
            id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id        uuid NOT NULL,
            conversation_id  uuid NOT NULL,
            request_id       uuid NOT NULL,
            reviewer_id      uuid NOT NULL,
            faithful         text NOT NULL CHECK (faithful IN {GRADE}),
            applicable       text NOT NULL CHECK (applicable IN {GRADE}),
            complete         text NOT NULL CHECK (complete IN {GRADE}),
            note             text CHECK (length(note) <= 2000),
            created_at       timestamptz NOT NULL DEFAULT now(),
            updated_at       timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT answer_reviews_uq UNIQUE (conversation_id, request_id, reviewer_id),
            CONSTRAINT answer_reviews_conversation_fk FOREIGN KEY (conversation_id, tenant_id)
                REFERENCES conversations (id, tenant_id) ON DELETE CASCADE,
            CONSTRAINT answer_reviews_reviewer_fk FOREIGN KEY (reviewer_id, tenant_id)
                REFERENCES users (id, tenant_id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX answer_reviews_reviewer_idx ON answer_reviews (tenant_id, reviewer_id, updated_at DESC)"
    )
    kinds: tuple[rls.TemplateKind, ...] = ("private", "message")
    for kind in kinds:
        for stmt in rls.statements(kind, "answer_reviews"):
            op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, DELETE ON answer_reviews TO legalai_app")
    # a review is rewritten by its reviewer (ON CONFLICT ... DO UPDATE): the grades, the note, the time
    op.execute(
        "GRANT UPDATE (faithful, applicable, complete, note, updated_at) ON answer_reviews TO legalai_app"
    )


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
