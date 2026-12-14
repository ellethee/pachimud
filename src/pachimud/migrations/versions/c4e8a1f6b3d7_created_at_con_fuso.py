"""`created_at` di bacheche e posta con fuso orario su PostgreSQL, come nei modelli (`UTCDateTime`) e in `db init`

La migrazione f3c6d8e0a2b4 le aveva create senza fuso: un istante scritto in UTC tornava spostato del fuso del server.
I valori vecchi sono l'ora locale del server (quella in cui PostgreSQL li aveva convertiti), quindi `::timestamptz`
li interpreta nel fuso della sessione e ridà lo stesso istante. Su SQLite il tipo non conta e non si fa nulla.

Revision ID: c4e8a1f6b3d7
Revises: b7d2f4a8c613
Create Date: 2026-12-02 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'c4e8a1f6b3d7'
down_revision: Union[str, Sequence[str], None] = 'b7d2f4a8c613'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ('board_message', 'mail_message')


def upgrade() -> None:
    """Su PostgreSQL `created_at` diventa `TIMESTAMP WITH TIME ZONE`."""
    if op.get_bind().dialect.name != 'postgresql':
        return
    for table in TABLES:
        op.execute(f'ALTER TABLE {table} ALTER COLUMN created_at TYPE TIMESTAMP WITH TIME ZONE USING created_at::timestamptz')


def downgrade() -> None:
    """Su PostgreSQL `created_at` torna `TIMESTAMP WITHOUT TIME ZONE` (ora locale della sessione, come prima)."""
    if op.get_bind().dialect.name != 'postgresql':
        return
    for table in TABLES:
        op.execute(f'ALTER TABLE {table} ALTER COLUMN created_at TYPE TIMESTAMP WITHOUT TIME ZONE USING created_at::timestamp')
