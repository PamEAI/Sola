"""drop_convert_results_table

Revision ID: 97f445866cd2
Revises: 0f51558ba388
Create Date: 2026-07-11 18:00:06.668319

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '97f445866cd2'
down_revision: Union[str, Sequence[str], None] = '0f51558ba388'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop legacy convert_results table."""
    op.execute(sa.text('DROP TABLE IF EXISTS convert_results CASCADE'))


def downgrade() -> None:
    """Downgrade is not supported for this cleanup migration."""
    pass
