"""Rutas de solicitudes de amistad."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from social_service.api.dependencies import CurrentUserId, FriendServiceDep
from social_service.api.schemas import FriendshipOut
from social_service.services.friend_service import (
    NotRequestRecipientError,
    NotRequestSenderError,
)

router = APIRouter(prefix="/requests", tags=["requests"])


@router.get("/pending", response_model=list[FriendshipOut])
async def get_pending_received(
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
):
    """Solicitudes pendientes recibidas."""
    rows = await friend_service.get_pending_received(user_id)
    return [FriendshipOut.model_validate(r) for r in rows]


@router.get("/sent", response_model=list[FriendshipOut])
async def get_pending_sent(
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
):
    """Solicitudes pendientes enviadas."""
    rows = await friend_service.get_pending_sent(user_id)
    return [FriendshipOut.model_validate(r) for r in rows]


@router.post("/{sender_id}/accept", response_model=FriendshipOut)
async def accept_request(
    sender_id: UUID,
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
):
    """Aceptar solicitud de amistad entrante."""
    try:
        friendship = await friend_service.accept_request(sender_id, user_id)
    except NotRequestRecipientError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No sos el destinatario de esta solicitud") from exc
    return FriendshipOut.model_validate(friendship)


@router.post("/{sender_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
async def reject_request(
    sender_id: UUID,
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
):
    """Rechazar solicitud de amistad entrante."""
    try:
        await friend_service.reject_request(sender_id, user_id)
    except NotRequestRecipientError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No sos el destinatario de esta solicitud",
        ) from exc
    except NotRequestSenderError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sos el emisor: usá DELETE /requests/{target_id} para cancelar",
        ) from exc


@router.delete("/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_request(
    target_id: UUID,
    user_id: CurrentUserId,
    friend_service: FriendServiceDep,
):
    """Cancelar solicitud enviada (solo el emisor)."""
    try:
        await friend_service.cancel_request(user_id, target_id)
    except NotRequestSenderError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No sos el emisor de esta solicitud") from exc
