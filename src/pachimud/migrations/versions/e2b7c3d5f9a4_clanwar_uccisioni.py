"""uccisioni per giocatore nelle guerre di clan: colonna kills di clan_war (estensione clanwar)

Revision ID: e2b7c3d5f9a4
Revises: d1a6b2c4e8f3
Create Date: 2026-12-15 22:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e2b7c3d5f9a4'
down_revision: Union[str, Sequence[str], None] = 'd1a6b2c4e8f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Aggiunge `clan_war.kills` (json, vuoto per le guerre gia' scritte); se la tabella manca (estensione spenta) o la colonna c'e' gia' non fa nulla."""
    insp = sa.inspect(op.get_bind())
    if 'clan_war' not in insp.get_table_names() or 'kills' in {c['name'] for c in insp.get_columns('clan_war')}:
        return
    op.add_column('clan_war', sa.Column('kills', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    """Toglie la colonna (se la tabella c'e')."""
    if 'clan_war' in sa.inspect(op.get_bind()).get_table_names():
        with op.batch_alter_table('clan_war') as batch:
            batch.drop_column('kills')
