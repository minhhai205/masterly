"""Documents: a default knowledge base, folders, processing progress per document.

Each workspace gets one default knowledge base, which the partial unique index
keeps single. ``folders`` lists folder paths so an empty folder still shows. A
document reports the step under way and how far it is while it is processed,
and its page count once read; one name appears once per folder. A chunk keeps
how many words its search text holds, which keyword ranking weighs against.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "knowledge_bases",
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "knowledge_bases",
        sa.Column(
            "folders",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.create_index(
        "uq_knowledge_bases_workspace_default",
        "knowledge_bases",
        ["workspace_id"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )
    op.add_column("documents", sa.Column("stage", sa.Text(), server_default="", nullable=False))
    op.add_column(
        "documents", sa.Column("progress", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("documents", sa.Column("pages", sa.Integer(), server_default="0", nullable=False))
    op.add_column(
        "documents",
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index(
        "uq_documents_path", "documents", ["knowledge_base_id", "folder", "file_name"], unique=True
    )
    op.add_column(
        "chunks", sa.Column("term_count", sa.Integer(), server_default="0", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("chunks", "term_count")
    op.drop_index("uq_documents_path", table_name="documents")
    op.drop_column("documents", "updated_at")
    op.drop_column("documents", "pages")
    op.drop_column("documents", "progress")
    op.drop_column("documents", "stage")
    op.drop_index("uq_knowledge_bases_workspace_default", table_name="knowledge_bases")
    op.drop_column("knowledge_bases", "folders")
    op.drop_column("knowledge_bases", "is_default")
