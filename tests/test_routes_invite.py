"""Tests de routes /invite/* — get/regenerate/scan."""

import secrets

import pytest

from social_service.db.models import Friendship, InviteCode, UserProfileCache
from social_service.db.repository import _canonical
from tests.conftest import auth_headers, make_user_id


def _fresh_code() -> str:
    """Genera un código que no choca con datos previos del DB."""
    return f"VIT-{secrets.token_hex(3).upper()}"


@pytest.mark.asyncio
async def test_get_my_invite_code_returns_200(app_client):
    user = make_user_id()

    response = app_client.get("/api/v1/social/invite", headers=auth_headers(user))

    assert response.status_code == 200
    body = response.json()
    assert body["code"].startswith("VIT-")
    assert body["is_active"] is True


@pytest.mark.asyncio
async def test_regenerate_invite_returns_new_code(app_client):
    user = make_user_id()
    first = app_client.get("/api/v1/social/invite", headers=auth_headers(user))
    original_code = first.json()["code"]

    response = app_client.post(
        "/api/v1/social/invite/regenerate", headers=auth_headers(user),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["code"].startswith("VIT-")
    assert body["code"] != original_code


@pytest.mark.asyncio
async def test_scan_unknown_code_returns_404(app_client):
    user = make_user_id()

    response = app_client.post(
        "/api/v1/social/invite/scan",
        headers=auth_headers(user),
        json={"code": "VIT-NOEXISTE"},
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_scan_own_code_returns_400(app_client, db_session):
    user = make_user_id()
    code = _fresh_code()
    db_session.add(InviteCode(user_id=user, code=code, is_active=True))
    await db_session.commit()

    response = app_client.post(
        "/api/v1/social/invite/scan",
        headers=auth_headers(user),
        json={"code": code},
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_scan_valid_code_sends_request(app_client, db_session):
    target = make_user_id()
    scanner = make_user_id()
    code = _fresh_code()
    db_session.add(InviteCode(user_id=target, code=code, is_active=True))
    db_session.add(UserProfileCache(
        user_id=target,
        full_name="Target User",
        avatar_id=None,
        total_cards=0,
        total_decks=0,
        primary_game=None,
    ))
    await db_session.commit()

    response = app_client.post(
        "/api/v1/social/invite/scan",
        headers=auth_headers(scanner),
        json={"code": code},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["request_sent"] is True
    assert body["profile"]["user_id"] == str(target)
    assert body["message"] == "Solicitud de amistad enviada"


@pytest.mark.asyncio
async def test_scan_with_existing_request_does_not_resend(app_client, db_session):
    target = make_user_id()
    scanner = make_user_id()
    code = _fresh_code()
    db_session.add(InviteCode(user_id=target, code=code, is_active=True))
    uid1, uid2 = _canonical(scanner, target)
    db_session.add(Friendship(
        user_id_1=uid1, user_id_2=uid2,
        status="pending", action_user_id=scanner,
    ))
    await db_session.commit()

    response = app_client.post(
        "/api/v1/social/invite/scan",
        headers=auth_headers(scanner),
        json={"code": code},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["request_sent"] is False
    assert "Ya existe" in body["message"]
