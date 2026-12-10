"""ai call response

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-18 09:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('ai_call', schema=None) as batch_op:
        batch_op.add_column(sa.Column('response', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('reused_from', sa.String(length=36), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('ai_call', schema=None) as batch_op:
        batch_op.drop_column('reused_from')
        batch_op.drop_column('response')
