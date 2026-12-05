import importlib
import os
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from backend.app.core.configuration import settings
from backend.app.model import Attachment, AttachmentCleanupJob, Base, Event, Timeline
from backend.app.service.attachment_cleanup import process_attachment_cleanup

migration = importlib.import_module("migrations.versions.3ffa92b00b6f_queue_attachment_file_cleanup")


@unittest.skipUnless(
    os.environ.get("TIMELOVE_TEST_POSTGRES") == "1",
    "Set TIMELOVE_TEST_POSTGRES=1 to run PostgreSQL cleanup checks",
)
class AttachmentCleanupTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.schema = f"test_attachment_cleanup_{uuid4().hex}"
        self.engine = create_async_engine(
            settings.DB_URI, connect_args={"server_settings": {"search_path": self.schema}},
        )
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:
            await connection.execute(CreateSchema(self.schema))
            await connection.run_sync(self.create_tables)
        self.addAsyncCleanup(self.drop_schema)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

        directory = self.enterContext(TemporaryDirectory())
        self.storage = Path(directory)
        self.enterContext(patch.object(settings, "ATTACHMENTS_DIRECTORY_PATH", directory))

    @staticmethod
    def create_tables(connection):
        Base.metadata.create_all(
            connection, tables=[Timeline.__table__, Event.__table__, Attachment.__table__],
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

    async def drop_schema(self):
        async with self.engine.begin() as connection:
            await connection.execute(DropSchema(self.schema, cascade=True))

    async def create_attachment(self, attachment_id: int, thumbnail: bool = False):
        key = f"original-{attachment_id}.png"
        thumbnail_key = f"thumbnail-{attachment_id}.png" if thumbnail else None
        async with self.sessions.begin() as session:
            session.add(Timeline(id=attachment_id, title="Timeline"))
            session.add(Event(
                id=attachment_id, timeline_id=attachment_id, title="Event", event_date=date(2026, 1, 1),
            ))
            session.add(Attachment(
                id=attachment_id, event_id=attachment_id, storage_key=key,
                thumbnail_key=thumbnail_key, media_type="image", mime_type="image/png", file_size=1,
            ))
        keys = [key]
        if thumbnail_key is not None:
            keys.append(thumbnail_key)
        for file_key in keys:
            (self.storage / file_key).write_bytes(b"x")
        return keys

    async def process_queue(self):
        async with self.sessions.begin() as session:
            return await process_attachment_cleanup(session)

    async def test_cleans_files_after_attachment_event_and_timeline_deletes(self):
        keys = []
        for attachment_id, model in enumerate((Attachment, Event, Timeline), start=1):
            keys.extend(await self.create_attachment(attachment_id, thumbnail=True))
            async with self.sessions.begin() as session:
                await session.execute(delete(model).where(model.id == attachment_id))

        self.assertCountEqual([path.name for path in self.storage.iterdir()], keys)
        self.assertEqual(await self.process_queue(), len(keys))
        self.assertEqual(list(self.storage.iterdir()), [])
        self.assertEqual(await self.process_queue(), 0)
        async with self.sessions() as session:
            self.assertEqual((await session.scalars(select(Attachment))).all(), [])

    async def test_rollback_keeps_the_file_and_discards_the_job(self):
        key, = await self.create_attachment(1)
        async with self.sessions() as session:
            await session.execute(delete(Timeline).where(Timeline.id == 1))
            self.assertIsNotNone(await session.get(AttachmentCleanupJob, key))
            self.assertEqual(await self.process_queue(), 0)
            await session.rollback()

        self.assertEqual(await self.process_queue(), 0)
        self.assertTrue((self.storage / key).is_file())
        async with self.sessions() as session:
            self.assertIsNotNone(await session.get(Attachment, 1))

    async def test_retries_failed_file_removal(self):
        key, = await self.create_attachment(1)
        path = self.storage / key
        path.unlink()
        path.mkdir()
        async with self.sessions.begin() as session:
            await session.execute(delete(Event).where(Event.id == 1))

        with self.assertLogs("backend.app.service.attachment_cleanup", level="ERROR"):
            self.assertEqual(await self.process_queue(), 1)
        self.assertEqual(await self.process_queue(), 0)
        path.rmdir()
        path.write_bytes(b"x")

        async with self.sessions.begin() as session:
            job = await session.get(AttachmentCleanupJob, key)
            self.assertIsNotNone(job)
            job.retry_after = datetime.now(UTC)

        self.assertEqual(await self.process_queue(), 1)
        self.assertFalse(path.exists())
        self.assertEqual(await self.process_queue(), 0)
