"""split_document_status_into_is_parsed_and_is_extracted

Revision ID: 49a6e1fed27b
Revises: 899445616329
Create Date: 2026-06-25 15:00:42.362219

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '49a6e1fed27b'
down_revision: Union[str, Sequence[str], None] = '899445616329'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('documents', schema=None) as batch_op:
        batch_op.add_column(sa.Column('is_parsed', sa.Boolean(), nullable=False, server_default=sa.text('false')))
        batch_op.add_column(sa.Column('is_extracted', sa.Boolean(), nullable=False, server_default=sa.text('false')))
        batch_op.drop_index('ix_documents_file_type_status')
        batch_op.drop_index('ix_documents_status')
        batch_op.create_index('ix_documents_file_type_is_parsed', ['file_type', 'is_parsed'], unique=False)
        batch_op.create_index('ix_documents_is_extracted', ['is_extracted'], unique=False)
        batch_op.create_index('ix_documents_is_parsed', ['is_parsed'], unique=False)

    # Migrate old status values to new boolean flags
    documents = sa.table(
        'documents',
        sa.column('status', sa.String(50)),
        sa.column('is_parsed', sa.Boolean()),
        sa.column('is_extracted', sa.Boolean()),
    )
    op.execute(
        documents.update()
        .where(documents.c.status == 'parsed')
        .values(is_parsed=True)
    )
    op.execute(
        documents.update()
        .where(documents.c.status == 'extracted')
        .values(is_extracted=True)
    )

    with op.batch_alter_table('documents', schema=None) as batch_op:
        batch_op.drop_column('status')

    # Remove server defaults after migration
    op.alter_column('documents', 'is_parsed', server_default=None)
    op.alter_column('documents', 'is_extracted', server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('documents', schema=None) as batch_op:
        batch_op.add_column(sa.Column('status', sa.VARCHAR(length=50), autoincrement=False, nullable=False, server_default=sa.text("'uploaded'")))
        batch_op.drop_index('ix_documents_is_parsed')
        batch_op.drop_index('ix_documents_is_extracted')
        batch_op.drop_index('ix_documents_file_type_is_parsed')
        batch_op.create_index('ix_documents_status', ['status'], unique=False)
        batch_op.create_index('ix_documents_file_type_status', ['file_type', 'status'], unique=False)
        batch_op.drop_column('is_extracted')
        batch_op.drop_column('is_parsed')

    op.alter_column('documents', 'status', server_default=None)
