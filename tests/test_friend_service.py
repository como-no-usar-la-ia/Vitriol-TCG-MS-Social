"""Tests TDD para FriendService.

Cubre sección 12 de SOCIAL_SERVICE_SPEC.md:
- Envío de solicitud: no a sí mismo, no duplicada, no bloqueado
- Aceptación: cambia status, ambas partes son amigos
- Rechazo: elimina registro
- Cancelación: solo el emisor puede cancelar
- Eliminación de amistad
- Bloqueo: no permite nuevas solicitudes
- Desbloqueo: permite solicitudes
"""

import pytest

from tests.conftest import make_user_id


class TestSendRequest:
    """Envío de solicitudes de amistad."""

    @pytest.mark.asyncio
    async def test_send_request_creates_pending_friendship(self, friend_service):
        sender = make_user_id()
        target = make_user_id()
        friendship = await friend_service.send_request(sender, target)
        assert friendship.status == "pending"
        assert friendship.action_user_id == sender

    @pytest.mark.asyncio
    async def test_send_request_canonical_order(self, friend_service):
        """user_id_1 < user_id_2 siempre (orden lexicográfico)."""
        # Generamos dos IDs con orden conocido
        ids = sorted([make_user_id(), make_user_id()], key=str)
        smaller, larger = ids[0], ids[1]
        friendship = await friend_service.send_request(larger, smaller)
        assert str(friendship.user_id_1) < str(friendship.user_id_2)

    @pytest.mark.asyncio
    async def test_send_request_to_self_raises(self, friend_service):
        from social_service.services.friend_service import CannotSendToSelfError

        user_id = make_user_id()
        with pytest.raises(CannotSendToSelfError):
            await friend_service.send_request(user_id, user_id)

    @pytest.mark.asyncio
    async def test_send_duplicate_request_raises(self, friend_service):
        from social_service.services.friend_service import FriendRequestAlreadyExistsError

        sender = make_user_id()
        target = make_user_id()
        await friend_service.send_request(sender, target)
        with pytest.raises(FriendRequestAlreadyExistsError):
            await friend_service.send_request(sender, target)

    @pytest.mark.asyncio
    async def test_send_request_to_blocked_user_raises(self, friend_service):
        from social_service.services.friend_service import UserBlockedError

        blocker = make_user_id()
        blocked = make_user_id()
        await friend_service.block_user(blocker, blocked)
        with pytest.raises(UserBlockedError):
            await friend_service.send_request(blocked, blocker)

    @pytest.mark.asyncio
    async def test_send_request_to_existing_friend_raises(self, friend_service):
        from social_service.services.friend_service import FriendRequestAlreadyExistsError

        user_a = make_user_id()
        user_b = make_user_id()
        await friend_service.send_request(user_a, user_b)
        await friend_service.accept_request(user_a, user_b)
        with pytest.raises(FriendRequestAlreadyExistsError):
            await friend_service.send_request(user_a, user_b)


class TestAcceptRequest:
    """Aceptación de solicitudes de amistad."""

    @pytest.mark.asyncio
    async def test_accept_request_sets_accepted_status(self, friend_service):
        sender = make_user_id()
        receiver = make_user_id()
        await friend_service.send_request(sender, receiver)
        friendship = await friend_service.accept_request(sender, receiver)
        assert friendship.status == "accepted"

    @pytest.mark.asyncio
    async def test_accept_makes_both_friends(self, friend_service):
        user_a = make_user_id()
        user_b = make_user_id()
        await friend_service.send_request(user_a, user_b)
        await friend_service.accept_request(user_a, user_b)
        assert await friend_service.are_friends(user_a, user_b) is True

    @pytest.mark.asyncio
    async def test_accept_friendship_is_symmetric(self, friend_service):
        """are_friends devuelve True sin importar el orden de argumentos."""
        user_a = make_user_id()
        user_b = make_user_id()
        await friend_service.send_request(user_a, user_b)
        await friend_service.accept_request(user_a, user_b)
        assert await friend_service.are_friends(user_b, user_a) is True

    @pytest.mark.asyncio
    async def test_accept_by_non_recipient_raises(self, friend_service):
        from social_service.services.friend_service import NotRequestRecipientError

        sender = make_user_id()
        receiver = make_user_id()
        impostor = make_user_id()
        await friend_service.send_request(sender, receiver)
        with pytest.raises(NotRequestRecipientError):
            await friend_service.accept_request(sender, impostor)


class TestRejectRequest:
    """Rechazo de solicitudes de amistad."""

    @pytest.mark.asyncio
    async def test_reject_request_removes_row(self, friend_service):
        sender = make_user_id()
        receiver = make_user_id()
        await friend_service.send_request(sender, receiver)
        await friend_service.reject_request(sender, receiver)
        assert await friend_service.are_friends(sender, receiver) is False

    @pytest.mark.asyncio
    async def test_reject_allows_new_request_after(self, friend_service):
        """Después de rechazar, el emisor puede enviar una nueva solicitud."""
        sender = make_user_id()
        receiver = make_user_id()
        await friend_service.send_request(sender, receiver)
        await friend_service.reject_request(sender, receiver)
        friendship = await friend_service.send_request(sender, receiver)
        assert friendship.status == "pending"

    @pytest.mark.asyncio
    async def test_reject_by_third_party_raises(self, friend_service):
        """Un tercero no puede rechazar una solicitud entre otros dos usuarios."""
        from social_service.services.friend_service import NotRequestRecipientError

        sender = make_user_id()
        receiver = make_user_id()
        impostor = make_user_id()
        await friend_service.send_request(sender, receiver)
        with pytest.raises(NotRequestRecipientError):
            await friend_service.reject_request(sender, impostor)
        # La solicitud sigue existiendo
        assert any(
            str(f.user_id_1) == str(sender) or str(f.user_id_2) == str(sender)
            for f in await friend_service.get_pending_received(receiver)
        )

    @pytest.mark.asyncio
    async def test_reject_by_original_sender_raises(self, friend_service):
        """El emisor original no puede 'rechazar' su propia solicitud (debe cancelar)."""
        from social_service.services.friend_service import NotRequestSenderError

        sender = make_user_id()
        receiver = make_user_id()
        await friend_service.send_request(sender, receiver)
        # El sender se autentica e intenta rechazar pasando el id del receiver en el path:
        # equivale a reject_request(receiver_path, caller=sender).
        with pytest.raises(NotRequestSenderError):
            await friend_service.reject_request(receiver, sender)

    @pytest.mark.asyncio
    async def test_reject_nonexistent_request_raises(self, friend_service):
        from social_service.services.friend_service import NotRequestRecipientError

        sender = make_user_id()
        receiver = make_user_id()
        with pytest.raises(NotRequestRecipientError):
            await friend_service.reject_request(sender, receiver)

    @pytest.mark.asyncio
    async def test_reject_does_not_delete_accepted_friendship(self, friend_service):
        """reject sobre una friendship aceptada no la borra (solo aplica a pending)."""
        from social_service.services.friend_service import NotRequestRecipientError

        sender = make_user_id()
        receiver = make_user_id()
        await friend_service.send_request(sender, receiver)
        await friend_service.accept_request(sender, receiver)
        with pytest.raises(NotRequestRecipientError):
            await friend_service.reject_request(sender, receiver)
        assert await friend_service.are_friends(sender, receiver) is True


class TestCancelRequest:
    """Cancelación de solicitudes enviadas."""

    @pytest.mark.asyncio
    async def test_sender_can_cancel_own_request(self, friend_service):
        sender = make_user_id()
        target = make_user_id()
        await friend_service.send_request(sender, target)
        await friend_service.cancel_request(sender, target)
        assert await friend_service.are_friends(sender, target) is False

    @pytest.mark.asyncio
    async def test_receiver_cannot_cancel_incoming_request(self, friend_service):
        from social_service.services.friend_service import NotRequestSenderError

        sender = make_user_id()
        receiver = make_user_id()
        await friend_service.send_request(sender, receiver)
        with pytest.raises(NotRequestSenderError):
            await friend_service.cancel_request(receiver, sender)


class TestRemoveFriend:
    """Eliminación de amistad."""

    @pytest.mark.asyncio
    async def test_remove_friend_deletes_row(self, friend_service):
        user_a = make_user_id()
        user_b = make_user_id()
        await friend_service.send_request(user_a, user_b)
        await friend_service.accept_request(user_a, user_b)
        await friend_service.remove_friend(user_a, user_b)
        assert await friend_service.are_friends(user_a, user_b) is False

    @pytest.mark.asyncio
    async def test_remove_works_regardless_of_call_order(self, friend_service):
        """Eliminar desde cualquiera de los dos lados funciona."""
        user_a = make_user_id()
        user_b = make_user_id()
        await friend_service.send_request(user_a, user_b)
        await friend_service.accept_request(user_a, user_b)
        await friend_service.remove_friend(user_b, user_a)
        assert await friend_service.are_friends(user_a, user_b) is False


class TestBlockUnblock:
    """Bloqueo y desbloqueo de usuarios."""

    @pytest.mark.asyncio
    async def test_block_user_creates_blocked_status(self, friend_service):
        blocker = make_user_id()
        blocked = make_user_id()
        friendship = await friend_service.block_user(blocker, blocked)
        assert friendship.status == "blocked"
        assert friendship.action_user_id == blocker

    @pytest.mark.asyncio
    async def test_block_prevents_new_requests(self, friend_service):
        from social_service.services.friend_service import UserBlockedError

        blocker = make_user_id()
        blocked = make_user_id()
        await friend_service.block_user(blocker, blocked)
        with pytest.raises(UserBlockedError):
            await friend_service.send_request(blocked, blocker)

    @pytest.mark.asyncio
    async def test_block_prevents_requests_from_blocker_too(self, friend_service):
        from social_service.services.friend_service import UserBlockedError

        blocker = make_user_id()
        blocked = make_user_id()
        await friend_service.block_user(blocker, blocked)
        with pytest.raises(UserBlockedError):
            await friend_service.send_request(blocker, blocked)

    @pytest.mark.asyncio
    async def test_unblock_allows_new_request(self, friend_service):
        blocker = make_user_id()
        blocked = make_user_id()
        await friend_service.block_user(blocker, blocked)
        await friend_service.unblock_user(blocker, blocked)
        friendship = await friend_service.send_request(blocker, blocked)
        assert friendship.status == "pending"

    @pytest.mark.asyncio
    async def test_block_existing_friend_converts_to_blocked(self, friend_service):
        """Bloquear a alguien con quien ya sos amigo convierte la relación a blocked."""
        user_a = make_user_id()
        user_b = make_user_id()
        await friend_service.send_request(user_a, user_b)
        await friend_service.accept_request(user_a, user_b)
        friendship = await friend_service.block_user(user_a, user_b)
        assert friendship.status == "blocked"
        assert await friend_service.are_friends(user_a, user_b) is False


class TestAreFriendsAndLists:
    """Consultas de estado de amistad."""

    @pytest.mark.asyncio
    async def test_are_friends_returns_false_for_strangers(self, friend_service):
        assert await friend_service.are_friends(make_user_id(), make_user_id()) is False

    @pytest.mark.asyncio
    async def test_are_friends_returns_false_for_pending(self, friend_service):
        user_a = make_user_id()
        user_b = make_user_id()
        await friend_service.send_request(user_a, user_b)
        assert await friend_service.are_friends(user_a, user_b) is False

    @pytest.mark.asyncio
    async def test_get_pending_received_contains_sender(self, friend_service):
        sender = make_user_id()
        receiver = make_user_id()
        await friend_service.send_request(sender, receiver)
        pending = await friend_service.get_pending_received(receiver)
        sender_ids = [
            str(f.user_id_1) if str(f.user_id_2) == str(receiver)
            else str(f.user_id_2)
            for f in pending
        ]
        assert str(sender) in sender_ids

    @pytest.mark.asyncio
    async def test_get_pending_sent_contains_target(self, friend_service):
        sender = make_user_id()
        target = make_user_id()
        await friend_service.send_request(sender, target)
        sent = await friend_service.get_pending_sent(sender)
        assert len(sent) >= 1
