"""Repositorio de acceso a datos para Social Service."""

import uuid
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from social_service.db.models import Friendship, InviteCode


class FriendshipNotFoundError(LookupError):
    """No existe friendship entre los dos usuarios para realizar la operación."""


def _canonical(user_a: UUID, user_b: UUID) -> tuple[UUID, UUID]:
    """Retorna (menor, mayor) en orden lexicográfico de UUID como str.

    El orden coincide con la comparación nativa de Postgres sobre uuid (bytewise),
    válida para UUIDs canónicos (representación hex de ancho fijo).
    """
    if str(user_a) < str(user_b):
        return user_a, user_b
    return user_b, user_a


class SocialRepository:
    """Acceso a datos para friendships e invite codes."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        """Acceso público a la session — usado por callers que componen
        operaciones (ej. outbox transaccional)."""
        return self._session

    # ── Invite codes ─────────────────────────────────────────────────────────

    async def get_invite_code_by_user(self, user_id: UUID) -> InviteCode | None:
        result = await self._session.execute(
            select(InviteCode).where(InviteCode.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_invite_code_by_code(self, code: str) -> InviteCode | None:
        result = await self._session.execute(
            select(InviteCode).where(InviteCode.code == code)
        )
        return result.scalar_one_or_none()

    async def create_invite_code(self, user_id: UUID, code: str) -> InviteCode:
        invite = InviteCode(id=uuid.uuid4(), user_id=user_id, code=code, is_active=True)
        self._session.add(invite)
        await self._session.commit()
        await self._session.refresh(invite)
        return invite

    async def deactivate_and_replace_invite_code(self, user_id: UUID, new_code: str) -> InviteCode:
        """Elimina el código existente y crea uno nuevo activo."""
        existing = await self.get_invite_code_by_user(user_id)
        if existing:
            await self._session.delete(existing)
            await self._session.flush()
        invite = InviteCode(id=uuid.uuid4(), user_id=user_id, code=new_code, is_active=True)
        self._session.add(invite)
        await self._session.commit()
        await self._session.refresh(invite)
        return invite

    # ── Friendships ──────────────────────────────────────────────────────────

    async def get_friendship(self, user_a: UUID, user_b: UUID) -> Friendship | None:
        uid1, uid2 = _canonical(user_a, user_b)
        result = await self._session.execute(
            select(Friendship).where(
                Friendship.user_id_1 == uid1,
                Friendship.user_id_2 == uid2,
            )
        )
        return result.scalar_one_or_none()

    async def create_friendship(
        self,
        user_a: UUID,
        user_b: UUID,
        status: str,
        action_user_id: UUID,
    ) -> Friendship:
        uid1, uid2 = _canonical(user_a, user_b)
        friendship = Friendship(
            user_id_1=uid1,
            user_id_2=uid2,
            status=status,
            action_user_id=action_user_id,
        )
        self._session.add(friendship)
        await self._session.commit()
        await self._session.refresh(friendship)
        return friendship

    async def update_friendship_status(
        self,
        user_a: UUID,
        user_b: UUID,
        status: str,
        action_user_id: UUID,
    ) -> Friendship:
        uid1, uid2 = _canonical(user_a, user_b)
        friendship = await self.get_friendship(uid1, uid2)
        if friendship is None:
            raise FriendshipNotFoundError(f"Friendship {uid1} ↔ {uid2} no existe")
        friendship.status = status
        friendship.action_user_id = action_user_id
        await self._session.commit()
        await self._session.refresh(friendship)
        return friendship

    async def delete_friendship(self, user_a: UUID, user_b: UUID) -> None:
        friendship = await self.get_friendship(user_a, user_b)
        if friendship:
            await self._session.delete(friendship)
            await self._session.commit()

    async def get_pending_received(self, user_id: UUID) -> list[Friendship]:
        """Solicitudes pendientes donde user_id es el receptor."""
        result = await self._session.execute(
            select(Friendship).where(
                Friendship.status == "pending",
                Friendship.action_user_id != user_id,
                (Friendship.user_id_1 == user_id) | (Friendship.user_id_2 == user_id),
            )
        )
        return list(result.scalars().all())

    async def get_pending_sent(self, user_id: UUID) -> list[Friendship]:
        """Solicitudes pendientes donde user_id es el emisor."""
        result = await self._session.execute(
            select(Friendship).where(
                Friendship.status == "pending",
                Friendship.action_user_id == user_id,
                (Friendship.user_id_1 == user_id) | (Friendship.user_id_2 == user_id),
            )
        )
        return list(result.scalars().all())

    async def get_friends(self, user_id: UUID) -> list[Friendship]:
        result = await self._session.execute(
            select(Friendship).where(
                Friendship.status == "accepted",
                (Friendship.user_id_1 == user_id) | (Friendship.user_id_2 == user_id),
            )
        )
        return list(result.scalars().all())
