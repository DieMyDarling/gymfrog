"""Fitness aggregate storage, ownership and idempotency."""
from alembic import op
import sqlalchemy as sa

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('fitness_users', sa.Column('id', sa.BigInteger(), primary_key=True), sa.Column('name', sa.String(128), nullable=False), sa.Column('timezone', sa.String(64), nullable=False), sa.Column('rest_seconds', sa.Integer(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('fitness_logins', sa.Column('token_hash', sa.String(64), primary_key=True), sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('fitness_users.id'), nullable=False), sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('fitness_programs', sa.Column('id', sa.String(36), primary_key=True), sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('fitness_users.id'), nullable=False), sa.Column('version', sa.Integer(), nullable=False), sa.Column('body', sa.JSON(), nullable=False), sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('fitness_workouts', sa.Column('id', sa.String(36), primary_key=True), sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('fitness_users.id'), nullable=False), sa.Column('version', sa.Integer(), nullable=False), sa.Column('status', sa.String(16), nullable=False), sa.Column('body', sa.JSON(), nullable=False), sa.Column('started_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('fitness_operations', sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('fitness_users.id'), primary_key=True), sa.Column('id', sa.String(36), primary_key=True), sa.Column('fingerprint', sa.String(64), nullable=False), sa.Column('response', sa.JSON(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('fitness_inbox', sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=False), sa.Column('payload', sa.JSON(), nullable=False), sa.Column('processed', sa.Integer(), nullable=False))
    op.create_table('fitness_outbox', sa.Column('id', sa.BigInteger(), sa.ForeignKey('fitness_inbox.id'), primary_key=True, autoincrement=False), sa.Column('payload', sa.JSON(), nullable=False), sa.Column('state', sa.String(16), nullable=False), sa.Column('attempts', sa.Integer(), nullable=False), sa.Column('due_at', sa.DateTime(timezone=True), nullable=False), sa.Column('error_code', sa.String(64)))
    for table in ['fitness_logins', 'fitness_programs', 'fitness_workouts']:
        op.create_index('ix_' + table + '_user_id', table, ['user_id'])
    op.create_index('ix_fitness_workouts_status', 'fitness_workouts', ['status'])
    op.create_index('ix_fitness_outbox_state', 'fitness_outbox', ['state'])
    op.create_index('one_active_workout', 'fitness_workouts', ['user_id'], unique=True, postgresql_where=sa.text("status IN ('active','paused')"), sqlite_where=sa.text("status IN ('active','paused')"))


def downgrade():
    raise RuntimeError('Destructive downgrade is disabled; roll back the application with data preserved')
