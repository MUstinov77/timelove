from uuid import UUID

from fastapi import APIRouter, status
from backend.app.core.exceptions import NotFoundException
from backend.app.dependencies.auth import AuthUserDep
from backend.app.dependencies.permission import MemberPermissionDep, ModeratorPermissionDep
from backend.app.dependencies.service import VotingServiceDep
from backend.app.schema.voting import VotingCreateSchema, VotingResponseSchema, VoteResponseSchema, VotingOption, \
    VotingWithOptionsResponseSchema

router = APIRouter(
    prefix="/voting",
    tags=["voting"],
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
        _moderator_permission: ModeratorPermissionDep
):
    voting_create_data = voting_data.model_dump()
    voting_create_data["timeline_id"] = timeline_id
    voting_create_data["created_by_id"] = user_id
    voting = await voting_service.create_voting(voting_create_data)
    if not voting:
        raise NotFoundException
    return voting


@router.post(
    "/{voting_id}/close",
    response_model=VotingResponseSchema
)
async def close_voting(
        timeline_id: int,
        voting_id: UUID,
        voting_service: VotingServiceDep,
        _moderator_permission: ModeratorPermissionDep
):
    closed_voting = await voting_service.close_voting(timeline_id, voting_id)
    if not closed_voting:
        raise NotFoundException
    return closed_voting


@router.post(
    "/{voting_id}/vote/{voting_option_id}",
    response_model=VoteResponseSchema
)
async def create_user_vote(
        timeline_id: int,
        voting_id: UUID,
        voting_option_id: UUID,
        voting_service: VotingServiceDep,
        user_id: AuthUserDep,
        _member_permission: MemberPermissionDep
):
    user_vote = await voting_service.make_vote(timeline_id, voting_id, voting_option_id, user_id)
    if not user_vote:
        raise NotFoundException
    return user_vote


@router.get(
    "/{voting_id}",
    response_model=VotingWithOptionsResponseSchema
)
async def get_voting(
        timeline_id: int,
        voting_id: UUID,
        voting_service: VotingServiceDep,
        _member_permission: MemberPermissionDep
):
    voting = await voting_service.retrieve_voting(
        timeline_id,
        voting_id
    )
    if not voting:
        raise NotFoundException
    return voting

@router.delete("/{voting_id}")
async def delete_voting(
        timeline_id: int,
        voting_id: UUID,
        voting_service: VotingServiceDep,
        _moderator_permission: ModeratorPermissionDep
):
    deleted_voting = await voting_service.delete_voting(
        timeline_id,
        voting_id
    )
    if not deleted_voting:
        raise NotFoundException
    return {"message": "Voting deleted"}
