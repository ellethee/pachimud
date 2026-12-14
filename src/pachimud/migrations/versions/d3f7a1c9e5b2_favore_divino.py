"""favore divino: tabella ext_favor (estensione favor)

Revision ID: d3f7a1c9e5b2
Revises: c4e8a1f6b3d7
Create Date: 2026-12-14 23:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd3f7a1c9e5b2'
down_revision: Union[str, Sequence[str], None] = 'c4e8a1f6b3d7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crea `ext_favor` (una riga per personaggio, `ondelete=CASCADE`); se esiste gia' (creata da `db init`) non fa nulla."""
    if 'ext_favor' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'ext_favor',
        sa.Column('character_id', sa.Integer(), sa.ForeignKey('player_character.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('deity', sa.String(40), nullable=False),
        sa.Column('favor', sa.Integer(), nullable=False),
        sa.Column('offered_at', sa.Float(), nullable=False),
    )


def downgrade() -> None:
    """Toglie la tabella."""
    op.drop_table('ext_favor')
