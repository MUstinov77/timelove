from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.exceptions import HTTPException
from fastapi.responses import FileResponse

from backend.app.core.enum.permission import MemberPermission
from backend.app.core.exceptions import NotFoundException
from backend.app.core.utils.attachment import MAX_FILE_SIZE, get_attachment_path
from backend.app.dependencies.permission import (
    MemberPermissionDep,
    ModeratorPermissionDep,
)
from backend.app.dependencies.service import AttachmentServiceDep
from backend.app.model import Event
from backend.app.schema.attachment import (
    AttachmentCreateSchema,
    AttachmentResponseSchema,
)
from backend.app.shortcuts.event import retrieve_event

MAX_MULTIPART_BODY_SIZE = MAX_FILE_SIZE + 2 * 1024 * 1024

router = APIRouter(
    prefix="/attachment",
    tags=["attachment"],
)

@router.get(
    "/",
    response_model=list[AttachmentResponseSchema]
)
async def get_attachments(
        timeline_id: int,
        event_id: int,
        attachment_service: AttachmentServiceDep,
        _member_permission: MemberPermissionDep
):
    attachments = await attachment_service.retrieve_event_attachments(timeline_id, event_id)
    return attachments

@router.post(
    "/",
    max_body_size=MAX_MULTIPART_BODY_SIZE,
    response_model=AttachmentResponseSchema,
    responses={413: {"description": "Attachment, multipart body, or image pixel count exceeds the limit"}},
)
async def create_attachment(
        attachment_service: AttachmentServiceDep,
        file: Annotated[UploadFile, File()],
        data: Annotated[AttachmentCreateSchema, Depends(AttachmentCreateSchema.as_form)],
        event: Annotated[Event, Depends(retrieve_event(MemberPermission.MODERATOR))]
):

    create_data = data.model_dump()

    create_data["event_id"] = event.id

    attachment = await attachment_service.create_attachment(file, create_data)
    if not attachment:
        raise NotFoundException
    return attachment


@router.get(
    "/{attachment_id}",
    response_model=AttachmentResponseSchema,
)
async def get_attachment(
        timeline_id: int,
        event_id: int,
        attachment_id: int,
        attachment_service: AttachmentServiceDep,
        _member_permission: MemberPermissionDep
):
    attachment = await attachment_service.retrieve_attachment(timeline_id, event_id, attachment_id)
    if not attachment:
        raise NotFoundException
    return attachment


@router.patch(
    "/{attachment_id}",
    response_model=AttachmentResponseSchema,
)
async def update_attachment(
        timeline_id: int,
        event_id: int,
        attachment_id: int,
        update_data: AttachmentCreateSchema,
        attachment_service: AttachmentServiceDep,
        _moder_permission: ModeratorPermissionDep
):
    attachment = await attachment_service.update_attachment(
        timeline_id,
        event_id,
        attachment_id,
        update_data.model_dump(exclude_unset=True)
    )
    if not attachment:
        raise NotFoundException
    return attachment


@router.delete(
    "/{attachment_id}",
    status_code=204,
)
async def delete_attachment(
        timeline_id: int,
        event_id: int,
        attachment_id: int,
        attachment_service: AttachmentServiceDep,
        _moder_permission: ModeratorPermissionDep
):
    attachment = await attachment_service.delete_attachment(timeline_id, event_id, attachment_id)
    if not attachment:
        raise NotFoundException
    return attachment


@router.get(
    "/{attachment_id}/file",
)
async def get_attachment_file(
        timeline_id: int,
        event_id: int,
        attachment_id: int,
        attachment_service: AttachmentServiceDep,
        _member_permission: MemberPermissionDep
):
    attachment = await attachment_service.retrieve_attachment(
        timeline_id,
        event_id,
        attachment_id,
    )
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")
    return FileResponse(
        get_attachment_path(attachment.storage_key),
        media_type=attachment.mime_type,
    )
