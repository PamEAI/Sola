"""placeholder for missing revision

Revision ID: 0c944ba5c968
Revises: 49a6e1fed27b
Create Date: 2026-06-25 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "0c944ba5c968"
down_revision: Union[str, None] = "49a6e1fed27b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # No-op placeholder: this revision existed in the deployed database but its
    # source file was not persisted. It is kept here so the migration chain stays
    # contiguous.
    pass


def downgrade() -> None:
    pass
