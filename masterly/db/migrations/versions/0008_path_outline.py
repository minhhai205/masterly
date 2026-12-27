"""The outline of a learning path in tables: parts, the concepts to learn, where
each comes from and what it needs first; and how far building it has come.

The paths made before had their outline in another shape and are deleted, with
their conversations and graded answers.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-27
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UUID = postgresql.UUID(as_uuid=True)
_JSON = postgresql.JSONB(astext_type=sa.Text())


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)


def _belongs(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=op.f(f"fk_{table}_{column}_{target}"), ondelete="CASCADE"
    )


def upgrade() -> None:
    op.execute("DELETE FROM sessions WHERE path_id IS NOT NULL")
    op.execute("DELETE FROM learning_paths")

    for column in (
        sa.Column("name", sa.Text(), server_default="", nullable=False),
        sa.Column("emoji", sa.Text(), server_default="", nullable=False),
        sa.Column("prior_knowledge", sa.Text(), server_default="", nullable=False),
        sa.Column("review_reminders", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("stage", sa.Text(), server_default="", nullable=False),
        sa.Column("progress", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error", sa.Text(), server_default="", nullable=False),
        sa.Column("candidates", _JSON, server_default=sa.text("'{}'::jsonb"), nullable=False),
    ):
        op.add_column("learning_paths", column)
    op.drop_constraint(op.f("ck_learning_paths_status"), "learning_paths", type_="check")
    op.create_check_constraint(
        op.f("ck_learning_paths_status"), "learning_paths", "status IN ('draft', 'active')"
    )

    op.create_table(
        "path_documents",
        sa.Column("path_id", _UUID, nullable=False),
        sa.Column("document_id", _UUID, nullable=False),
        _belongs("path_documents", "path_id", "learning_paths"),
        _belongs("path_documents", "document_id", "documents"),
        sa.PrimaryKeyConstraint("path_id", "document_id", name=op.f("pk_path_documents")),
    )
    op.create_index(op.f("ix_path_documents_document_id"), "path_documents", ["document_id"])
    op.create_table(
        "path_parts",
        sa.Column("id", _UUID, nullable=False),
        sa.Column("path_id", _UUID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("objective", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.Text(), server_default="new", nullable=False),
        _now("created_at"),
        _now("updated_at"),
        sa.CheckConstraint(
            "status IN ('new', 'learning', 'passed', 'later', 'known')",
            name=op.f("ck_path_parts_status"),
        ),
        _belongs("path_parts", "path_id", "learning_paths"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_path_parts")),
    )
    op.create_index(op.f("ix_path_parts_path_id"), "path_parts", ["path_id"])
    op.create_table(
        "path_concepts",
        sa.Column("id", _UUID, nullable=False),
        sa.Column("part_id", _UUID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="new", nullable=False),
        sa.Column("ideas", _JSON, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("mastery", sa.REAL(), server_default=sa.text("0.1"), nullable=False),
        sa.Column("stability", sa.REAL(), nullable=True),
        sa.Column("difficulty", sa.REAL(), nullable=True),
        sa.Column("last_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('new', 'learning', 'passed', 'mastered', 'relearn', 'later')",
            name=op.f("ck_path_concepts_status"),
        ),
        sa.CheckConstraint("mastery BETWEEN 0 AND 1", name=op.f("ck_path_concepts_mastery")),
        sa.CheckConstraint("stability > 0", name=op.f("ck_path_concepts_stability")),
        sa.CheckConstraint("difficulty BETWEEN 1 AND 10", name=op.f("ck_path_concepts_difficulty")),
        _belongs("path_concepts", "part_id", "path_parts"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_path_concepts")),
    )
    op.create_index(op.f("ix_path_concepts_part_id"), "path_concepts", ["part_id"])
    op.create_index(op.f("ix_path_concepts_next_review_at"), "path_concepts", ["next_review_at"])
    op.create_table(
        "path_concept_sources",
        sa.Column("concept_id", _UUID, nullable=False),
        sa.Column("document_concept_id", _UUID, nullable=False),
        _belongs("path_concept_sources", "concept_id", "path_concepts"),
        _belongs("path_concept_sources", "document_concept_id", "document_concepts"),
        sa.PrimaryKeyConstraint(
            "concept_id", "document_concept_id", name=op.f("pk_path_concept_sources")
        ),
    )
    op.create_index(
        op.f("ix_path_concept_sources_document_concept_id"),
        "path_concept_sources",
        ["document_concept_id"],
    )
    op.create_table(
        "path_concept_prerequisites",
        sa.Column("concept_id", _UUID, nullable=False),
        sa.Column("requires_id", _UUID, nullable=False),
        sa.Column("reason", sa.Text(), server_default="", nullable=False),
        sa.Column("moved_up", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint(
            "concept_id <> requires_id", name=op.f("ck_path_concept_prerequisites_not_itself")
        ),
        _belongs("path_concept_prerequisites", "concept_id", "path_concepts"),
        _belongs("path_concept_prerequisites", "requires_id", "path_concepts"),
        sa.PrimaryKeyConstraint(
            "concept_id", "requires_id", name=op.f("pk_path_concept_prerequisites")
        ),
    )
    op.create_index(
        op.f("ix_path_concept_prerequisites_requires_id"),
        "path_concept_prerequisites",
        ["requires_id"],
    )


def downgrade() -> None:
    for table in (
        "path_concept_prerequisites",
        "path_concept_sources",
        "path_concepts",
        "path_parts",
        "path_documents",
    ):
        op.drop_table(table)
    op.execute("DELETE FROM learning_paths WHERE status = 'draft'")
    op.drop_constraint(op.f("ck_learning_paths_status"), "learning_paths", type_="check")
    op.create_check_constraint(
        op.f("ck_learning_paths_status"), "learning_paths", "status IN ('active', 'archived')"
    )
    for column in (
        "candidates",
        "error",
        "progress",
        "stage",
        "review_reminders",
        "prior_knowledge",
        "emoji",
        "name",
    ):
        op.drop_column("learning_paths", column)
