"""rimuove le tabelle dei contenuti del mondo

Zone, stanze, uscite, mob, oggetti e reset vivono ora nei file YAML (`definitions/zones`); `current_room_vnum`
dei personaggi non e' piu' una chiave esterna. Il downgrade ricrea le tabelle VUOTE: i dati si ripristinano solo
da un backup del database (o dall'export YAML).

Revision ID: 62dcb871813e
Revises: d2f5a8c1e3b9
Create Date: 2026-11-03 09:37:35.105827

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite

# revision identifiers, used by Alembic.
revision: str = '62dcb871813e'
down_revision: Union[str, Sequence[str], None] = 'd2f5a8c1e3b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_player_character_current_room_vnum'))
        batch_op.drop_constraint(batch_op.f('fk_player_character_current_room_vnum'), type_='foreignkey')

    # prima le tabelle che dipendono da `room` e `zone`, poi queste (gli indici cadono con la tabella)
    for table in ('room_extra_description', 'exit', 'object_prototype', 'zone_reset_command', 'mob_prototype', 'room', 'zone'):
        op.drop_table(table)


def downgrade() -> None:
    """Downgrade schema (le tabelle tornano vuote)."""
    op.create_table('zone',
    sa.Column('id', sa.INTEGER(), nullable=False),
    sa.Column('vnum', sa.INTEGER(), nullable=False),
    sa.Column('name', sa.VARCHAR(), nullable=False),
    sa.Column('builder', sa.VARCHAR(), nullable=False),
    sa.Column('bottom_vnum', sa.INTEGER(), nullable=False),
    sa.Column('top_vnum', sa.INTEGER(), nullable=False),
    sa.Column('lifespan_minutes', sa.INTEGER(), nullable=False),
    sa.Column('reset_mode', sa.SMALLINT(), nullable=False),
    sa.Column('enabled', sa.BOOLEAN(), server_default=sa.true(), nullable=False),
    sa.Column('min_level', sa.INTEGER(), server_default=sa.text("'1'"), nullable=False),
    sa.Column('max_level', sa.INTEGER(), server_default=sa.text("'1'"), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('zone', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_zone_vnum'), ['vnum'], unique=True)

    op.create_table('room',
    sa.Column('id', sa.INTEGER(), nullable=False),
    sa.Column('vnum', sa.INTEGER(), nullable=False),
    sa.Column('zone_id', sa.INTEGER(), nullable=False),
    sa.Column('name', sa.VARCHAR(), nullable=False),
    sa.Column('description', sa.VARCHAR(), nullable=False),
    sa.Column('sector_type', sa.SMALLINT(), nullable=False),
    sa.Column('flags', sqlite.JSON(), nullable=False),
    sa.Column('heal_rate', sa.INTEGER(), server_default=sa.text("'100'"), nullable=False),
    sa.Column('mana_rate', sa.INTEGER(), server_default=sa.text("'100'"), nullable=False),
    sa.Column('clan_id', sa.VARCHAR(), nullable=True),
    sa.Column('owner', sa.VARCHAR(), nullable=True),
    sa.Column('area', sa.VARCHAR(), nullable=True),
    sa.ForeignKeyConstraint(['zone_id'], ['zone.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('room', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_room_zone_id'), ['zone_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_room_vnum'), ['vnum'], unique=True)
        batch_op.create_index(batch_op.f('ix_room_area'), ['area'], unique=False)

    op.create_table('room_extra_description',
    sa.Column('id', sa.INTEGER(), nullable=False),
    sa.Column('keywords', sa.VARCHAR(), nullable=False),
    sa.Column('text', sa.VARCHAR(), nullable=False),
    sa.Column('room_vnum', sa.INTEGER(), nullable=False),
    sa.ForeignKeyConstraint(['room_vnum'], ['room.vnum'], name=op.f('fk_room_extra_description_room_vnum')),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('room_extra_description', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_room_extra_description_room_vnum'), ['room_vnum'], unique=False)

    op.create_table('exit',
    sa.Column('id', sa.INTEGER(), nullable=False),
    sa.Column('direction', sa.SMALLINT(), nullable=False),
    sa.Column('description', sa.VARCHAR(), nullable=True),
    sa.Column('keywords', sa.VARCHAR(), nullable=True),
    sa.Column('door_flag', sa.SMALLINT(), nullable=False),
    sa.Column('is_open', sa.BOOLEAN(), nullable=False),
    sa.Column('is_locked', sa.BOOLEAN(), nullable=False),
    sa.Column('key_vnum', sa.INTEGER(), nullable=True),
    sa.Column('room_vnum', sa.INTEGER(), nullable=False),
    sa.Column('target_room_vnum', sa.INTEGER(), nullable=True),
    sa.ForeignKeyConstraint(['room_vnum'], ['room.vnum'], name=op.f('fk_exit_room_vnum')),
    sa.ForeignKeyConstraint(['target_room_vnum'], ['room.vnum'], name=op.f('fk_exit_target_room_vnum')),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('exit', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_exit_target_room_vnum'), ['target_room_vnum'], unique=False)
        batch_op.create_index(batch_op.f('ix_exit_room_vnum'), ['room_vnum'], unique=False)

    op.create_table('object_prototype',
    sa.Column('id', sa.INTEGER(), nullable=False),
    sa.Column('vnum', sa.INTEGER(), nullable=False),
    sa.Column('zone_id', sa.INTEGER(), nullable=False),
    sa.Column('keywords', sa.VARCHAR(), nullable=False),
    sa.Column('short_description', sa.VARCHAR(), nullable=False),
    sa.Column('long_description', sa.VARCHAR(), nullable=False),
    sa.Column('action_description', sa.VARCHAR(), nullable=True),
    sa.Column('object_type', sa.SMALLINT(), nullable=False),
    sa.Column('weight', sa.INTEGER(), nullable=False),
    sa.Column('cost', sa.INTEGER(), nullable=False),
    sa.Column('rent', sa.INTEGER(), nullable=False),
    sa.Column('value_0', sa.INTEGER(), nullable=True),
    sa.Column('value_1', sa.INTEGER(), nullable=True),
    sa.Column('value_2', sa.INTEGER(), nullable=True),
    sa.Column('value_3', sa.INTEGER(), nullable=True),
    sa.Column('extra_flags', sqlite.JSON(), nullable=False),
    sa.Column('wear_flags', sqlite.JSON(), nullable=False),
    sa.Column('affects', sqlite.JSON(), nullable=False),
    sa.Column('area', sa.VARCHAR(), nullable=True),
    sa.ForeignKeyConstraint(['zone_id'], ['zone.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('object_prototype', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_object_prototype_zone_id'), ['zone_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_object_prototype_vnum'), ['vnum'], unique=True)
        batch_op.create_index(batch_op.f('ix_object_prototype_area'), ['area'], unique=False)

    op.create_table('zone_reset_command',
    sa.Column('id', sa.INTEGER(), nullable=False),
    sa.Column('zone_id', sa.INTEGER(), nullable=False),
    sa.Column('order_index', sa.INTEGER(), nullable=False),
    sa.Column('command_type', sa.SMALLINT(), nullable=False),
    sa.Column('if_flag', sa.BOOLEAN(), nullable=False),
    sa.Column('arg1', sa.INTEGER(), nullable=True),
    sa.Column('arg2', sa.INTEGER(), nullable=True),
    sa.Column('arg3', sa.INTEGER(), nullable=True),
    sa.Column('arg4', sa.INTEGER(), nullable=True),
    sa.Column('arg_str', sa.VARCHAR(), nullable=True),
    sa.Column('area', sa.VARCHAR(), nullable=True),
    sa.ForeignKeyConstraint(['zone_id'], ['zone.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('zone_reset_command', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_zone_reset_command_zone_id'), ['zone_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_zone_reset_command_area'), ['area'], unique=False)

    op.create_table('mob_prototype',
    sa.Column('id', sa.INTEGER(), nullable=False),
    sa.Column('vnum', sa.INTEGER(), nullable=False),
    sa.Column('zone_id', sa.INTEGER(), nullable=False),
    sa.Column('keywords', sa.VARCHAR(), nullable=False),
    sa.Column('short_description', sa.VARCHAR(), nullable=False),
    sa.Column('long_description', sa.VARCHAR(), nullable=False),
    sa.Column('detailed_description', sa.VARCHAR(), nullable=False),
    sa.Column('level', sa.INTEGER(), nullable=False),
    sa.Column('thac0', sa.INTEGER(), nullable=False),
    sa.Column('armor_class', sa.INTEGER(), nullable=False),
    sa.Column('hp_dice_count', sa.INTEGER(), nullable=False),
    sa.Column('hp_die_size', sa.INTEGER(), nullable=False),
    sa.Column('hp_bonus', sa.INTEGER(), nullable=False),
    sa.Column('damage_dice_count', sa.INTEGER(), nullable=False),
    sa.Column('damage_die_size', sa.INTEGER(), nullable=False),
    sa.Column('damage_bonus', sa.INTEGER(), nullable=False),
    sa.Column('gold', sa.INTEGER(), nullable=False),
    sa.Column('experience', sa.INTEGER(), nullable=False),
    sa.Column('sex', sa.SMALLINT(), nullable=False),
    sa.Column('flags', sqlite.JSON(), nullable=False),
    sa.Column('debuff_skill_id', sa.VARCHAR(), nullable=True),
    sa.Column('alignment', sa.INTEGER(), nullable=False),
    sa.Column('shop_id', sa.VARCHAR(), nullable=True),
    sa.Column('quest_ids', sqlite.JSON(), nullable=False),
    sa.Column('is_banker', sa.BOOLEAN(), nullable=False),
    sa.Column('teaches_class_ids', sqlite.JSON(), nullable=True),
    sa.Column('teaches_skill_ids', sqlite.JSON(), nullable=True),
    sa.Column('race_id', sa.VARCHAR(), nullable=True),
    sa.Column('class_id', sa.VARCHAR(), nullable=True),
    sa.Column('area', sa.VARCHAR(), nullable=True),
    sa.Column('strength', sa.INTEGER(), server_default=sa.text("'0'"), nullable=False),
    sa.Column('dexterity', sa.INTEGER(), server_default=sa.text("'0'"), nullable=False),
    sa.Column('constitution', sa.INTEGER(), server_default=sa.text("'0'"), nullable=False),
    sa.Column('intelligence', sa.INTEGER(), server_default=sa.text("'0'"), nullable=False),
    sa.Column('wisdom', sa.INTEGER(), server_default=sa.text("'0'"), nullable=False),
    sa.Column('charisma', sa.INTEGER(), server_default=sa.text("'0'"), nullable=False),
    sa.ForeignKeyConstraint(['zone_id'], ['zone.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('mob_prototype', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mob_prototype_zone_id'), ['zone_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_mob_prototype_vnum'), ['vnum'], unique=True)
        batch_op.create_index(batch_op.f('ix_mob_prototype_area'), ['area'], unique=False)

    with op.batch_alter_table('player_character', schema=None) as batch_op:
        batch_op.create_foreign_key(batch_op.f('fk_player_character_current_room_vnum'), 'room', ['current_room_vnum'], ['vnum'])
        batch_op.create_index(batch_op.f('ix_player_character_current_room_vnum'), ['current_room_vnum'], unique=False)
