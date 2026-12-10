"""feature usage

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-14 09:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'feature_usage',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('project_id', sa.String(length=36), nullable=False),
        sa.Column('feature_id', sa.String(length=36), nullable=False),
        sa.Column('actions', sa.Integer(), nullable=False),
        sa.Column('window_days', sa.Integer(), nullable=False),
        sa.Column('last_seen', sa.Date(), nullable=True),
        sa.Column('certainty', sa.String(length=12), nullable=False),
        sa.Column('source_note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(['feature_id'], ['feature.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['project_id'], ['project.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('feature_usage', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_feature_usage_feature_id'), ['feature_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_feature_usage_project_id'), ['project_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('feature_usage', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_feature_usage_project_id'))
        batch_op.drop_index(batch_op.f('ix_feature_usage_feature_id'))
    op.drop_table('feature_usage')
