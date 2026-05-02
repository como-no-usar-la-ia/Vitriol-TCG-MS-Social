"""Tests de routes /requests/* — pending/sent/accept/reject/cancel."""

import pytest

from social_service.db.models import Friendship
from social_service.db.repository import _canonical
from tests.conftest import auth_headers, make_user_id


@pytest.mark.asyncio
async def test_get_pending_received_returns_list(app_client, db_session):
    receiver = make_user_id()
    sender = make_user_id()
    uid1, uid2 = _canonical(sender, receiver)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="pending", action_user_id=sender,
    ))
    await db_session.commit()

    response = app_client.get(
        "/api/v1/social/requests/pending", headers=auth_headers(receiver),
    )

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert any(item["status"] == "pending" for item in body)


@pytest.mark.asyncio
async def test_get_pending_sent_returns_list(app_client, db_session):
    sender = make_user_id()
    receiver = make_user_id()
    uid1, uid2 = _canonical(sender, receiver)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="pending", action_user_id=sender,
    ))
    await db_session.commit()

    response = app_client.get(
        "/api/v1/social/requests/sent", headers=auth_headers(sender),
    )

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert any(item["status"] == "pending" for item in body)


@pytest.mark.asyncio
async def test_accept_request_returns_200(app_client, db_session):
    sender = make_user_id()
    receiver = make_user_id()
    uid1, uid2 = _canonical(sender, receiver)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="pending", action_user_id=sender,
    ))
    await db_session.commit()

    response = app_client.post(
        f"/api/v1/social/requests/{sender}/accept",
        headers=auth_headers(receiver),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "accepted"
    assert body["action_user_id"] == str(receiver)


@pytest.mark.asyncio
async def test_accept_request_by_third_party_returns_403(app_client, db_session):
    sender = make_user_id()
    receiver = make_user_id()
    intruder = make_user_id()
    uid1, uid2 = _canonical(sender, receiver)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="pending", action_user_id=sender,
    ))
    await db_session.commit()

    response = app_client.post(
        f"/api/v1/social/requests/{sender}/accept",
        headers=auth_headers(intruder),
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_reject_request_returns_204(app_client, db_session):
    sender = make_user_id()
    receiver = make_user_id()
    uid1, uid2 = _canonical(sender, receiver)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="pending", action_user_id=sender,
    ))
    await db_session.commit()

    response = app_client.post(
        f"/api/v1/social/requests/{sender}/reject",
        headers=auth_headers(receiver),
    )

    assert response.status_code == 204


@pytest.mark.asyncio
async def test_cancel_request_by_sender_returns_204(app_client, db_session):
    sender = make_user_id()
    target = make_user_id()
    uid1, uid2 = _canonical(sender, target)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="pending", action_user_id=sender,
    ))
    await db_session.commit()

    response = app_client.delete(
        f"/api/v1/social/requests/{target}",
        headers=auth_headers(sender),
    )

    assert response.status_code == 204


@pytest.mark.asyncio
async def test_cancel_request_by_non_sender_returns_403(app_client, db_session):
    sender = make_user_id()
    receiver = make_user_id()
    uid1, uid2 = _canonical(sender, receiver)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="pending", action_user_id=sender,
    ))
    await db_session.commit()

    response = app_client.delete(
        f"/api/v1/social/requests/{sender}",
        headers=auth_headers(receiver),
    )

    assert response.status_code == 403
