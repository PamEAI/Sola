"""add model_override to agent_tools

Revision ID: 26e5191e9ec3
Revises: 6db8ecd30636
Create Date: 2026-07-04 15:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "26e5191e9ec3"
down_revision: Union[str, None] = "6db8ecd30636"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_tools",
        sa.Column("model_override", sa.String(255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agent_tools", "model_override")
