"""add extra_headers to available_models

Revision ID: f202f61c0644
Revises: 49a6e1fed27b
Create Date: 2026-06-25 13:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f202f61c0644"
down_revision: Union[str, None] = "0c944ba5c968"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "available_models",
        sa.Column("extra_headers", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("available_models", "extra_headers")
