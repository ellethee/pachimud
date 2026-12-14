"""toglie da player_character le colonne dello stato delle estensioni (ora in ext_*)

Revision ID: b7d2f4a8c613
Revises: a1c5e7b3d902
Create Date: 2026-12-01 12:30:00.000000

"""
from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b7d2f4a8c613'
down_revision: Union[str, Sequence[str], None] = 'a1c5e7b3d902'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# tabella ext_* -> colonne `(colonna di player_character, colonna di ext_*, tipo, server_default)`
TABLES: dict[str, list[tuple[str, str, Any, str]]] = {
    'ext_runes': [('runes', 'runes', sa.Integer, '0')],
    'ext_necromancer': [('souls', 'souls', sa.Integer, '0')],
    'ext_invasion': [('scalps', 'scalps', sa.Integer, '0'), ('scalp_fraction', 'scalp_fraction', sa.Float, '0'),
                     ('scalps_total', 'scalps_total', sa.Integer, '0'), ('invasions_joined', 'invasions_joined', sa.Integer, '0')],
    'ext_market': [('market', 'data', sa.JSON, '{}')],
    'ext_bounty': [('bounty', 'data', sa.JSON, '{}')],
    'ext_challenge': [('duel', 'data', sa.JSON, '{}')],
}


def upgrade() -> None:
    """Toglie le colonne (i dati sono gia' in `ext_*`, copiati dalla migrazione precedente)."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        for cols in TABLES.values():
            for old, _, _, _ in cols:
                batch_op.drop_column(old)


def downgrade() -> None:
    """Ricrea le colonne (default 0 / `{}`) e vi ricopia i dati dalle tabelle `ext_*`."""
    with op.batch_alter_table('player_character', schema=None) as batch_op:
        for cols in TABLES.values():
            for old, _, t, default in cols:
                batch_op.add_column(sa.Column(old, t(), nullable=False, server_default=default))
    conn = op.get_bind()
    for table, cols in TABLES.items():
        src = sa.table(table, sa.column('character_id', sa.Integer), *(sa.column(new, t()) for _, new, t, _ in cols))
        pc = sa.table('player_character', sa.column('id', sa.Integer), *(sa.column(old, t()) for old, _, t, _ in cols))
        for row in conn.execute(sa.select(src)).all():
            conn.execute(sa.update(pc).where(pc.c.id == row[0]).values({old: row[i] for i, (old, _, _, _) in enumerate(cols, 1)}))
