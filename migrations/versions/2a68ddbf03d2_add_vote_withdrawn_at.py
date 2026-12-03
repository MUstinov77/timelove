"""Track withdrawn votes."""

import sqlalchemy as sa
from alembic import op

revision = "2a68ddbf03d2"
down_revision = "c27ef43a9d10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("votes", sa.Column("withdrawn_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM votes WHERE withdrawn_at IS NOT NULL"))
    op.drop_column("votes", "withdrawn_at")
