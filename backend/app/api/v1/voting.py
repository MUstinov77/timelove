from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from backend.app.core.exceptions import NotFoundException
from backend.app.dependencies.auth import AuthUserDep
from backend.app.dependencies.permission import (
    MemberPermissionDep,
    ModeratorPermissionDep,
)
from backend.app.dependencies.service import VotingServiceDep
from backend.app.schema.voting import (
    VoteResponseSchema,
    VoteUpdateSchema,
    VotingCreateSchema,
    VotingDetailsResponseSchema,
    VotingResponseSchema,
    VotingResultsResponseSchema,
    VotingStatus,
    VotingUpdateSchema,
    VotingWithOptionsResponseSchema,
)

router = APIRouter(
    prefix="/voting",
    tags=["voting"],
)


@router.get("/", response_model=list[VotingResponseSchema])
async def list_votings(
    timeline_id: int,
    voting_service: VotingServiceDep,
    _member_permission: MemberPermissionDep,
    voting_status: Annotated[VotingStatus | None, Query(alias="status")] = None,
):
    return await voting_service.list_votings(timeline_id, voting_status)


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
    response_model=VotingDetailsResponseSchema,
)
async def get_voting(
    timeline_id: int,
    voting_id: UUID,
    voting_service: VotingServiceDep,
    user_id: AuthUserDep,
    _member_permission: MemberPermissionDep,
):
    voting = await voting_service.retrieve_voting(timeline_id, voting_id)
    if voting is None:
        raise NotFoundException
    response = VotingDetailsResponseSchema.model_validate(voting, from_attributes=True)
    response.my_option_id = await voting_service.retrieve_user_option(voting_id, user_id)
    return response


@router.get("/{voting_id}/results", response_model=VotingResultsResponseSchema)
async def get_voting_results(
    timeline_id: int,
    voting_id: UUID,
    voting_service: VotingServiceDep,
    _member_permission: MemberPermissionDep,
):
    options = await voting_service.retrieve_results(timeline_id, voting_id)
    if options is None:
        raise NotFoundException
    return {
        "voting_id": voting_id,
        "total_votes": sum(option["votes_count"] for option in options),
        "options": options,
    }


@router.patch("/{voting_id}", response_model=VotingWithOptionsResponseSchema)
async def update_voting(
    timeline_id: int,
    voting_id: UUID,
    voting_data: VotingUpdateSchema,
    voting_service: VotingServiceDep,
    _moderator_permission: ModeratorPermissionDep,
):
    voting = await voting_service.update_voting(timeline_id, voting_id, voting_data)
    if voting is None:
        raise NotFoundException
    return voting


@router.put("/{voting_id}/my-vote", response_model=VoteResponseSchema)
async def change_user_vote(
    timeline_id: int,
    voting_id: UUID,
    vote_data: VoteUpdateSchema,
    voting_service: VotingServiceDep,
    user_id: AuthUserDep,
    _member_permission: MemberPermissionDep,
):
    user_vote = await voting_service.change_vote(timeline_id, voting_id, vote_data.option_id, user_id)
    if user_vote is None:
        raise NotFoundException
    return user_vote


@router.delete("/{voting_id}/my-vote", status_code=status.HTTP_204_NO_CONTENT)
async def withdraw_user_vote(
    timeline_id: int,
    voting_id: UUID,
    voting_service: VotingServiceDep,
    user_id: AuthUserDep,
    _member_permission: MemberPermissionDep,
) -> Response:
    if not await voting_service.withdraw_vote(timeline_id, voting_id, user_id):
        raise NotFoundException
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
