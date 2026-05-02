"""Tests para emisión de eventos sociales desde FriendService al outbox.

Verifica que cada mutador (send/accept/remove/block/cancel/reject) deja un evento
en outbox_event_unified con service_name='social' cuando se inyecta el outbox repo.
"""

from uuid import UUID, uuid4

import pytest

from social_service.db.outbox import SocialOutboxRepository
from social_service.db.repository import SocialRepository
from social_service.services.friend_service import FriendService


@pytest.fixture
async def friend_service_with_outbox(db_session):
    repo = SocialRepository(db_session)
    outbox = SocialOutboxRepository(db_session)
    return FriendService(repo, outbox=outbox)


@pytest.fixture
async def outbox_repo(db_session):
    return SocialOutboxRepository(db_session)


def _new_user() -> UUID:
    return uuid4()


async def _events_for(outbox: SocialOutboxRepository, predicate) -> list:
    """Lista eventos sin publicar que matcheen el predicado."""
    rows = await outbox.get_unpublished(limit=500)
    return [r for r in rows if predicate(r)]


class TestSendRequestEmitsEvent:
    async def test_emits_friendship_request_sent(self, friend_service_with_outbox, outbox_repo):
        sender, target = _new_user(), _new_user()
        await friend_service_with_outbox.send_request(sender, target)

        events = await _events_for(
            outbox_repo,
            lambda r: r.event_type == "evt.social.friendship_request_sent.v1"
            and r.payload["payload"]["sender_id"] == str(sender)
            and r.payload["payload"]["target_id"] == str(target),
        )
        assert len(events) == 1


class TestAcceptRequestEmitsEvent:
    async def test_emits_friendship_accepted(self, friend_service_with_outbox, outbox_repo):
        sender, receiver = _new_user(), _new_user()
        await friend_service_with_outbox.send_request(sender, receiver)
        await friend_service_with_outbox.accept_request(sender, receiver)

        events = await _events_for(
            outbox_repo,
            lambda r: r.event_type == "evt.social.friendship_accepted.v1"
            and r.payload["payload"]["accepted_by"] == str(receiver),
        )
        assert len(events) == 1
        inner = events[0].payload["payload"]
        assert {inner["user_id_1"], inner["user_id_2"]} == {str(sender), str(receiver)}


class TestRemoveFriendEmitsEvent:
    async def test_emits_friendship_removed(self, friend_service_with_outbox, outbox_repo):
        a, b = _new_user(), _new_user()
        await friend_service_with_outbox.send_request(a, b)
        await friend_service_with_outbox.accept_request(a, b)
        await friend_service_with_outbox.remove_friend(a, b)

        events = await _events_for(
            outbox_repo,
            lambda r: r.event_type == "evt.social.friendship_removed.v1"
            and r.payload["payload"]["removed_by"] == str(a),
        )
        assert len(events) == 1


class TestRejectRequestEmitsEvent:
    async def test_emits_friendship_removed_on_reject(self, friend_service_with_outbox, outbox_repo):
        sender, receiver = _new_user(), _new_user()
        await friend_service_with_outbox.send_request(sender, receiver)
        await friend_service_with_outbox.reject_request(sender, receiver)

        events = await _events_for(
            outbox_repo,
            lambda r: r.event_type == "evt.social.friendship_removed.v1"
            and r.payload["payload"]["removed_by"] == str(receiver),
        )
        assert len(events) == 1


class TestCancelRequestEmitsEvent:
    async def test_emits_friendship_removed_on_cancel(self, friend_service_with_outbox, outbox_repo):
        sender, target = _new_user(), _new_user()
        await friend_service_with_outbox.send_request(sender, target)
        await friend_service_with_outbox.cancel_request(sender, target)

        events = await _events_for(
            outbox_repo,
            lambda r: r.event_type == "evt.social.friendship_removed.v1"
            and r.payload["payload"]["removed_by"] == str(sender),
        )
        assert len(events) == 1


class TestBlockUserEmitsEvent:
    async def test_emits_user_blocked(self, friend_service_with_outbox, outbox_repo):
        blocker, blocked = _new_user(), _new_user()
        await friend_service_with_outbox.block_user(blocker, blocked)

        events = await _events_for(
            outbox_repo,
            lambda r: r.event_type == "evt.social.user_blocked.v1"
            and r.payload["payload"]["blocker_id"] == str(blocker)
            and r.payload["payload"]["blocked_id"] == str(blocked),
        )
        assert len(events) == 1

    async def test_block_after_pending_emits_user_blocked(
        self, friend_service_with_outbox, outbox_repo
    ):
        """Bloquear cuando ya existe una solicitud pendiente sigue emitiendo blocked."""
        a, b = _new_user(), _new_user()
        await friend_service_with_outbox.send_request(a, b)
        await friend_service_with_outbox.block_user(a, b)

        events = await _events_for(
            outbox_repo,
            lambda r: r.event_type == "evt.social.user_blocked.v1"
            and r.payload["payload"]["blocker_id"] == str(a),
        )
        assert len(events) == 1


class TestBackwardCompatibilityWithoutOutbox:
    async def test_send_request_without_outbox_still_works(self, friend_service):
        """FriendService(repo) sin outbox: sigue creando friendships."""
        sender, target = _new_user(), _new_user()
        friendship = await friend_service.send_request(sender, target)
        assert friendship.status == "pending"

    async def test_accept_request_without_outbox_still_works(self, friend_service):
        sender, receiver = _new_user(), _new_user()
        await friend_service.send_request(sender, receiver)
        friendship = await friend_service.accept_request(sender, receiver)
        assert friendship.status == "accepted"
