"""Mandatory social profiles and mutual friendships.

Revision ID: 0017
Revises: 0016
"""

import base64
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    profiles = sa.table(
        "user_profiles",
        sa.column("id", sa.Uuid()),
        sa.column("user_id", sa.Uuid()),
        sa.column("username", sa.String()),
        sa.column("display_name", sa.String()),
        sa.column("is_private", sa.Boolean()),
    )
    users = sa.table("users", sa.column("id", sa.Uuid()))
    missing = (
        connection.execute(
            sa.select(users.c.id).where(
                ~sa.exists(sa.select(1).where(profiles.c.user_id == users.c.id))
            )
        )
        .scalars()
        .all()
    )
    for user_id in missing:
        username = "u_" + base64.b32encode(user_id.bytes).decode("ascii").rstrip("=").lower()
        while (
            connection.scalar(sa.select(profiles.c.id).where(profiles.c.username == username))
            is not None
        ):
            username = (
                "u_" + base64.b32encode(uuid.uuid4().bytes).decode("ascii").rstrip("=").lower()
            )
        connection.execute(
            profiles.insert().values(
                id=uuid.uuid4(),
                user_id=user_id,
                username=username,
                display_name=f"Membro {username[-6:]}",
                is_private=True,
            )
        )

    op.create_table(
        "friendships",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_low_id",
            sa.Uuid(),
            sa.ForeignKey("user_profiles.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_high_id",
            sa.Uuid(),
            sa.ForeignKey("user_profiles.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "requested_by_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("user_low_id", "user_high_id", name="uq_friendships_pair"),
        sa.CheckConstraint("user_low_id < user_high_id", name="ck_friendships_ordered_pair"),
        sa.CheckConstraint(
            "requested_by_id IN (user_low_id, user_high_id)", name="ck_friendships_requester"
        ),
        sa.CheckConstraint(
            "(status = 'pending' AND accepted_at IS NULL) OR "
            "(status = 'accepted' AND accepted_at IS NOT NULL)",
            name="ck_friendships_state",
        ),
    )
    op.create_index("ix_friendships_user_high_id_status", "friendships", ["user_high_id", "status"])
    if op.get_context().dialect.name == "postgresql":
        op.execute("ALTER TABLE friendships ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("ix_friendships_user_high_id_status", table_name="friendships")
    op.drop_table("friendships")
