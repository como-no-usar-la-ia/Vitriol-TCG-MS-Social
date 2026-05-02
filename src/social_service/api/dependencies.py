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


async def get_current_user_id(request: Request) -> UUID:
    """Extrae user_id del state que setea el JWT middleware."""
    user_id_str = getattr(request.state, "user_id", None)
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return UUID(user_id_str)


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
