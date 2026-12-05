import unittest
from io import BytesIO
from struct import pack
from unittest.mock import patch
from zlib import compress, crc32

from fastapi import UploadFile

from backend.app.core.exceptions import (
    FileTooLargeException,
    UnsupportedMediaTypeException,
)
from backend.app.core.utils import attachment


def make_png(width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))

    header = pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    pixels = bytes((width + 1) * height)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", compress(pixels))
        + chunk(b"IEND", b"")
    )


class AttachmentImageSizeTests(unittest.IsolatedAsyncioTestCase):
    async def test_accepts_image_at_limit_and_rewinds_file(self):
        image = make_png(3, 2)
        with (
            BytesIO(image) as data,
            patch.object(attachment, "MAX_IMAGE_PIXELS", 6),
        ):
            file = UploadFile(data, filename="sample.png", size=len(image))
            metadata, _ = await attachment.prepare_attachment_create_data(file)
            self.assertEqual((metadata["width"], metadata["height"]), (3, 2))
            self.assertEqual(metadata["file_size"], len(image))
            self.assertEqual(await file.read(), image)

    async def test_rejects_image_above_pixel_limit(self):
        image = make_png(3, 3)
        with (
            BytesIO(image) as data,
            patch.object(attachment, "MAX_IMAGE_PIXELS", 6),
        ):
            file = UploadFile(data, filename="sample.png", size=len(image))
            with self.assertRaises(FileTooLargeException) as raised:
                await attachment.prepare_attachment_create_data(file)

        self.assertEqual(raised.exception.status_code, 413)

    async def test_rejects_image_with_unreadable_dimensions(self):
        image = b"\x89PNG\r\n\x1a\n"
        with BytesIO(image) as data:
            file = UploadFile(data, filename="sample.png", size=len(image))
            with self.assertRaises(UnsupportedMediaTypeException):
                await attachment.prepare_attachment_create_data(file)
