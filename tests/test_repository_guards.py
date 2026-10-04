"""Tests de guards en SocialRepository (deudas #21, #22)."""

import pytest

from social_service.db.repository import FriendshipNotFoundError, SocialRepository
from tests.conftest import make_user_id  # VIT-52: garantiza FK auth_user


@pytest.fixture
async def repo(db_session):
    return SocialRepository(db_session)


class TestUpdateFriendshipStatusGuard:
    async def test_raises_when_friendship_not_exists(self, repo):
        # No hay friendship entre estos dos usuarios
        a, b = make_user_id(), make_user_id()
        with pytest.raises(FriendshipNotFoundError):
            await repo.update_friendship_status(
                a, b, status="accepted", action_user_id=a
            )
