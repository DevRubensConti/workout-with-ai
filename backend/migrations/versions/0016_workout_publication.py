"""Add publication state and copy attribution to workout plans.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "workout_plans",
        sa.Column("is_public", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "workout_plans", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "workout_plans", sa.Column("copied_from_plan_name", sa.String(length=160), nullable=True)
    )
    op.add_column(
        "workout_plans", sa.Column("copied_from_author", sa.String(length=120), nullable=True)
    )
    op.create_index(
        "ix_workout_plans_is_public_updated_at",
        "workout_plans",
        ["is_public", "updated_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_workout_plans_is_public_updated_at", table_name="workout_plans")
    op.drop_column("workout_plans", "copied_from_author")
    op.drop_column("workout_plans", "copied_from_plan_name")
    op.drop_column("workout_plans", "published_at")
    op.drop_column("workout_plans", "is_public")
