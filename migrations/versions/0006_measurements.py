"""Physical measurements for workout onboarding and resting energy."""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = depends_on = None
depends_on = None


def upgrade():
    for name, kind in [('height_cm', sa.Integer()), ('age_years', sa.Integer()), ('calculation_sex', sa.String(12))]:
        op.add_column('fitness_users', sa.Column(name, kind, nullable=True))


def downgrade():
    for name in ('height_cm','age_years','calculation_sex'):
        op.drop_column('fitness_users', name)
