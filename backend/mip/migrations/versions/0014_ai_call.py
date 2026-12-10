"""ai call

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-17 09:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'ai_call',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('project_id', sa.String(length=36), nullable=False),
        sa.Column('analysis_run_id', sa.String(length=36), nullable=True),
        sa.Column('source_feature_id', sa.String(length=36), nullable=True),
        sa.Column('provider', sa.String(length=16), nullable=False),
        sa.Column('model', sa.String(length=80), nullable=True),
        sa.Column('prompt_version', sa.String(length=40), nullable=True),
        sa.Column('prompt_sha256', sa.String(length=64), nullable=False),
        sa.Column('prompt_chars', sa.Integer(), nullable=False),
        sa.Column('prompt', sa.Text(), nullable=True),
        sa.Column('files', sa.JSON(), nullable=False),
        sa.Column('candidates', sa.JSON(), nullable=False),
        sa.Column('input_tokens', sa.Integer(), nullable=False),
        sa.Column('output_tokens', sa.Integer(), nullable=False),
        sa.Column('cost_usd', sa.Float(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(['project_id'], ['project.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('ai_call', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_ai_call_analysis_run_id'), ['analysis_run_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_ai_call_project_id'), ['project_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('ai_call', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_ai_call_project_id'))
        batch_op.drop_index(batch_op.f('ix_ai_call_analysis_run_id'))
    op.drop_table('ai_call')
