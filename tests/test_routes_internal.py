"""Tests de auth en /internal/* — shared secret via X-Internal-Token."""

from tests.conftest import TEST_INTERNAL_SECRET, make_user_id  # VIT-52: FK auth_user


class TestInternalAuth:
    def test_internal_endpoint_without_token_returns_403(self, app_client):
        response = app_client.get(
            "/internal/friends/check",
            params={"user_a": str(make_user_id()), "user_b": str(make_user_id())},
        )
        assert response.status_code == 403

    def test_internal_endpoint_with_invalid_token_returns_403(self, app_client):
        response = app_client.get(
            "/internal/friends/check",
            params={"user_a": str(make_user_id()), "user_b": str(make_user_id())},
            headers={"X-Internal-Token": "wrong-secret"},
        )
        assert response.status_code == 403

    def test_internal_endpoint_with_valid_token_returns_200(self, app_client):
        response = app_client.get(
            "/internal/friends/check",
            params={"user_a": str(make_user_id()), "user_b": str(make_user_id())},
            headers={"X-Internal-Token": TEST_INTERNAL_SECRET},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["are_friends"] is False
