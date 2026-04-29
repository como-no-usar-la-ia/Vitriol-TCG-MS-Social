"""Rutas internas — solo para consumo del BFF, no expuestas via nginx."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from social_service.api.dependencies import FriendServiceDep
from social_service.api.schemas import AreFriendsOut

router = APIRouter(prefix="/internal", tags=["internal"])

QueryUUID = Annotated[UUID, Query()]


@router.get("/friends/check", response_model=AreFriendsOut)
async def check_friendship(
    friend_service: FriendServiceDep,
    user_a: QueryUUID,
    user_b: QueryUUID,
):
    """¿Son amigos user_a y user_b? Usado por BFF para orquestación."""
    are_friends = await friend_service.are_friends(user_a, user_b)
    return AreFriendsOut(are_friends=are_friends, user_a=user_a, user_b=user_b)
