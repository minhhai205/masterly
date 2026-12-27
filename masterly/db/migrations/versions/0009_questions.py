"""The questions asked about each concept, with their answers and results.

They take the place of ``assessments`` and of ``learning_paths.state``, which the
earlier way of studying used; no path made since 0008 has anything in either.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-27
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UUID = postgresql.UUID(as_uuid=True)
_JSON = postgresql.JSONB(astext_type=sa.Text())
_STATUSES = "'new', 'learning', 'passed', 'mastered', 'relearn', 'later'"


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)


def _concept_statuses(names: str) -> None:
    op.drop_constraint(op.f("ck_path_concepts_status"), "path_concepts", type_="check")
    op.create_check_constraint(
        op.f("ck_path_concepts_status"), "path_concepts", f"status IN ({names})"
    )


def upgrade() -> None:
    op.create_table(
        "questions",
        sa.Column("id", _UUID, nullable=False),
        sa.Column("concept_id", _UUID, nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options", _JSON, nullable=True),
        sa.Column("explanation", sa.Text(), server_default="", nullable=False),
        sa.Column("answer", sa.Text(), server_default="", nullable=False),
        sa.Column("ideas", _JSON, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("quote", sa.Text(), server_default="", nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("status", sa.Text(), server_default="waiting", nullable=False),
        sa.Column("response", sa.Text(), nullable=True),
        sa.Column("assisted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("detail", _JSON, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("review_no", sa.Integer(), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        _now("created_at"),
        sa.CheckConstraint(
            "purpose IN ('practice', 'final', 'review', 'probe')", name=op.f("ck_questions_purpose")
        ),
        sa.CheckConstraint("type IN ('choice', 'short', 'open')", name=op.f("ck_questions_type")),
        sa.CheckConstraint(
            "status IN ('waiting', 'done', 'skipped', 'void')", name=op.f("ck_questions_status")
        ),
        sa.CheckConstraint(
            "result IN ('correct', 'partial', 'incorrect')", name=op.f("ck_questions_result")
        ),
        sa.ForeignKeyConstraint(
            ["concept_id"],
            ["path_concepts.id"],
            name=op.f("fk_questions_concept_id_path_concepts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_questions")),
    )
    op.create_index("ix_questions_concept", "questions", ["concept_id", "created_at"])
    # "claimed": the learner says they know it and has not been asked yet; "known": asked, and right.
    _concept_statuses(f"{_STATUSES}, 'claimed', 'known'")
    op.drop_table("assessments")
    op.drop_column("learning_paths", "state")


def downgrade() -> None:
    op.add_column(
        "learning_paths",
        sa.Column("state", _JSON, server_default=sa.text("'{}'::jsonb"), nullable=False),
    )
    op.create_table(
        "assessments",
        sa.Column("id", _UUID, nullable=False),
        sa.Column("path_id", _UUID, nullable=False),
        sa.Column("knowledge_point_id", sa.Text(), nullable=False),
        sa.Column("session_id", _UUID, nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("question", _JSON, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("detail", _JSON, server_default=sa.text("'{}'::jsonb"), nullable=False),
        _now("created_at"),
        sa.CheckConstraint("kind IN ('quiz', 'qualitative', 'review')", name=op.f("ck_assessments_kind")),
        sa.CheckConstraint(
            "result IN ('correct', 'incorrect', 'partial')", name=op.f("ck_assessments_result")
        ),
        sa.ForeignKeyConstraint(
            ["path_id"],
            ["learning_paths.id"],
            name=op.f("fk_assessments_path_id_learning_paths"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_assessments_session_id_sessions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assessments")),
    )
    op.create_index(
        "ix_assessments_path_point", "assessments", ["path_id", "knowledge_point_id", "created_at"]
    )
    op.create_index(op.f("ix_assessments_session_id"), "assessments", ["session_id"])
    op.execute("UPDATE path_concepts SET status = 'new' WHERE status IN ('claimed', 'known')")
    _concept_statuses(_STATUSES)
    op.drop_table("questions")
