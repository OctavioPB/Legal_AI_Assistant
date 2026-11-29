"""ADR-058 — automatic sparring rounds, run in the background like a comparison (ADR-061).

* `pipeline_runs.kind` gains `debate`; `pipeline_runs.conversation_id` ties a debate to its case
  conversation (same tenant through the composite FK; deleting the conversation deletes its runs).
  RLS is unchanged: `private` + `personal` already cover the row.
* `messages.debate_round`: the round an assistant message belongs to (NULL for an ordinary turn), so
  the page can label "Ronda 2 · ataque al argumento reforzado de la ronda 1". No model text is ever
  stored as a user turn: a debate adds assistant messages only.

Revision ID: 0020
Revises: 0019
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE pipeline_runs DROP CONSTRAINT pipeline_runs_kind_check")
    op.execute(
        "ALTER TABLE pipeline_runs ADD CONSTRAINT pipeline_runs_kind_check "
        "CHECK (kind IN ('compare','debate'))"
    )
    op.execute("ALTER TABLE pipeline_runs ADD COLUMN conversation_id uuid")
    op.execute(
        "ALTER TABLE pipeline_runs ADD CONSTRAINT pipeline_runs_conversation_fk "
        "FOREIGN KEY (conversation_id, tenant_id) REFERENCES conversations (id, tenant_id) "
        "ON DELETE CASCADE"
    )
    op.execute(
        "ALTER TABLE pipeline_runs ADD CONSTRAINT pipeline_runs_debate_ck "
        "CHECK ((kind = 'debate') = (conversation_id IS NOT NULL))"
    )
    op.execute(
        "CREATE INDEX pipeline_runs_conversation_idx ON pipeline_runs "
        "(tenant_id, conversation_id, created_at DESC) WHERE conversation_id IS NOT NULL"
    )
    op.execute(
        "ALTER TABLE messages ADD COLUMN debate_round smallint "
        "CHECK (debate_round BETWEEN 1 AND 10)"
    )
    op.execute(
        "ALTER TABLE messages ADD CONSTRAINT messages_debate_assistant_ck "
        "CHECK (debate_round IS NULL OR role = 'assistant')"
    )


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
