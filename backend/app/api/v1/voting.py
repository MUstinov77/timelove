from uuid import UUID

from fastapi import APIRouter, status
from backend.app.core.exceptions import NotFoundException
from backend.app.dependencies.auth import AuthUserDep
from backend.app.dependencies.permission import MemberPermissionDep
from backend.app.dependencies.service import VotingServiceDep
from backend.app.schema.voting import VotingCreateSchema, VotingResponseSchema

router = APIRouter(
    prefix="/voting",
)

@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    response_model=VotingResponseSchema,
)
async def create_voting(
        timeline_id: int,
        voting_data: VotingCreateSchema,
        voting_service: VotingServiceDep,
        user_id: AuthUserDep,
        _member_permission: MemberPermissionDep
):
    voting_create_data = voting_data.model_dump()
    voting_create_data["timeline_id"] = timeline_id
    voting_create_data["created_by_id"] = user_id
    voting = await voting_service.create_voting(voting_create_data)
    if not voting:
        raise NotFoundException
    return voting


@router.post("/{voting_id}/close")
async def close_voting(
        voting_id: UUID,
        voting_service: VotingServiceDep,
):
    pass


@router.post("/{voting_id}/vote")
async def create_user_vote(
        voting_id: UUID,
        voting_service: VotingServiceDep
):
    pass


@router.get("/{voting_id}")
async def get_voting(
        voting_id: UUID,
        voting_service: VotingServiceDep
):
    pass

@router.delete("/{voting_id}")
async def delete_voting(
        voting_id: UUID,
        voting_service: VotingServiceDep,
):
    pass
