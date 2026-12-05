"""Queue files for cleanup when attachment rows are deleted."""

import sqlalchemy as sa
from alembic import op

revision = "3ffa92b00b6f"
down_revision = "2a68ddbf03d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "attachment_file_cleanup",
        sa.Column("storage_key", sa.String(512), primary_key=True),
        sa.Column("retry_after", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_attachment_file_cleanup_retry_after",
        "attachment_file_cleanup",
        ["retry_after"],
    )
    op.execute("""
        CREATE FUNCTION enqueue_attachment_file_cleanup()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            INSERT INTO attachment_file_cleanup (storage_key)
            SELECT file_key
            FROM (VALUES (OLD.storage_key), (OLD.thumbnail_key)) AS files(file_key)
            WHERE file_key IS NOT NULL
            ON CONFLICT (storage_key) DO NOTHING;
            RETURN NULL;
        END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER enqueue_attachment_file_cleanup
        AFTER DELETE ON attachments
        FOR EACH ROW
        EXECUTE FUNCTION enqueue_attachment_file_cleanup();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER enqueue_attachment_file_cleanup ON attachments")
    op.execute("DROP FUNCTION enqueue_attachment_file_cleanup()")
    op.drop_table("attachment_file_cleanup")
