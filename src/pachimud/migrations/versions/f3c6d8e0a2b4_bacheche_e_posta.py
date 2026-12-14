"""bacheche e posta: tabelle board_message e mail_message

Revision ID: f3c6d8e0a2b4
Revises: e2b5c7d9f1a3
Create Date: 2026-11-18 16:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'f3c6d8e0a2b4'
down_revision: Union[str, Sequence[str], None] = 'e2b5c7d9f1a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crea le tabelle dei messaggi delle bacheche e della posta."""
    op.create_table(
        'board_message',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('board_id', sa.String(), nullable=False),
        sa.Column('author', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_board_message_board_id', 'board_message', ['board_id'])
    op.create_table(
        'mail_message',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('recipient', sa.String(), nullable=False),
        sa.Column('sender', sa.String(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_mail_message_recipient', 'mail_message', ['recipient'])


def downgrade() -> None:
    """Toglie le tabelle."""
    op.drop_index('ix_mail_message_recipient', table_name='mail_message')
    op.drop_table('mail_message')
    op.drop_index('ix_board_message_board_id', table_name='board_message')
    op.drop_table('board_message')
