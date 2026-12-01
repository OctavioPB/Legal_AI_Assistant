"""ADR-095 — Mérida, Yucatán joins the jurisdiction catalog.

The catalog is closed (jurisdictions.md): a municipality exists for sessions and documents only
once a migration adds it. Yucatán is already a state row (0001); a Mérida session stacks Mérida,
Yucatán and the federation, never a sibling municipality or state.

Revision ID: 0026
Revises: 0025
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO jurisdictions (country, level, state_code, municipality, name_es, name_en) "
        "SELECT 'MX', 'municipal', 'YUC', 'Mérida', 'Mérida, Yucatán', 'Mérida, Yucatán' "
        "WHERE NOT EXISTS (SELECT 1 FROM jurisdictions WHERE country = 'MX' "
        "AND level = 'municipal' AND state_code = 'YUC' AND municipality = 'Mérida')"
    )


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
