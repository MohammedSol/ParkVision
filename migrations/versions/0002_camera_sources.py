"""Persistent configuration of UI-managed cameras."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "camera_sources",
        sa.Column(
            "camera_id", sa.String(), sa.ForeignKey("cameras.id"), primary_key=True
        ),
        sa.Column("config", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("camera_sources")
