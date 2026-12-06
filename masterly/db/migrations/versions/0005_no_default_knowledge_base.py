"""Knowledge bases without a default: a conversation searches only the bases chosen.

The bases once made as defaults stay, as ordinary bases with their documents.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("uq_knowledge_bases_workspace_default", table_name="knowledge_bases")
    op.drop_column("knowledge_bases", "is_default")


def downgrade() -> None:
    op.add_column(
        "knowledge_bases",
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_index(
        "uq_knowledge_bases_workspace_default",
        "knowledge_bases",
        ["workspace_id"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )
