import unittest
from tempfile import SpooledTemporaryFile
from unittest.mock import patch

from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from backend.app.api.v1 import attachment
from backend.app.app_factory import create_app
from backend.app.dependencies.auth import authenticate_user


class AttachmentUploadLimitTests(unittest.IsolatedAsyncioTestCase):
    url = "/timeline/1/event/1/attachment/"
    file_data = b"sample attachment"

    async def asyncSetUp(self):
        self.client = self.make_client(create_app())
        request = self.client.build_request(
            "POST",
            self.url,
            files={"file": ("sample.png", self.file_data, "image/png")},
        )
        self.content_type = request.headers["Content-Type"]
        self.body = await request.aread()

    def make_client(self, app: FastAPI) -> AsyncClient:
        client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
        self.addAsyncCleanup(client.aclose)
        return client

    def client_with_limit(self, limit: int) -> AsyncClient:
        app = FastAPI(dependencies=[Depends(authenticate_user)])
        app.post(self.url, max_body_size=limit)(attachment.create_attachment)
        return self.make_client(app)

    async def test_declared_over_limit_rejects_before_reading_body(self):
        consumed = []

        async def chunks():
            consumed.append(True)
            yield self.body

        response = await self.client.post(
            self.url,
            headers={
                "Content-Length": str(attachment.MAX_MULTIPART_BODY_SIZE + 1),
                "Content-Type": self.content_type,
            },
            content=chunks(),
        )

        self.assertEqual(response.status_code, 413)
        self.assertEqual(consumed, [])

    async def test_stream_over_limit_stops_reading_and_closes_temporary_file(self):
        client = self.client_with_limit(len(self.body) - 1)
        split_at = self.body.index(self.file_data) + 1
        consumed = []

        async def chunks():
            for chunk in (self.body[:split_at], self.body[split_at:], b""):
                consumed.append(chunk)
                yield chunk

        with (
            SpooledTemporaryFile() as temporary_file,
            patch("starlette.formparsers.SpooledTemporaryFile", return_value=temporary_file) as spool,
        ):
            response = await client.post(
                self.url,
                headers={"Content-Type": self.content_type},
                content=chunks(),
            )
            spool.assert_called_once()
            self.assertTrue(temporary_file.closed)

        self.assertEqual(response.status_code, 413)
        self.assertEqual(len(consumed), 2)

    async def test_body_at_limit_continues_to_authentication(self):
        client = self.client_with_limit(len(self.body))
        response = await client.post(
            self.url,
            headers={"Content-Type": self.content_type},
            content=self.body,
        )

        self.assertEqual(response.status_code, 401)
