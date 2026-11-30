"""ADR-084 and ADR-085 — document types for every area of practice, and links from a matter's
documents to the law.

* `client_files.kind` (ADR-084): the closed catalog grows from five general types to types of labour,
  family, criminal and commercial practice (a dismissal letter, a payslip, a civil-registry record, a
  criminal complaint, a promissory note...). Existing rows keep their type; nothing is reclassified.
* `matter_links` (ADR-085): a member ties one unit of one of the matter's documents (a `CF-` cite_id:
  a clause of the contract, a paragraph of the dismissal letter) to one unit of the law (a public
  cite_id: an article or a fracción), with a note. It is client work: tenant-private and as visible as
  its matter (`private` + the RESTRICTIVE `matter_child` template); deleting the matter deletes its
  links. The unit ids are checked by the API against what the caller can see; the table keeps ids,
  never the texts (the texts stay in their own rows, under their own policies).

Revision ID: 0024
Revises: 0023
"""

from alembic import op

from app.db import rls

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

KINDS = (
    "contrato", "convenio", "escrito", "resolucion", "carta", "dictamen", "poder", "escritura",
    "comprobante", "carta_despido", "recibo_nomina", "finiquito", "renuncia", "acta_administrativa",
    "acta_registro_civil", "denuncia", "titulo_credito", "estado_cuenta", "norma", "otro",
)  # fmt: skip


def upgrade() -> None:
    op.execute("ALTER TABLE client_files DROP CONSTRAINT client_files_kind_check")
    op.execute(
        "ALTER TABLE client_files ADD CONSTRAINT client_files_kind_check CHECK (kind IN ("
        + ",".join(f"'{k}'" for k in KINDS)
        + "))"
    )
    op.execute(
        """
        CREATE TABLE matter_links (
            id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id         uuid NOT NULL,
            matter_id         uuid NOT NULL,
            document_cite_id  text NOT NULL CHECK (document_cite_id LIKE 'CF-%'
                                                   AND length(document_cite_id) <= 200),
            law_cite_id       text NOT NULL CHECK (law_cite_id NOT LIKE 'CF-%'
                                                   AND length(law_cite_id) BETWEEN 1 AND 200),
            note              text CHECK (length(note) <= 2000),
            created_by        uuid NOT NULL,
            created_at        timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT matter_links_uq UNIQUE (matter_id, document_cite_id, law_cite_id),
            CONSTRAINT matter_links_matter_fk FOREIGN KEY (matter_id, tenant_id)
                REFERENCES matters (id, tenant_id) ON DELETE CASCADE,
            CONSTRAINT matter_links_user_fk FOREIGN KEY (created_by, tenant_id)
                REFERENCES users (id, tenant_id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX matter_links_matter_idx ON matter_links (tenant_id, matter_id, created_at DESC)"
    )
    kinds: tuple[rls.TemplateKind, ...] = ("private", "matter_child")
    for kind in kinds:
        for stmt in rls.statements(kind, "matter_links"):
            op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, DELETE ON matter_links TO legalai_app")
    # linking the same pair again rewrites its note, nothing else (ON CONFLICT ... DO UPDATE)
    op.execute("GRANT UPDATE (note) ON matter_links TO legalai_app")


def downgrade() -> None:
    raise NotImplementedError("Forward-only migrations (invariant 3).")
