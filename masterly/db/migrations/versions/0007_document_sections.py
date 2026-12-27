"""Documents in sections: each keeps its text, the concepts it teaches and the
chunks cut from it. Knowledge bases are now document libraries.

The chunks made so far are dropped; every document is processed again from its
original, which also gives it its sections.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-27
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UUID = postgresql.UUID(as_uuid=True)
_JSON = postgresql.JSONB(astext_type=sa.Text())

# (table, old constraint or index, new one)
_CONSTRAINTS = (
    ("document_libraries", "pk_knowledge_bases", "pk_document_libraries"),
    (
        "document_libraries",
        "fk_knowledge_bases_workspace_id_workspaces",
        "fk_document_libraries_workspace_id_workspaces",
    ),
    (
        "documents",
        "fk_documents_knowledge_base_id_knowledge_bases",
        "fk_documents_library_id_document_libraries",
    ),
)
_INDEXES = (
    ("ix_knowledge_bases_workspace_id", "ix_document_libraries_workspace_id"),
    ("ix_documents_knowledge_base_id", "ix_documents_library_id"),
)


def upgrade() -> None:
    op.rename_table("knowledge_bases", "document_libraries")
    op.alter_column("documents", "knowledge_base_id", new_column_name="library_id")
    for table, old, new in _CONSTRAINTS:
        op.execute(f"ALTER TABLE {table} RENAME CONSTRAINT {old} TO {new}")
    for old, new in _INDEXES:
        op.execute(f"ALTER INDEX {old} RENAME TO {new}")
    op.add_column("documents", sa.Column("source_url", sa.Text(), server_default="", nullable=False))

    op.create_table(
        "document_sections",
        sa.Column("id", _UUID, nullable=False),
        sa.Column("document_id", _UUID, nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), server_default="", nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("page_from", sa.Integer(), nullable=True),
        sa.Column("page_to", sa.Integer(), nullable=True),
        sa.Column("concepts_status", sa.Text(), server_default="pending", nullable=False),
        sa.CheckConstraint(
            "concepts_status IN ('pending', 'ready', 'failed')",
            name=op.f("ck_document_sections_concepts_status"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_sections_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_sections")),
    )
    op.create_index(
        "uq_document_sections_ordinal", "document_sections", ["document_id", "ordinal"], unique=True
    )
    op.create_table(
        "document_concepts",
        sa.Column("id", _UUID, nullable=False),
        sa.Column("section_id", _UUID, nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("ideas", _JSON, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("quote", sa.Text(), server_default="", nullable=False),
        sa.CheckConstraint(
            "role IN ('definition', 'example')", name=op.f("ck_document_concepts_role")
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["document_sections.id"],
            name=op.f("fk_document_concepts_section_id_document_sections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_concepts")),
    )
    op.create_index(
        op.f("ix_document_concepts_section_id"), "document_concepts", ["section_id"], unique=False
    )

    op.execute("DELETE FROM chunks")
    op.drop_index("ix_chunks_document_ordinal", table_name="chunks")
    op.drop_constraint("fk_chunks_document_id_documents", "chunks", type_="foreignkey")
    op.drop_column("chunks", "document_id")
    op.drop_column("chunks", "locator")
    op.add_column("chunks", sa.Column("section_id", _UUID, nullable=False))
    op.add_column("chunks", sa.Column("page_from", sa.Integer(), nullable=True))
    op.add_column("chunks", sa.Column("page_to", sa.Integer(), nullable=True))
    op.add_column("chunks", sa.Column("image_id", _UUID, nullable=True))
    op.create_foreign_key(
        op.f("fk_chunks_section_id_document_sections"),
        "chunks",
        "document_sections",
        ["section_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        op.f("fk_chunks_image_id_document_images"),
        "chunks",
        "document_images",
        ["image_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_chunks_section_ordinal", "chunks", ["section_id", "ordinal"], unique=False)
    op.create_index(op.f("ix_chunks_image_id"), "chunks", ["image_id"], unique=False)
    op.execute(
        "UPDATE documents SET status = 'processing', stage = '', progress = 0, error = '' "
        "WHERE status = 'ready'"
    )


def downgrade() -> None:
    op.execute("DELETE FROM chunks")
    op.drop_index(op.f("ix_chunks_image_id"), table_name="chunks")
    op.drop_index("ix_chunks_section_ordinal", table_name="chunks")
    op.drop_constraint(op.f("fk_chunks_image_id_document_images"), "chunks", type_="foreignkey")
    op.drop_constraint(op.f("fk_chunks_section_id_document_sections"), "chunks", type_="foreignkey")
    for column in ("image_id", "page_to", "page_from", "section_id"):
        op.drop_column("chunks", column)
    op.add_column("chunks", sa.Column("document_id", _UUID, nullable=False))
    op.add_column(
        "chunks", sa.Column("locator", _JSON, server_default=sa.text("'{}'::jsonb"), nullable=False)
    )
    op.create_foreign_key(
        "fk_chunks_document_id_documents",
        "chunks",
        "documents",
        ["document_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_chunks_document_ordinal", "chunks", ["document_id", "ordinal"], unique=False)

    op.drop_table("document_concepts")
    op.drop_table("document_sections")
    op.drop_column("documents", "source_url")
    for old, new in reversed(_INDEXES):
        op.execute(f"ALTER INDEX {new} RENAME TO {old}")
    for table, old, new in reversed(_CONSTRAINTS):
        op.execute(f"ALTER TABLE {table} RENAME CONSTRAINT {new} TO {old}")
    op.alter_column("documents", "library_id", new_column_name="knowledge_base_id")
    op.rename_table("document_libraries", "knowledge_bases")
    op.execute("UPDATE documents SET status = 'processing', stage = '', progress = 0, error = ''")
