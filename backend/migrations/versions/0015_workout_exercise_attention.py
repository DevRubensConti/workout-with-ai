"""Store contextual attention notes on workout exercises.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "workout_day_exercises",
        sa.Column("attention_reason", sa.String(length=350), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("workout_day_exercises", "attention_reason")
