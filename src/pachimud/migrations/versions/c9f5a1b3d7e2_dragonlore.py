"""consapevolezza del drago: tabella ext_dragonlore (estensione dragonlore)

Revision ID: c9f5a1b3d7e2
Revises: b8e4f0a2c6d1
Create Date: 2026-12-15 19:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c9f5a1b3d7e2'
down_revision: Union[str, Sequence[str], None] = 'b8e4f0a2c6d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crea `ext_dragonlore` (una riga per personaggio, `ondelete=CASCADE`); se esiste gia' (creata da `db init`) non fa nulla."""
    if 'ext_dragonlore' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'ext_dragonlore',
        sa.Column('character_id', sa.Integer(), sa.ForeignKey('player_character.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('slain', sa.Integer(), nullable=False),
        sa.Column('aware', sa.Boolean(), nullable=False),
    )


def downgrade() -> None:
    """Toglie la tabella."""
    op.drop_table('ext_dragonlore')
