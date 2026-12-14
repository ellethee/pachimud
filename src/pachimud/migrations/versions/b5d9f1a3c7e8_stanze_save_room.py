"""stanze SAVE_ROOM: tabella room_objects

Revision ID: b5d9f1a3c7e8
Revises: a4f7c1d9b3e6
Create Date: 2026-11-25 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b5d9f1a3c7e8'
down_revision: Union[str, Sequence[str], None] = 'a4f7c1d9b3e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crea la tabella degli oggetti a terra nelle stanze SAVE_ROOM."""
    op.create_table(
        'room_objects',
        sa.Column('room_vnum', sa.Integer(), autoincrement=False, primary_key=True),
        sa.Column('objects', sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    """Toglie la tabella."""
    op.drop_table('room_objects')
