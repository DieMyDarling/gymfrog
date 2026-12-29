"""Indexed history, exact aggregate summaries and service heartbeats; additive rollback."""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('fitness_workouts', sa.Column('completed_sets', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('fitness_workouts', sa.Column('duration_seconds', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('fitness_workouts', sa.Column('volume_kg', sa.Numeric(18, 2), nullable=False, server_default='0'))
    op.execute("""UPDATE fitness_workouts SET
        completed_sets=(SELECT count(*) FROM json_array_elements(body->'steps') s WHERE s->>'actual' IS NOT NULL),
        duration_seconds=COALESCE((body->>'duration_seconds')::integer,0),
        volume_kg=COALESCE((body->>'volume_kg')::numeric,0)""")
    op.create_index('ix_fitness_history_page', 'fitness_workouts', ['user_id', 'status', 'started_at', 'id'])
    op.create_index('ix_fitness_logins_expiry', 'fitness_logins', ['expires_at'])
    op.create_table('fitness_service_state', sa.Column('name', sa.String(32), primary_key=True), sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))


def downgrade():
    raise RuntimeError('Roll back the image, preserving data and additive schema')
