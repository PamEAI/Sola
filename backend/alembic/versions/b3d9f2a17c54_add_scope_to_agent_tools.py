"""add scope to agent_tools

Revision ID: b3d9f2a17c54
Revises: 7f3d4ae9e62e
Create Date: 2026-07-21 12:00:00.000000

为 agent_tools 增加作用域字段：
- scope：general（通用，自由对话可匹配）/ ontology（本体专属，仅本体 FSM 按 tool_id 调用）
- bound_ontology：本体专属工具归属的本体命名空间（弱绑定，仅展示与筛选用）
存量三重一大审计配套工具（sanda_*）回填为 ontology 作用域。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b3d9f2a17c54"
down_revision: Union[str, None] = "7f3d4ae9e62e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_tools",
        sa.Column("scope", sa.String(20), nullable=False, server_default="general"),
    )
    op.add_column(
        "agent_tools",
        sa.Column("bound_ontology", sa.String(255), nullable=True),
    )
    op.create_index("ix_agent_tools_scope", "agent_tools", ["scope"])
    # 三重一大审计配套工具标记为本体专属
    op.execute(
        "UPDATE agent_tools SET scope='ontology', "
        "bound_ontology='http://sola.local/ontology/sanda-yida-audit' "
        "WHERE tool_id LIKE 'sanda\\_%' ESCAPE '\\'"
    )


def downgrade() -> None:
    op.drop_index("ix_agent_tools_scope", table_name="agent_tools")
    op.drop_column("agent_tools", "bound_ontology")
    op.drop_column("agent_tools", "scope")
