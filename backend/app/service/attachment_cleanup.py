import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anyio
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core import datastore
from backend.app.core.utils.attachment import get_attachment_path
from backend.app.model import AttachmentCleanupJob

logger = logging.getLogger(__name__)

CLEANUP_BATCH_SIZE = 100
CLEANUP_INTERVAL_SECONDS = 5
CLEANUP_RETRY_DELAY = timedelta(minutes=1)


async def process_attachment_cleanup(session: AsyncSession) -> int:
    query = (
        select(AttachmentCleanupJob)
        .where(AttachmentCleanupJob.retry_after <= func.now())
        .order_by(AttachmentCleanupJob.retry_after, AttachmentCleanupJob.storage_key)
        .limit(CLEANUP_BATCH_SIZE)
        .with_for_update(skip_locked=True)
    )
    jobs = (await session.scalars(query)).all()

    for job in jobs:
        key = job.storage_key
        if key in {"", ".", ".."} or Path(key).name != key:
            logger.error("Dropping attachment cleanup job with invalid storage key %r", key)
            await session.delete(job)
            continue

        try:
            await get_attachment_path(key).unlink(missing_ok=True)
        except OSError:
            logger.exception("Could not remove attachment file %r", key)
            job.retry_after = datetime.now(UTC) + CLEANUP_RETRY_DELAY
        else:
            await session.delete(job)

    return len(jobs)


async def run_attachment_cleanup() -> None:
    session_factory = datastore.async_session_maker
    if session_factory is None:
        raise RuntimeError("Database not initialized")

    while True:
        try:
            async with session_factory.begin() as session:
                processed = await process_attachment_cleanup(session)
        except (SQLAlchemyError, OSError):
            logger.exception("Could not process attachment cleanup queue")
        else:
            if processed == CLEANUP_BATCH_SIZE:
                continue
        await anyio.sleep(CLEANUP_INTERVAL_SECONDS)
