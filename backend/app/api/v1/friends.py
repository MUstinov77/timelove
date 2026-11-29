from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from backend.app.core.exceptions import NotFoundException
from backend.app.dependencies.auth import AuthUserDep
from backend.app.dependencies.service import (
    FriendRequestServiceDep,
    FriendsServiceDep,
    UserServiceDep,
)
from backend.app.schema.friend import FriendSummary

router = APIRouter(
    prefix="/friends",
    tags=["friends"],
)

@router.get(
    "/",
    response_model=list[FriendSummary]
)
async def get_my_friends(
        friend_service: FriendsServiceDep,
        user_id: AuthUserDep,
):
    friends = await friend_service.retrieve_user_friends(user_id)
    return friends

@router.post(
    "/{receiver_id}",
    status_code=status.HTTP_201_CREATED
)
async def send_friend_request(
        receiver_id: UUID,
        friend_request_service: FriendRequestServiceDep,
        friend_service: FriendsServiceDep,
        user_service: UserServiceDep,
        user_id: AuthUserDep
):
    friend_request = await friend_request_service.send_friend_request(user_id, receiver_id, friend_service, user_service)
    if not friend_request:
        raise HTTPException(
            400,
            "Fail to send friend request"
        )
    return {"message": "Friend request created"}


@router.delete(
    "/{friend_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
async def delete_from_friends(
        friend_id: UUID,
        friend_service: FriendsServiceDep,
        user_id: AuthUserDep,
):
    deleted_friendship = await friend_service.delete_friend(user_id, friend_id)
    if not deleted_friendship:
        raise NotFoundException
    return {"message": "friend deleted"}

@router.post("/{request_id}/accept")
async def accept_friendship_request(
        request_id: UUID,
        friend_request_service: FriendRequestServiceDep,
        friend_service: FriendsServiceDep,
        user_id: AuthUserDep
):
    friendship = await friend_request_service.accept_request(
        request_id=request_id,
        receiver_id=user_id,
        friend_service=friend_service,
    )
    if friendship is None:
        raise NotFoundException()
    return {"message": "User added to friends"}



@router.post("/{request_id}/reject")
async def discard_friendship_request(
        request_id: UUID,
        friend_request_service: FriendRequestServiceDep,
        user_id: AuthUserDep
):
    deleted_friend_request = await friend_request_service.reject_request(request_id, user_id)
    if not deleted_friend_request:
        raise NotFoundException()
    return {"message": "Request rejected"}
