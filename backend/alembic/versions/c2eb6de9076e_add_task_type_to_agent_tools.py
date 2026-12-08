"""add task_type to agent_tools

Revision ID: c2eb6de9076e
Revises: 26e5191e9ec3
Create Date: 2026-07-06 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c2eb6de9076e"
down_revision: Union[str, None] = "26e5191e9ec3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_tools",
        sa.Column("task_type", sa.String(50), nullable=True),
    )
    op.create_index("ix_agent_tools_task_type", "agent_tools", ["task_type"])


def downgrade() -> None:
    op.drop_index("ix_agent_tools_task_type", table_name="agent_tools")
    op.drop_column("agent_tools", "task_type")
