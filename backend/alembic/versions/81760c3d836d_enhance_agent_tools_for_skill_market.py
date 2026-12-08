"""enhance agent_tools for skill/market features

Revision ID: 81760c3d836d
Revises: c2eb6de9076e
Create Date: 2026-07-07 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "81760c3d836d"
down_revision: Union[str, None] = "c2eb6de9076e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # AgentTool skill/market fields
    op.add_column("agent_tools", sa.Column("when_to_use", sa.Text(), nullable=True))
    op.add_column("agent_tools", sa.Column("examples", sa.JSON(), nullable=True))
    op.add_column("agent_tools", sa.Column("variables", sa.JSON(), nullable=True))
    op.add_column("agent_tools", sa.Column("is_clonable", sa.Boolean(), nullable=True))
    op.add_column("agent_tools", sa.Column("icon", sa.String(50), nullable=True))
    op.add_column("agent_tools", sa.Column("color", sa.String(50), nullable=True))
    op.add_column("agent_tools", sa.Column("usage_count", sa.Integer(), nullable=True))
    op.add_column("agent_tools", sa.Column("last_used_at", sa.DateTime(), nullable=True))

    # Default values
    op.execute("UPDATE agent_tools SET is_clonable = true WHERE is_clonable IS NULL")
    op.execute("UPDATE agent_tools SET usage_count = 0 WHERE usage_count IS NULL")

    op.alter_column("agent_tools", "is_clonable", nullable=False)
    op.alter_column("agent_tools", "usage_count", nullable=False)


def downgrade() -> None:
    op.drop_column("agent_tools", "last_used_at")
    op.drop_column("agent_tools", "usage_count")
    op.drop_column("agent_tools", "color")
    op.drop_column("agent_tools", "icon")
    op.drop_column("agent_tools", "is_clonable")
    op.drop_column("agent_tools", "variables")
    op.drop_column("agent_tools", "examples")
    op.drop_column("agent_tools", "when_to_use")
