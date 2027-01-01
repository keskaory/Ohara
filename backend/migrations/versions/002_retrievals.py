"""cache retrieved abstracts for ranking."""

import sqlalchemy as sa
from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.create_table(
        "retrievals",
        sa.Column("query", sa.Text, primary_key=True),
        sa.Column("result", sa.Text, nullable=False),
        sa.Column("fetched_at", sa.Integer, nullable=False),
    )


def downgrade():
    op.drop_table("retrievals")
