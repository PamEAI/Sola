"""drop_document_center_tables

删除文档中心专属表：folders / parse_results / extract_results
（计划 v2.0 §7.2；templates 表保留表结构停用 UI，决策 A2）

Revision ID: c9e1f2a3b4d5
Revises: b3d9f2a17c54
Create Date: 2026-08-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c9e1f2a3b4d5'
down_revision: Union[str, Sequence[str], None] = 'b3d9f2a17c54'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop document-center tables（先清 documents.folder_id 残留列与 FK）。"""
    # 1. documents.folder_id 在 SQLAlchemy 模型中已移除，这里同步清理 DB 列（含其索引与 FK）
    op.execute(sa.text('ALTER TABLE documents DROP COLUMN IF EXISTS folder_id'))

    # 2. 删除三张文档中心专属表（CASCADE 一并处理外键约束）
    op.execute(sa.text('DROP TABLE IF EXISTS extract_results CASCADE'))
    op.execute(sa.text('DROP TABLE IF EXISTS parse_results CASCADE'))
    op.execute(sa.text('DROP TABLE IF EXISTS folders CASCADE'))


def downgrade() -> None:
    """Downgrade is not supported for this cleanup migration."""
    pass
