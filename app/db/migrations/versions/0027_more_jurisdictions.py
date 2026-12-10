"""ADR-096 — Tijuana and León (municipalities), Illinois, Washington and New Mexico (US states) join
the catalog.

The catalog is closed (jurisdictions.md): a jurisdiction exists for sessions and documents only once a
migration adds it. Baja California, Guanajuato and the five new Mexican states (Chiapas, Sinaloa,
Tamaulipas, Coahuila, Sonora) are already state rows (0001). A municipal session stacks its
municipality, its state and the federation, never a sibling.

Revision ID: 0027
Revises: 0026
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

ROWS = [
    ("MX", "municipal", "BC", "Tijuana", "Tijuana, Baja California", "Tijuana, Baja California"),
    ("MX", "municipal", "GTO", "León", "León, Guanajuato", "León, Guanajuato"),
    ("US", "state", "IL", None, "Illinois", "Illinois"),
    ("US", "state", "WA", None, "Washington", "Washington"),
    # listed like Nevada (0018): a session may select it and is refused for lack of sources until
    # its official compilation can be read (NMOneSource builds its index with JavaScript)
    ("US", "state", "NM", None, "Nuevo México", "New Mexico"),
]


def upgrade() -> None:
    for country, level, state, muni, es, en in ROWS:
        muni_sql = "NULL" if muni is None else f"'{muni}'"
        muni_cmp = "municipality IS NULL" if muni is None else f"municipality = '{muni}'"
        op.execute(
            "INSERT INTO jurisdictions (country, level, state_code, municipality, name_es, name_en) "
            f"SELECT '{country}', '{level}', '{state}', {muni_sql}, '{es}', '{en}' "
            f"WHERE NOT EXISTS (SELECT 1 FROM jurisdictions WHERE country = '{country}' "
            f"AND level = '{level}' AND state_code = '{state}' AND {muni_cmp})"
        )


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
