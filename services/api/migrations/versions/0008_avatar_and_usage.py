"""avatar id in presenter settings, usage numbers on meetings

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "presenter_settings", sa.Column("avatar_id", sa.Text(), server_default="", nullable=False)
    )
    op.add_column("meetings", sa.Column("usage", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("meetings", "usage")
    op.drop_column("presenter_settings", "avatar_id")
