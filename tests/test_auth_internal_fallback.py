"""Tests del fallback de auth interna en rutas de usuario (VIT-83).

Convención de plataforma (igual que library/catalog/ingest/search):
X-Internal-Token + X-User-ID resuelven user_id cuando no hay Bearer.
El middleware JWT no participa: deja pasar requests sin Bearer y el
dependency maneja la resolución.
"""

from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from tests.conftest import TEST_INTERNAL_SECRET, auth_headers, make_user_id

FRIENDS_URL = "/api/v1/social/friends"


def _internal_headers(user_id: UUID, token: str = TEST_INTERNAL_SECRET) -> dict[str, str]:
    return {"X-Internal-Token": token, "X-User-ID": str(user_id)}


class TestInternalTokenFallback:
    def test_internal_token_with_user_id_returns_200(self, app_client):
        user = make_user_id()

        response = app_client.get(FRIENDS_URL, headers=_internal_headers(user))

        assert response.status_code == 200

    def test_invalid_internal_token_returns_403(self, app_client):
        user = make_user_id()

        response = app_client.get(
            FRIENDS_URL, headers=_internal_headers(user, token="wrong-secret"),
        )

        assert response.status_code == 403

    def test_valid_token_without_user_id_returns_401(self, app_client):
        response = app_client.get(
            FRIENDS_URL, headers={"X-Internal-Token": TEST_INTERNAL_SECRET},
        )

        assert response.status_code == 401

    def test_without_credentials_returns_401(self, app_client):
        response = app_client.get(FRIENDS_URL)

        assert response.status_code == 401
        assert response.json()["detail"] == "Not authenticated"

    def test_malformed_x_user_id_returns_400(self, app_client):
        response = app_client.get(
            FRIENDS_URL,
            headers={"X-Internal-Token": TEST_INTERNAL_SECRET, "X-User-ID": "not-a-uuid"},
        )

        assert response.status_code == 400


class TestJwtPrecedence:
    def test_jwt_takes_precedence_over_internal_headers(self, app_client):
        user = make_user_id()
        headers = auth_headers(user)
        headers["X-Internal-Token"] = TEST_INTERNAL_SECRET
        headers["X-User-ID"] = str(uuid4())

        response = app_client.get(FRIENDS_URL, headers=headers)

        assert response.status_code == 200


class TestDevModeWithoutSecret:
    def test_x_user_id_honored_without_internal_secret(self, monkeypatch):
        monkeypatch.delenv("INTERNAL_API_SECRET", raising=False)
        from social_service.config import get_settings

        get_settings.cache_clear()

        from social_service.main import create_app

        try:
            with TestClient(create_app()) as client:
                response = client.get(FRIENDS_URL, headers={"X-User-ID": str(uuid4())})
        finally:
            get_settings.cache_clear()

        assert response.status_code == 200
