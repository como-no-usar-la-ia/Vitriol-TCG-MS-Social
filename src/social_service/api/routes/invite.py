"""Rutas de códigos de invitación."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from social_service.api.dependencies import (
    CurrentUserId,
    DbSession,
    FriendServiceDep,
    InviteServiceDep,
)
from social_service.api.schemas import FriendProfileOut, InviteCodeOut, ScanIn, ScanOut
from social_service.db.models import InviteCode, UserProfileCache
from social_service.services.friend_service import FriendRequestAlreadyExistsError

router = APIRouter(prefix="/invite", tags=["invite"])


@router.get("", response_model=InviteCodeOut)
async def get_my_invite_code(
    user_id: CurrentUserId,
    invite_service: InviteServiceDep,
):
    """Obtener (o crear) mi código de invitación activo."""
    invite = await invite_service.get_or_create_code(user_id)
    return InviteCodeOut.model_validate(invite)


@router.post("/regenerate", response_model=InviteCodeOut)
async def regenerate_invite_code(
    user_id: CurrentUserId,
    invite_service: InviteServiceDep,
):
    """Regenerar mi código de invitación (invalida el anterior)."""
    invite = await invite_service.regenerate_code(user_id)
    return InviteCodeOut.model_validate(invite)


@router.post("/scan", response_model=ScanOut)
async def scan_invite_code(
    body: ScanIn,
    user_id: CurrentUserId,
    session: DbSession,
    friend_service: FriendServiceDep,
):
    """Escanear código de invitación: devuelve perfil y envía solicitud de amistad.

    Atómico: la lectura del código + lectura de perfil + envío de solicitud
    (con su evento de outbox) viven en la misma transacción que abre la
    sesión inyectada. El commit lo hace `FriendService.send_request` al
    cerrar la unidad de trabajo.
    """
    result = await session.execute(
        select(InviteCode).where(InviteCode.code == body.code)
    )
    invite = result.scalar_one_or_none()
    if not invite:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Código no encontrado")

    target_id = invite.user_id
    if target_id == user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No podés escanearte a vos mismo")

    cache_result = await session.execute(
        select(UserProfileCache).where(UserProfileCache.user_id == target_id)
    )
    cache = cache_result.scalar_one_or_none()
    profile = FriendProfileOut.model_validate(cache) if cache else None

    request_sent = False
    message = "Perfil encontrado"
    try:
        await friend_service.send_request(user_id, target_id)
        request_sent = True
        message = "Solicitud de amistad enviada"
    except FriendRequestAlreadyExistsError:
        message = "Ya existe una solicitud o amistad con este usuario"

    return ScanOut(profile=profile, request_sent=request_sent, message=message)
