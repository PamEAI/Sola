"""add_ontology_tables

Revision ID: 7f3d4ae9e62e
Revises: 97f445866cd2
Create Date: 2026-07-14 20:45:03.104063

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '7f3d4ae9e62e'
down_revision: Union[str, Sequence[str], None] = '97f445866cd2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create ontology related tables."""
    op.create_table(
        'ontologies',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('namespace', sa.String(255), nullable=False, unique=True),
        sa.Column('version', sa.String(20), nullable=False, server_default='1.0.0'),
        sa.Column('file_path', sa.String(500), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='draft'),
        sa.Column('is_system', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('parent_id', sa.String(36), sa.ForeignKey('ontologies.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_by', sa.String(36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_ontologies_status', 'ontologies', ['status'])
    op.create_index('ix_ontologies_is_system', 'ontologies', ['is_system'])

    op.create_table(
        'ontology_changes',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('ontology_id', sa.String(36), sa.ForeignKey('ontologies.id', ondelete='CASCADE'), nullable=False),
        sa.Column('change_type', sa.String(20), nullable=False),
        sa.Column('change_detail', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('applied_by', sa.String(36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('applied_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('reverted_from', sa.String(36), sa.ForeignKey('ontology_changes.id'), nullable=True),
    )

    op.create_table(
        'ontology_session_states',
        sa.Column('session_id', sa.String(36), primary_key=True),
        sa.Column('state', sa.String(50), nullable=False),
        sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    """Drop ontology related tables."""
    op.drop_table('ontology_session_states')
    op.drop_table('ontology_changes')
    op.drop_index('ix_ontologies_is_system', table_name='ontologies')
    op.drop_index('ix_ontologies_status', table_name='ontologies')
    op.drop_table('ontologies')
