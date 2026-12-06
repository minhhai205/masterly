"""Notes in folders: a note keeps its folder and a revision; a workspace keeps
the folder paths of its notes, so that an empty folder still shows.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("notes", sa.Column("folder", sa.Text(), server_default="", nullable=False))
    op.add_column(
        "notes", sa.Column("revision", sa.Integer(), server_default=sa.text("0"), nullable=False)
    )
    op.add_column(
        "workspaces",
        sa.Column(
            "note_folders",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("workspaces", "note_folders")
    op.drop_column("notes", "revision")
    op.drop_column("notes", "folder")
