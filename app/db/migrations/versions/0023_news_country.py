"""ADR-082 — the news feed is split by country (Mexico / United States), and Federal Register rules are
their own kind.

`news_items.country` is the country an item is about (a closed list, like the jurisdictions catalog);
existing rows default to 'MX' and the next pipeline run rewrites every item in the feed with its real
country (the migrator is under FORCE RLS and cannot read the public corpus's rows, multi-tenancy.md).
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE news_items ADD COLUMN country text NOT NULL DEFAULT 'MX' "
        "CHECK (country IN ('MX', 'US'))"
    )
    op.execute("ALTER TABLE news_items DROP CONSTRAINT news_items_kind_check")
    op.execute(
        "ALTER TABLE news_items ADD CONSTRAINT news_items_kind_check CHECK (kind IN "
        "('reform','new_law','recent_reform','rule','court','press'))"
    )
    op.execute("DROP INDEX news_items_feed_idx")
    op.execute(
        "CREATE INDEX news_items_feed_idx ON news_items (tenant_id, in_feed, country, score DESC)"
    )


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
