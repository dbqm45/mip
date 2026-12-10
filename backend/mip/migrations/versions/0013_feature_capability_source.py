"""feature capability source

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-16 09:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('feature', schema=None) as batch_op:
        batch_op.add_column(sa.Column('capability_source', sa.String(length=12), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('feature', schema=None) as batch_op:
        batch_op.drop_column('capability_source')
