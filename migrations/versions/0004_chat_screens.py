"""Durable Telegram screen, pending input and delivery revision."""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('fitness_chat_screens',
        sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('fitness_users.id'), primary_key=True),
        sa.Column('route', sa.JSON(), nullable=False),
        sa.Column('card', sa.JSON(), nullable=False),
        sa.Column('revision', sa.BigInteger(), nullable=False),
        sa.Column('delivered', sa.BigInteger(), nullable=False),
        sa.Column('message_id', sa.BigInteger()),
        sa.Column('media', sa.Text()),
        sa.Column('due_at', sa.DateTime(timezone=True)))
    op.create_index('ix_fitness_chat_screens_due_at', 'fitness_chat_screens', ['due_at'])


def downgrade():
    raise RuntimeError('Roll back the application image and retain chat screens')
