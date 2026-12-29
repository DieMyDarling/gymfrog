"""Store the language used by both GymFrog interfaces."""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = depends_on = None


def upgrade():
    op.add_column('fitness_users', sa.Column('language', sa.String(2), nullable=False, server_default='ru'))


def downgrade():
    op.drop_column('fitness_users', 'language')
