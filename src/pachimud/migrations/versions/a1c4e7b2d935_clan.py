"""clan: tabelle clan, clan_member e clan_diary

Revision ID: a1c4e7b2d935
Revises: d8f3b0e5c2a9
Create Date: 2026-11-26 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from pachimud.database.sa_helpers import UTCDateTime

# revision identifiers, used by Alembic.
revision: str = 'a1c4e7b2d935'
down_revision: Union[str, Sequence[str], None] = 'd8f3b0e5c2a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crea le tabelle del sistema di clan."""
    op.create_table(
        'clan',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tag', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('glory', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('glory_record', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('xp_bank', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('shout', sa.String(), nullable=False, server_default=''),
        sa.Column('titles', sa.JSON(), nullable=False),
        sa.Column('created_at', UTCDateTime(), nullable=False),
    )
    op.create_index('ix_clan_tag', 'clan', ['tag'], unique=True)
    op.create_table(
        'clan_member',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('clan_id', sa.Integer(), sa.ForeignKey('clan.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name_key', sa.String(), nullable=False, unique=True),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('account_id', sa.Integer(), nullable=True),
        sa.Column('social_level', sa.Integer(), nullable=False, server_default='10'),
        sa.Column('military_level', sa.Integer(), nullable=False, server_default='10'),
        sa.Column('is_captain', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('mercenary', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('vote', sa.String(), nullable=True),
        sa.Column('diary_read', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('joined_at', UTCDateTime(), nullable=False),
    )
    op.create_index('ix_clan_member_clan_id', 'clan_member', ['clan_id'])
    op.create_table(
        'clan_diary',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('clan_id', sa.Integer(), sa.ForeignKey('clan.id', ondelete='CASCADE'), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('created_at', UTCDateTime(), nullable=False),
    )
    op.create_index('ix_clan_diary_clan_id', 'clan_diary', ['clan_id'])


def downgrade() -> None:
    """Toglie le tabelle dei clan."""
    op.drop_table('clan_diary')
    op.drop_table('clan_member')
    op.drop_index('ix_clan_tag', table_name='clan')
    op.drop_table('clan')
