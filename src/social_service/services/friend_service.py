"""Lógica de negocio para gestión de amistades."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from mtcg_events import (
    FriendshipAcceptedEvent,
    FriendshipRemovedEvent,
    FriendshipRequestSentEvent,
    UserBlockedEvent,
)
from mtcg_events.envelope import BusinessEventEnvelope

from social_service.db.models import Friendship
from social_service.db.outbox import SocialOutboxRepository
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
    """Gestión de amistades: solicitudes, aceptación, bloqueo.

    Cada mutador emite un evento de dominio en `outbox_event_unified`
    (`service_name='social'`) atómicamente con el cambio de estado:
    repository hace `flush`, outbox `insert`, y este servicio commitea
    al final del método público. Si el insert al outbox falla, el cambio
    de estado se revierte (transacción compartida).
    """

    def __init__(
        self,
        repo: SocialRepository,
        outbox: SocialOutboxRepository,
    ) -> None:
        self._repo = repo
        self._outbox = outbox

    async def _emit_and_commit(self, event: BusinessEventEnvelope) -> None:
        await self._outbox.insert(event)
        await self._repo.session.commit()

    async def send_request(self, sender: UUID, target: UUID) -> Friendship:
        if sender == target:
            raise CannotSendToSelfError

        existing = await self._repo.get_friendship(sender, target)
        if existing:
            if existing.status == "blocked":
                raise UserBlockedError
            raise FriendRequestAlreadyExistsError

        friendship = await self._repo.create_friendship(
            sender, target, status="pending", action_user_id=sender
        )
        await self._emit_and_commit(_build_request_sent_event(sender, target))
        return friendship

    async def accept_request(self, sender: UUID, receiver: UUID) -> Friendship:
        """Acepta la solicitud que sender envió a receiver."""
        friendship = await self._repo.get_friendship(sender, receiver)
        if friendship is None or friendship.status != "pending":
            raise NotRequestRecipientError

        # El receptor es quien NO envió la solicitud originalmente
        if friendship.action_user_id == receiver:
            raise NotRequestRecipientError

        updated = await self._repo.update_friendship_status(
            sender, receiver, status="accepted", action_user_id=receiver
        )
        await self._emit_and_commit(
            _build_accepted_event(sender, receiver, accepted_by=receiver)
        )
        return updated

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
        await self._emit_and_commit(
            _build_removed_event(sender, receiver, removed_by=receiver)
        )

    async def cancel_request(self, sender: UUID, target: UUID) -> None:
        """El emisor cancela su solicitud enviada."""
        friendship = await self._repo.get_friendship(sender, target)
        if friendship is None or friendship.status != "pending":
            raise NotRequestSenderError

        if friendship.action_user_id != sender:
            raise NotRequestSenderError

        await self._repo.delete_friendship(sender, target)
        await self._emit_and_commit(
            _build_removed_event(sender, target, removed_by=sender)
        )

    async def remove_friend(self, user_a: UUID, user_b: UUID) -> None:
        """Elimina una amistad existente (cualquiera de los dos puede hacerlo)."""
        await self._repo.delete_friendship(user_a, user_b)
        await self._emit_and_commit(
            _build_removed_event(user_a, user_b, removed_by=user_a)
        )

    async def block_user(self, blocker: UUID, blocked: UUID) -> Friendship:
        """Bloquea a un usuario, convirtiendo o creando la relación a 'blocked'."""
        existing = await self._repo.get_friendship(blocker, blocked)
        if existing:
            updated = await self._repo.update_friendship_status(
                blocker, blocked, status="blocked", action_user_id=blocker
            )
        else:
            updated = await self._repo.create_friendship(
                blocker, blocked, status="blocked", action_user_id=blocker
            )
        await self._emit_and_commit(_build_blocked_event(blocker, blocked))
        return updated

    async def unblock_user(self, blocker: UUID, blocked: UUID) -> None:
        """Desbloquea eliminando el registro de bloqueo."""
        await self._repo.delete_friendship(blocker, blocked)
        await self._repo.session.commit()

    async def are_friends(self, user_a: UUID, user_b: UUID) -> bool:
        friendship = await self._repo.get_friendship(user_a, user_b)
        return friendship is not None and friendship.status == "accepted"

    async def get_pending_received(self, user_id: UUID) -> list[Friendship]:
        return await self._repo.get_pending_received(user_id)

    async def get_pending_sent(self, user_id: UUID) -> list[Friendship]:
        return await self._repo.get_pending_sent(user_id)

    async def get_friends(self, user_id: UUID) -> list[Friendship]:
        return await self._repo.get_friends(user_id)


def _now() -> datetime:
    return datetime.now(UTC)


def _ids() -> tuple[UUID, str, str]:
    """Genera (event_id, correlation_id, idempotency_key) ≤ 64 chars cada uno."""
    eid = uuid4()
    return eid, f"social-{uuid4().hex[:12]}", f"social-{eid.hex}"


def _build_request_sent_event(sender: UUID, target: UUID) -> FriendshipRequestSentEvent:
    eid, corr, idem = _ids()
    return FriendshipRequestSentEvent.create(
        event_id=eid,
        occurred_at=_now(),
        tenant_id=str(sender),
        correlation_id=corr,
        idempotency_key=idem,
        sender_id=sender,
        target_id=target,
    )


def _build_accepted_event(
    user_a: UUID, user_b: UUID, *, accepted_by: UUID
) -> FriendshipAcceptedEvent:
    eid, corr, idem = _ids()
    return FriendshipAcceptedEvent.create(
        event_id=eid,
        occurred_at=_now(),
        tenant_id=str(accepted_by),
        correlation_id=corr,
        idempotency_key=idem,
        user_id_1=user_a,
        user_id_2=user_b,
        accepted_by=accepted_by,
    )


def _build_removed_event(
    user_a: UUID, user_b: UUID, *, removed_by: UUID
) -> FriendshipRemovedEvent:
    eid, corr, idem = _ids()
    return FriendshipRemovedEvent.create(
        event_id=eid,
        occurred_at=_now(),
        tenant_id=str(removed_by),
        correlation_id=corr,
        idempotency_key=idem,
        user_id_1=user_a,
        user_id_2=user_b,
        removed_by=removed_by,
    )


def _build_blocked_event(blocker: UUID, blocked: UUID) -> UserBlockedEvent:
    eid, corr, idem = _ids()
    return UserBlockedEvent.create(
        event_id=eid,
        occurred_at=_now(),
        tenant_id=str(blocker),
        correlation_id=corr,
        idempotency_key=idem,
        blocker_id=blocker,
        blocked_id=blocked,
    )
