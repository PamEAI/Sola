"""initial schema - baseline stamp

Revision ID: 5f22698c0ab7
Revises: 
Create Date: 2026-06-25 02:52:55.210700

This is a baseline migration that stamps the current database state.
All tables already exist (created by SQLAlchemy's create_all or manually).
Future migrations will track incremental changes.

Note: Some tables exist in the DB but are NOT tracked by Alembic:
- checkpoints, checkpoint_blobs, checkpoint_writes, checkpoint_migrations
  (managed by LangGraph's AsyncPostgresSaver)
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '5f22698c0ab7'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Baseline - no changes needed, all tables already exist."""
    pass


def downgrade() -> None:
    """Baseline - no downgrade needed."""
    pass
