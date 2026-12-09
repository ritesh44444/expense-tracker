"""add budgets table

Revision ID: d4b2e9f1a810
Revises: c68f1a73d0c2
Create Date: 2026-12-09 22:20:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = 'd4b2e9f1a810'
down_revision: Union[str, Sequence[str], None] = 'c68f1a73d0c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'budgets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('category', sa.String(length=50), nullable=False),
        sa.Column('month', sa.String(length=7), nullable=False),
        sa.Column('limit_amount', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'],
            ['users.id'],
            name=op.f('fk_budgets_user_id_users'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_budgets')),
        sa.UniqueConstraint(
            'user_id',
            'category',
            'month',
            name='uq_budgets_user_category_month',
        ),
    )
    op.create_index(
        'ix_budgets_user_id_month',
        'budgets',
        ['user_id', 'month'],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_budgets_user_id_month', table_name='budgets')
    op.drop_table('budgets')
