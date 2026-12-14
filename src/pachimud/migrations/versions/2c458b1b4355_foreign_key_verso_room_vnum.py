"""foreign key verso room.vnum

Revision ID: 2c458b1b4355
Revises: 9d4aa2f29079
Create Date: 2026-10-27 17:15:32.926289

Le FK verso `room` passano da `room.id` a `room.vnum`; i valori esistenti vengono convertiti.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2c458b1b4355'
down_revision: Union[str, Sequence[str], None] = '9d4aa2f29079'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (tabella, colonna vecchia, colonna nuova, nullable)
COLUMNS = [
    ('exit', 'room_id', 'room_vnum', False),
    ('exit', 'target_room_id', 'target_room_vnum', True),
    ('mob_instance', 'room_id', 'room_vnum', False),
    ('object_instance', 'room_id', 'room_vnum', True),
    ('player_character', 'current_room_id', 'current_room_vnum', True),
    ('room_extra_description', 'room_id', 'room_vnum', False),
]


def _convert(table: str, old: str, new: str, nullable: bool, src_key: str, dst_key: str) -> None:
    """Sostituisce la colonna `old` con `new`, copiando i valori tramite `room.<src_key>` -> `room.<dst_key>`."""
    with op.batch_alter_table(table) as batch_op:
        batch_op.add_column(sa.Column(new, sa.Integer(), nullable=True))
    op.execute(
        f'UPDATE "{table}" SET {new} = (SELECT r.{dst_key} FROM room r WHERE r.{src_key} = "{table}".{old})'
    )
    with op.batch_alter_table(table) as batch_op:
        batch_op.drop_index(f'ix_{table}_{old}')
        batch_op.drop_column(old)
        batch_op.alter_column(new, existing_type=sa.Integer(), nullable=nullable)
        batch_op.create_index(f'ix_{table}_{new}', [new], unique=False)
        batch_op.create_foreign_key(f'fk_{table}_{new}', 'room', [new], [dst_key])


def upgrade() -> None:
    """Upgrade schema."""
    for table, old, new, nullable in COLUMNS:
        _convert(table, old, new, nullable, 'id', 'vnum')


def downgrade() -> None:
    """Downgrade schema."""
    for table, old, new, nullable in COLUMNS:
        _convert(table, new, old, nullable, 'vnum', 'id')
