"""save research runs, progress and the last usable map per query."""

import sqlalchemy as sa
from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.create_table(
        "jobs",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("query", sa.Text, nullable=False),
        sa.Column("force_refresh", sa.Boolean, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("error", sa.Text),
        sa.Column("result", sa.Text),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
    )
    op.create_index("active_query", "jobs", ["query"], unique=True,
                    sqlite_where=sa.text("status IN ('queued','running')"))
    op.create_table(
        "job_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_id", sa.Text, sa.ForeignKey("jobs.id"), nullable=False, index=True),
        sa.Column("stage", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("papers", sa.Integer),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
    )
    op.add_column("landscapes", sa.Column("query", sa.Text))
    op.add_column("landscapes", sa.Column("job_id", sa.Text))
    op.create_index("saved_query", "landscapes", ["query"], unique=True)


def downgrade():
    op.drop_index("saved_query", table_name="landscapes")
    op.drop_column("landscapes", "job_id")
    op.drop_column("landscapes", "query")
    op.drop_table("job_events")
    op.drop_table("jobs")
