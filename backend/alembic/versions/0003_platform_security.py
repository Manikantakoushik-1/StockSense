"""Users, revocable sessions, dataset ownership and durable forecast jobs.
Existing datasets remain unassigned until the operator explicitly claims them.
"""
from alembic import op
import sqlalchemy as sa
revision = '0003_platform_security'
down_revision = '0002_inventory_foundation'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('users', sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('username', sa.String(80), nullable=False, unique=True),
        sa.Column('password_hash', sa.Text(), nullable=False), sa.Column('role', sa.String(16), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_table('auth_sessions', sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_auth_sessions_user_id', 'auth_sessions', ['user_id'])
    op.create_index('ix_auth_sessions_expires_at', 'auth_sessions', ['expires_at'])
    op.add_column('datasets', sa.Column('owner_id', sa.String(36), nullable=True))
    op.create_foreign_key('fk_datasets_owner', 'datasets', 'users', ['owner_id'], ['id'], ondelete='RESTRICT')
    op.drop_constraint('uq_datasets_content_sha256', 'datasets', type_='unique')
    op.create_unique_constraint('uq_datasets_owner_sha256', 'datasets', ['owner_id', 'content_sha256'])
    op.create_index('ix_datasets_owner_id', 'datasets', ['owner_id'])
    op.create_table('forecast_jobs', sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('dataset_id', sa.String(36), sa.ForeignKey('datasets.id', ondelete='CASCADE'), nullable=False),
        sa.Column('product', sa.String(255), nullable=False), sa.Column('horizon_days', sa.Integer(), nullable=False),
        sa.Column('state', sa.String(16), nullable=False), sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('lease_id', sa.String(36)), sa.Column('lease_until', sa.DateTime(timezone=True)),
        sa.Column('result', sa.JSON()), sa.Column('error', sa.Text()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True)))
    op.create_index('ix_forecast_jobs_owner_id', 'forecast_jobs', ['owner_id'])
    op.create_index('ix_forecast_jobs_dataset_id', 'forecast_jobs', ['dataset_id'])
    op.create_index('ix_forecast_jobs_state_created', 'forecast_jobs', ['state', 'created_at'])

def downgrade():
    # Ownership cannot safely be discarded after users create private data.
    raise RuntimeError('Module 7 downgrade is intentionally blocked. Restore the pre-upgrade backup instead.')
