"""Lógica de negocio para códigos de invitación."""

import secrets
import string
from uuid import UUID

from social_service.config import get_settings
from social_service.db.models import InviteCode
from social_service.db.repository import SocialRepository

_CHARSET = string.ascii_uppercase + string.digits
_MAX_CODE_GENERATION_ATTEMPTS = 10


def _generate_code() -> str:
    settings = get_settings()
    suffix = "".join(
        secrets.choice(_CHARSET) for _ in range(settings.invite_code_length)
    )
    return f"{settings.invite_code_prefix}{suffix}"


class InviteService:
    """Gestión de códigos de invitación personales."""

    def __init__(self, repo: SocialRepository) -> None:
        self._repo = repo

    async def get_or_create_code(self, user_id: UUID) -> InviteCode:
        """Retorna el código del usuario, creándolo si no existe."""
        existing = await self._repo.get_invite_code_by_user(user_id)
        if existing:
            return existing
        code = await self._unique_code()
        invite = await self._repo.create_invite_code(user_id, code)
        await self._repo.session.commit()
        return invite

    async def regenerate_code(self, user_id: UUID) -> InviteCode:
        """Invalida el código existente y genera uno nuevo."""
        code = await self._unique_code()
        invite = await self._repo.deactivate_and_replace_invite_code(user_id, code)
        await self._repo.session.commit()
        return invite

    async def _unique_code(self) -> str:
        """Genera un código que no exista en DB. Reintenta ante colisión."""
        for _ in range(_MAX_CODE_GENERATION_ATTEMPTS):
            candidate = _generate_code()
            if await self._repo.get_invite_code_by_code(candidate) is None:
                return candidate
        raise RuntimeError(
            f"No se pudo generar un código único en {_MAX_CODE_GENERATION_ATTEMPTS} intentos"
        )
