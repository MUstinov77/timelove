from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class AttachmentCleanupJob(Base):
    __tablename__ = "attachment_file_cleanup"

    storage_key: Mapped[str] = mapped_column(String(512), primary_key=True)
    retry_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
