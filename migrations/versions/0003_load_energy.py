"""Dated body mass, personal effort context and nullable calorie summaries.

No backfill: past body mass and effort cannot be inferred from today's profile.
All columns are additive, allowing the previous image to continue operating.
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('fitness_users', sa.Column('age_band', sa.String(24), nullable=False, server_default='unknown'))
    op.add_column('fitness_users', sa.Column('plank_reference_seconds', sa.Integer(), nullable=True))
    op.create_table('fitness_body_mass',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('fitness_users.id'), nullable=False),
        sa.Column('kg', sa.Numeric(6, 2), nullable=False),
        sa.Column('measured_on', sa.Date(), nullable=False),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('kg >= 20 AND kg <= 400', name='ck_fitness_body_mass_range'))
    op.create_index('ix_fitness_body_mass_user_id', 'fitness_body_mass', ['user_id', 'measured_on', 'recorded_at'])
    op.add_column('fitness_workouts', sa.Column('active_kcal', sa.Numeric(12, 2), nullable=True))
    op.add_column('fitness_workouts', sa.Column('gross_kcal', sa.Numeric(12, 2), nullable=True))


def downgrade():
    raise RuntimeError('Roll back the image, preserving data and additive schema')
