"""Tests de routes /friends/* — listado, eliminación, bloqueo y perfil."""

import pytest

from social_service.db.models import Friendship, UserProfileCache
from social_service.db.repository import _canonical
from tests.conftest import auth_headers, make_user_id


@pytest.mark.asyncio
async def test_list_friends_returns_200_with_array(app_client, db_session):
    user = make_user_id()
    other = make_user_id()
    uid1, uid2 = _canonical(user, other)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="accepted", action_user_id=other,
    ))
    await db_session.commit()

    response = app_client.get("/api/v1/social/friends", headers=auth_headers(user))

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert len(body) == 1
    assert body[0]["status"] == "accepted"


@pytest.mark.asyncio
async def test_remove_friend_returns_204(app_client, db_session):
    user = make_user_id()
    friend = make_user_id()
    uid1, uid2 = _canonical(user, friend)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="accepted", action_user_id=user,
    ))
    await db_session.commit()

    response = app_client.delete(
        f"/api/v1/social/friends/{friend}", headers=auth_headers(user),
    )

    assert response.status_code == 204


@pytest.mark.asyncio
async def test_block_user_returns_200_with_friendship(app_client):
    user = make_user_id()
    target = make_user_id()

    response = app_client.post(
        f"/api/v1/social/friends/{target}/block", headers=auth_headers(user),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "blocked"
    assert body["action_user_id"] == str(user)


@pytest.mark.asyncio
async def test_get_friend_profile_returns_403_when_not_friends(app_client):
    user = make_user_id()
    stranger = make_user_id()

    response = app_client.get(
        f"/api/v1/social/friends/{stranger}/profile", headers=auth_headers(user),
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_get_friend_profile_returns_404_without_cache(app_client, db_session):
    user = make_user_id()
    friend = make_user_id()
    uid1, uid2 = _canonical(user, friend)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="accepted", action_user_id=friend,
    ))
    await db_session.commit()

    response = app_client.get(
        f"/api/v1/social/friends/{friend}/profile", headers=auth_headers(user),
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_friend_profile_returns_200_with_cache(app_client, db_session):
    user = make_user_id()
    friend = make_user_id()
    uid1, uid2 = _canonical(user, friend)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="accepted", action_user_id=friend,
    ))
    db_session.add(UserProfileCache(
        user_id=friend,
        full_name="Friend Name",
        avatar_id="avatar-1",
        total_cards=10,
        total_decks=2,
        primary_game="MTG",
    ))
    await db_session.commit()

    response = app_client.get(
        f"/api/v1/social/friends/{friend}/profile", headers=auth_headers(user),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == str(friend)
    assert body["full_name"] == "Friend Name"
    assert body["total_cards"] == 10


@pytest.mark.asyncio
async def test_unauthenticated_request_returns_401(app_client):
    response = app_client.get("/api/v1/social/friends")
    assert response.status_code == 401
