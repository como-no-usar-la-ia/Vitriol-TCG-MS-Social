"""Lógica de negocio para gestión de amistades."""

from uuid import UUID

from social_service.db.models import Friendship
from social_service.db.repository import SocialRepository


class CannotSendToSelfError(Exception):
    """El usuario intentó enviarse una solicitud a sí mismo."""


class FriendRequestAlreadyExistsError(Exception):
    """Ya existe una solicitud o amistad entre estos usuarios."""


class UserBlockedError(Exception):
    """Existe un bloqueo activo entre los usuarios."""


class NotRequestRecipientError(Exception):
    """El usuario que intenta aceptar/rechazar no es el destinatario."""


class NotRequestSenderError(Exception):
    """El usuario que intenta cancelar no es el emisor original."""


class FriendService:
    """Gestión de amistades: solicitudes, aceptación, bloqueo."""

    def __init__(self, repo: SocialRepository) -> None:
        self._repo = repo

    async def send_request(self, sender: UUID, target: UUID) -> Friendship:
        if sender == target:
            raise CannotSendToSelfError

        existing = await self._repo.get_friendship(sender, target)
        if existing:
            if existing.status == "blocked":
                raise UserBlockedError
            raise FriendRequestAlreadyExistsError

        return await self._repo.create_friendship(
            sender, target, status="pending", action_user_id=sender
        )

    async def accept_request(self, sender: UUID, receiver: UUID) -> Friendship:
        """Acepta la solicitud que sender envió a receiver."""
        friendship = await self._repo.get_friendship(sender, receiver)
        if friendship is None or friendship.status != "pending":
            raise NotRequestRecipientError

        # El receptor es quien NO envió la solicitud originalmente
        if friendship.action_user_id == receiver:
            raise NotRequestRecipientError

        return await self._repo.update_friendship_status(
            sender, receiver, status="accepted", action_user_id=receiver
        )

    async def reject_request(self, sender: UUID, receiver: UUID) -> None:
        """Rechaza (y elimina) la solicitud pendiente.

        Solo el receptor original puede rechazar. El emisor debe usar `cancel_request`.
        """
        friendship = await self._repo.get_friendship(sender, receiver)
        if friendship is None or friendship.status != "pending":
            raise NotRequestRecipientError

        # action_user_id == receiver significa que el caller es el emisor original.
        if friendship.action_user_id == receiver:
            raise NotRequestSenderError

        await self._repo.delete_friendship(sender, receiver)

    async def cancel_request(self, sender: UUID, target: UUID) -> None:
        """El emisor cancela su solicitud enviada."""
        friendship = await self._repo.get_friendship(sender, target)
        if friendship is None or friendship.status != "pending":
            raise NotRequestSenderError

        if friendship.action_user_id != sender:
            raise NotRequestSenderError

        await self._repo.delete_friendship(sender, target)

    async def remove_friend(self, user_a: UUID, user_b: UUID) -> None:
        """Elimina una amistad existente (cualquiera de los dos puede hacerlo)."""
        await self._repo.delete_friendship(user_a, user_b)

    async def block_user(self, blocker: UUID, blocked: UUID) -> Friendship:
        """Bloquea a un usuario, convirtiendo o creando la relación a 'blocked'."""
        existing = await self._repo.get_friendship(blocker, blocked)
        if existing:
            return await self._repo.update_friendship_status(
                blocker, blocked, status="blocked", action_user_id=blocker
            )
        return await self._repo.create_friendship(
            blocker, blocked, status="blocked", action_user_id=blocker
        )

    async def unblock_user(self, blocker: UUID, blocked: UUID) -> None:
        """Desbloquea eliminando el registro de bloqueo."""
        await self._repo.delete_friendship(blocker, blocked)

    async def are_friends(self, user_a: UUID, user_b: UUID) -> bool:
        friendship = await self._repo.get_friendship(user_a, user_b)
        return friendship is not None and friendship.status == "accepted"

    async def get_pending_received(self, user_id: UUID) -> list[Friendship]:
        return await self._repo.get_pending_received(user_id)

    async def get_pending_sent(self, user_id: UUID) -> list[Friendship]:
        return await self._repo.get_pending_sent(user_id)

    async def get_friends(self, user_id: UUID) -> list[Friendship]:
        return await self._repo.get_friends(user_id)
