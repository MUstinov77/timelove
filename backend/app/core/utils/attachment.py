import uuid
from mimetypes import guess_type
from typing import BinaryIO

import anyio
import imagesize
from fastapi import UploadFile

from backend.app.core.configuration import settings
from backend.app.core.exceptions import (
    EmptyFileException,
    FileTooLargeException,
    UnsupportedMediaTypeException,
)

CHUNK_SIZE = 1024 * 1024 # 1 Mb
MAX_FILE_SIZE = 200 * 1024 * 1024 # 200 Mb
MAX_IMAGE_PIXELS = 64_000_000
ALLOWED_MIME_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "audio/mpeg": ".mp3",
}
IMAGE_SIGNATURES = {
    "image/jpeg": b"\xff\xd8",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/webp": b"RIFF",
}


def get_attachment_path(storage_key: str) -> anyio.Path:
    return anyio.Path(settings.ATTACHMENTS_DIRECTORY_PATH) / storage_key


def _read_image_dimensions(file: BinaryIO, mime_type: str) -> tuple[int, int]:
    try:
        file.seek(0)
        header = file.read(12)
        if not header.startswith(IMAGE_SIGNATURES[mime_type]) or (
            mime_type == "image/webp" and header[8:12] != b"WEBP"
        ):
            raise UnsupportedMediaTypeException

        file.seek(0)
        width, height = imagesize.get(file, exif_rotation=False)
    finally:
        file.seek(0)

    if min(width, height) <= 0:
        raise UnsupportedMediaTypeException
    if width * height > MAX_IMAGE_PIXELS:
        raise FileTooLargeException(f"Image exceeds the {MAX_IMAGE_PIXELS:,}-pixel limit")
    return width, height


async def prepare_attachment_create_data(file: UploadFile) -> tuple[dict, anyio.Path]:
    mime_type, _ = guess_type(file.filename)

    if mime_type is None or mime_type not in ALLOWED_MIME_TYPES:
        raise UnsupportedMediaTypeException

    if file.size is None or file.size == 0:
        raise EmptyFileException

    if file.size > MAX_FILE_SIZE:
        raise FileTooLargeException

    storage_key = f"{uuid.uuid7()}{ALLOWED_MIME_TYPES[mime_type]}"
    attachment_create_data = {
        "media_type": mime_type.split("/")[0],
        "mime_type": mime_type,
        "storage_key": storage_key,
        "file_size": file.size,
    }
    if mime_type in IMAGE_SIGNATURES:
        width, height = await anyio.to_thread.run_sync(_read_image_dimensions, file.file, mime_type)
        attachment_create_data.update(width=width, height=height)

    return attachment_create_data, get_attachment_path(storage_key)


async def write_attachment_chunked(file: UploadFile, file_path: anyio.Path) -> None:
    # async writing file to directory using thread by anyio lib
    try:
        async with await file_path.open("wb") as f:
            while chunk := await file.read(CHUNK_SIZE):
                await f.write(chunk)
    except BaseException:
        # also covers CancelledError when client drops the connection
        await file_path.unlink(missing_ok=True)
        raise
