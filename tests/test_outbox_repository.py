"""Tests del SocialOutboxRepository contra DB real."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from mtcg_events import FriendshipAcceptedEvent

from social_service.db.outbox import SERVICE_NAME, SocialOutboxRepository
from tests.conftest import make_user_id  # VIT-52: FK auth_user


@pytest.fixture
async def outbox_repo(db_session):
    return SocialOutboxRepository(db_session)


def _make_accepted_event() -> FriendshipAcceptedEvent:
    u1 = make_user_id()
    u2 = make_user_id()
    return FriendshipAcceptedEvent.create(
        event_id=uuid4(),
        occurred_at=datetime.now(UTC),
        tenant_id=str(u1),
        correlation_id=f"corr-{uuid4()}",
        idempotency_key=f"idem-{uuid4()}",
        user_id_1=u1,
        user_id_2=u2,
        accepted_by=u2,
    )


class TestSocialOutboxRepository:
    async def test_service_name_is_social(self, outbox_repo):
        assert outbox_repo.service_name == "social"
        assert SERVICE_NAME == "social"

    async def test_insert_event(self, outbox_repo, db_session):
        event = _make_accepted_event()
        await outbox_repo.insert(event)
        await db_session.commit()

        unpub = await outbox_repo.get_unpublished(limit=10)
        assert any(e.event_id == str(event.event_id) for e in unpub)

    async def test_get_unpublished_filters_by_service(self, outbox_repo, db_session):
        event = _make_accepted_event()
        await outbox_repo.insert(event)
        await db_session.commit()

        unpub = await outbox_repo.get_unpublished(limit=10)
        # Todos los eventos devueltos deben ser del service "social"
        assert all(e.service_name == "social" for e in unpub)

    async def test_mark_published_excludes_from_unpublished(self, outbox_repo, db_session):
        event = _make_accepted_event()
        await outbox_repo.insert(event)
        await db_session.commit()

        unpub = await outbox_repo.get_unpublished(limit=10)
        target = next(e for e in unpub if e.event_id == str(event.event_id))

        await outbox_repo.mark_published(target.id)
        await db_session.commit()

        unpub2 = await outbox_repo.get_unpublished(limit=10)
        assert not any(e.event_id == str(event.event_id) for e in unpub2)
