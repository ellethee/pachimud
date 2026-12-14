"""istanti con fuso orario (UTC)

In PostgreSQL le colonne di data erano `TIMESTAMP WITHOUT TIME ZONE` e asyncpg rifiuta un `datetime` con fuso: ora sono
`TIMESTAMP WITH TIME ZONE`, con i valori gia' scritti letti come UTC. In SQLite non cambia nulla (non ha fuso).

Revision ID: e3b7c1d5a902
Revises: d1a5b9c3e7f2
Create Date: 2026-11-16 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e3b7c1d5a902'
down_revision: Union[str, Sequence[str], None] = 'd1a5b9c3e7f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = (("account", "created_at"), ("account", "last_login_at"),
            ("player_character", "created_at"), ("player_character", "last_played_at"))


def upgrade() -> None:
    """Upgrade schema."""
    if op.get_bind().dialect.name != "postgresql":
        return
    for table, column in _COLUMNS:
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE TIMESTAMP WITH TIME ZONE "
                   f"USING {column} AT TIME ZONE 'UTC'")


def downgrade() -> None:
    """Downgrade schema."""
    if op.get_bind().dialect.name != "postgresql":
        return
    for table, column in _COLUMNS:
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE TIMESTAMP WITHOUT TIME ZONE "
                   f"USING {column} AT TIME ZONE 'UTC'")
