"""Rutas de lista de amigos, bloqueo y perfiles."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from social_service.api.dependencies import CurrentUserId, DbSession, FriendServiceDep
from social_service.api.schemas import FriendProfileOut, FriendshipOut
from social_service.db.models import UserProfileCache

router = APIRouter(prefix="/friends", tags=["friends"])


@router.get("", response_model=list[FriendshipOut])
async def list_friends(
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
):
    """Lista de amistades aceptadas."""
    rows = await friend_service.get_friends(user_id)
    return [FriendshipOut.model_validate(r) for r in rows]


@router.delete("/{friend_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_friend(
    friend_id: UUID,
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
):
    """Eliminar amistad."""
    await friend_service.remove_friend(user_id, friend_id)


@router.post("/{target_id}/block", response_model=FriendshipOut)
async def block_user(
    target_id: UUID,
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
):
    """Bloquear usuario."""
    friendship = await friend_service.block_user(user_id, target_id)
    return FriendshipOut.model_validate(friendship)


@router.delete("/{target_id}/block", status_code=status.HTTP_204_NO_CONTENT)
async def unblock_user(
    target_id: UUID,
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
):
    """Desbloquear usuario."""
    await friend_service.unblock_user(user_id, target_id)


@router.get("/{friend_id}/profile", response_model=FriendProfileOut)
async def get_friend_profile(
    friend_id: UUID,
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
    session: DbSession,
):
    """Perfil público de un amigo (desde caché local)."""
    if not await friend_service.are_friends(user_id, friend_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No son amigos")

    result = await session.execute(
        select(UserProfileCache).where(UserProfileCache.user_id == friend_id)
    )
    cache = result.scalar_one_or_none()
    if not cache:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Perfil no disponible")
    return FriendProfileOut.model_validate(cache)
