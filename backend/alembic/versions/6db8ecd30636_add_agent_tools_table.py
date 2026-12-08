"""add agent_tools table

Revision ID: 6db8ecd30636
Revises: f202f61c0644
Create Date: 2026-07-03 15:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "6db8ecd30636"
down_revision: Union[str, None] = "f202f61c0644"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_tools",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tool_id", sa.String(50), unique=True, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("domain", sa.String(50), nullable=True),
        sa.Column("sub_domain", sa.String(50), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("trigger_keywords", sa.Text(), nullable=False),
        sa.Column("trigger_patterns", sa.JSON(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("implementation_type", sa.String(20), nullable=False, server_default="prompt"),
        sa.Column("parameters", sa.JSON(), nullable=True),
        sa.Column("response_schema", sa.JSON(), nullable=True),
        sa.Column("runtime_config", sa.JSON(), nullable=True),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("version", sa.String(20), nullable=False, server_default="1.0.0"),
        sa.Column("owner_role", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_agent_tools_domain", "agent_tools", ["domain"])
    op.create_index("ix_agent_tools_status", "agent_tools", ["status"])
    op.create_index("ix_agent_tools_priority", "agent_tools", ["priority"])


def downgrade() -> None:
    op.drop_index("ix_agent_tools_priority", table_name="agent_tools")
    op.drop_index("ix_agent_tools_status", table_name="agent_tools")
    op.drop_index("ix_agent_tools_domain", table_name="agent_tools")
    op.drop_table("agent_tools")
