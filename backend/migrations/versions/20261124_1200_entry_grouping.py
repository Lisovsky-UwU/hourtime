"""account preference for time entry grouping

Revision ID: d1320ba485ec
Revises: 436fc2d70503
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d1320ba485ec"
down_revision: str | None = "436fc2d70503"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("entry_grouping", sa.String(16), nullable=False, server_default="consecutive"),
    )


def downgrade() -> None:
    op.drop_column("users", "entry_grouping")
