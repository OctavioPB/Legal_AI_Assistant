"""Corpus expansion (2026-11-28): Arizona, Texas, Nevada and Florida join the jurisdiction catalog.

The catalog is closed (jurisdictions.md): a state exists for sessions and documents only once a
migration adds it. Mexico already lists all 32 states (0001), so Baja California, Michoacán,
Guanajuato and Jalisco need no row. Nevada is listed although its official source refused the
download (403): a session may select it and is refused for lack of sources, which is honest.

Revision ID: 0018
Revises: 0017
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

NEW_US_STATES = [
    ("AZ", "Arizona", "Arizona"),
    ("TX", "Texas", "Texas"),
    ("NV", "Nevada", "Nevada"),
    ("FL", "Florida", "Florida"),
]


def upgrade() -> None:
    for code, es, en in NEW_US_STATES:
        op.execute(
            "INSERT INTO jurisdictions (country, level, state_code, municipality, name_es, name_en) "
            f"SELECT 'US', 'state', '{code}', NULL, '{es}', '{en}' "
            "WHERE NOT EXISTS (SELECT 1 FROM jurisdictions WHERE country = 'US' "
            f"AND level = 'state' AND state_code = '{code}')"
        )


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
