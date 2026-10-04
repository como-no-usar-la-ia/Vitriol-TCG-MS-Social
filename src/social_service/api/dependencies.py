"""FastAPI dependencies para Social Service."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from social_service.config import get_settings
from social_service.database import get_session
from social_service.db.outbox import SocialOutboxRepository
from social_service.db.repository import SocialRepository
from social_service.services.friend_service import FriendService
from social_service.services.invite_service import InviteService


async def get_db_session():
    async with get_session() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db_session)]


async def get_social_repo(session: DbSession) -> SocialRepository:
    return SocialRepository(session)


SocialRepoDep = Annotated[SocialRepository, Depends(get_social_repo)]


async def get_social_outbox(session: DbSession) -> SocialOutboxRepository:
    return SocialOutboxRepository(session)


SocialOutboxDep = Annotated[SocialOutboxRepository, Depends(get_social_outbox)]


async def get_invite_service(repo: SocialRepoDep) -> InviteService:
    return InviteService(repo)


InviteServiceDep = Annotated[InviteService, Depends(get_invite_service)]


async def get_friend_service(
    repo: SocialRepoDep, outbox: SocialOutboxDep
) -> FriendService:
    return FriendService(repo, outbox=outbox)


FriendServiceDep = Annotated[FriendService, Depends(get_friend_service)]


def _parse_user_id(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid X-User-ID header: {value}",
        ) from exc


async def get_current_user_id(
    request: Request,
    x_internal_token: Annotated[str | None, Header(alias="X-Internal-Token")] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-ID")] = None,
) -> UUID:
    """Resuelve user_id: JWT de usuario (middleware) o convención interna del BFF.

    Convención de plataforma (VIT-83): X-Internal-Token + X-User-ID, igual que
    library/catalog/ingest/search. El JWT tiene prioridad si ambos están.
    """
    user_id_str = getattr(request.state, "user_id", None)
    if user_id_str:
        return UUID(user_id_str)

    settings = get_settings()
    dev_mode = not settings.internal_api_secret
    if dev_mode:
        token_valido = x_user_id is not None
    else:
        token_valido = x_internal_token == settings.internal_api_secret
        if x_internal_token is not None and not token_valido:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid internal token",
            )
    if token_valido:
        if not x_user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing X-User-ID header",
            )
        return _parse_user_id(x_user_id)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


CurrentUserId = Annotated[UUID, Depends(get_current_user_id)]


async def verify_internal_token(
    x_internal_token: Annotated[str | None, Header(alias="X-Internal-Token")] = None,
) -> None:
    """Validar shared secret en endpoints /internal/* — request del BFF.

    Vacío en config = skip (modo dev). En prod debe estar seteado.
    """
    settings = get_settings()
    if not settings.internal_api_secret:
        return
    if x_internal_token != settings.internal_api_secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid internal token",
        )
