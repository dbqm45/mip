"""capability alias

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-11 09:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'capability_alias',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('project_id', sa.String(length=36), nullable=False),
        sa.Column('capability_id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(['capability_id'], ['business_capability.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['project_id'], ['project.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'name', name='uq_capability_alias_project_name'),
    )
    with op.batch_alter_table('capability_alias', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_capability_alias_capability_id'), ['capability_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_capability_alias_project_id'), ['project_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('capability_alias', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_capability_alias_project_id'))
        batch_op.drop_index(batch_op.f('ix_capability_alias_capability_id'))
    op.drop_table('capability_alias')
