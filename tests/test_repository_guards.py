"""Tests de guards en SocialRepository (deudas #21, #22)."""

from uuid import uuid4

import pytest

from social_service.db.repository import FriendshipNotFoundError, SocialRepository


@pytest.fixture
async def repo(db_session):
    return SocialRepository(db_session)


class TestUpdateFriendshipStatusGuard:
    async def test_raises_when_friendship_not_exists(self, repo):
        # No hay friendship entre estos dos usuarios
        a, b = uuid4(), uuid4()
        with pytest.raises(FriendshipNotFoundError):
            await repo.update_friendship_status(
                a, b, status="accepted", action_user_id=a
            )
