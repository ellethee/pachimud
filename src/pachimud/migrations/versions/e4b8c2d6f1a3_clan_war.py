"""clan_war: le guerre di clan

Revision ID: e4b8c2d6f1a3
Revises: d3f7a1c9e5b2
Create Date: 2026-12-14 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from pachimud.database.sa_helpers import UTCDateTime

# revision identifiers, used by Alembic.
revision: str = 'e4b8c2d6f1a3'
down_revision: Union[str, Sequence[str], None] = 'd3f7a1c9e5b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crea la tabella delle guerre di clan."""
    op.create_table(
        'clan_war',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('host', sa.String(), nullable=False),
        sa.Column('guest', sa.String(), nullable=False),
        sa.Column('state', sa.String(), nullable=False, server_default='offer'),
        sa.Column('declared_at', UTCDateTime(), nullable=False),
        sa.Column('start_at', UTCDateTime(), nullable=False),
        sa.Column('end_at', UTCDateTime(), nullable=False),
        sa.Column('ended_at', UTCDateTime(), nullable=True),
        sa.Column('score_host', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('score_guest', sa.Integer(), nullable=False, server_default='0'),
    )
    op.create_index('ix_clan_war_host', 'clan_war', ['host'])
    op.create_index('ix_clan_war_guest', 'clan_war', ['guest'])
    op.create_index('ix_clan_war_state', 'clan_war', ['state'])


def downgrade() -> None:
    """Toglie la tabella delle guerre di clan."""
    op.drop_index('ix_clan_war_state', table_name='clan_war')
    op.drop_index('ix_clan_war_guest', table_name='clan_war')
    op.drop_index('ix_clan_war_host', table_name='clan_war')
    op.drop_table('clan_war')
