"""stato per personaggio delle estensioni in tabelle proprie (ext_*): crea le tabelle e vi copia i dati delle colonne

Le colonne di `player_character` restano (le toglie la migrazione successiva). Si copiano solo le righe con valori diversi dal default.

Revision ID: a1c5e7b3d902
Revises: f4a8c2d6e1b9
Create Date: 2026-12-01 12:00:00.000000

"""
from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'a1c5e7b3d902'
down_revision: Union[str, Sequence[str], None] = 'f4a8c2d6e1b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# tabella ext_* -> colonne `(colonna di player_character, colonna di ext_*, tipo, server_default, valore di default)`
TABLES: dict[str, list[tuple[str, str, Any, str, Any]]] = {
    'ext_runes': [('runes', 'runes', sa.Integer, '0', 0)],
    'ext_necromancer': [('souls', 'souls', sa.Integer, '0', 0)],
    'ext_invasion': [('scalps', 'scalps', sa.Integer, '0', 0), ('scalp_fraction', 'scalp_fraction', sa.Float, '0', 0.0),
                     ('scalps_total', 'scalps_total', sa.Integer, '0', 0), ('invasions_joined', 'invasions_joined', sa.Integer, '0', 0)],
    'ext_market': [('market', 'data', sa.JSON, '{}', {})],
    'ext_bounty': [('bounty', 'data', sa.JSON, '{}', {})],
    'ext_challenge': [('duel', 'data', sa.JSON, '{}', {})],
}


def upgrade() -> None:
    """Crea le tabelle `ext_*` (una riga per personaggio, `ondelete=CASCADE`) e copia i valori non di default."""
    conn = op.get_bind()
    existing = set(sa.inspect(conn).get_table_names())
    for table, cols in TABLES.items():
        if table in existing:
            continue
        op.create_table(
            table,
            sa.Column('character_id', sa.Integer(), sa.ForeignKey('player_character.id', ondelete='CASCADE'), primary_key=True),
            *(sa.Column(new, t(), nullable=False, server_default=sd) for _, new, t, sd, _ in cols),
        )
        pc = sa.table('player_character', sa.column('id', sa.Integer), *(sa.column(old, t()) for old, _, t, _, _ in cols))
        target = sa.table(table, sa.column('character_id', sa.Integer), *(sa.column(new, t()) for _, new, t, _, _ in cols))
        rows = conn.execute(sa.select(pc)).all()
        copy = [{'character_id': r[0], **{new: r[i] for i, (_, new, _, _, _) in enumerate(cols, 1)}}
                for r in rows if any(r[i] is not None and r[i] != d for i, (_, _, _, _, d) in enumerate(cols, 1))]
        if copy:
            conn.execute(sa.insert(target), copy)


def downgrade() -> None:
    """Toglie le tabelle `ext_*` (i dati stanno ancora nelle colonne di `player_character`)."""
    for table in reversed(list(TABLES)):
        op.drop_table(table)
