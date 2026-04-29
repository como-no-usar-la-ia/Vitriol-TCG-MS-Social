"""Tests de validators en Settings de Social Service.

Cubre guards de producción para jwt_secret_key, jwt_algorithm y internal_api_secret.
"""

import pytest


def _build_settings(monkeypatch, **overrides):
    """Construye Settings limpiando env vars relevantes y aplicando overrides."""
    for var in (
        "ENVIRONMENT",
        "SOCIAL_JWT_SECRET_KEY",
        "AUTH_JWT_SECRET_KEY",
        "BFF_JWT_SECRET_KEY",
        "SOCIAL_JWT_ALGORITHM",
        "INTERNAL_API_SECRET",
    ):
        monkeypatch.delenv(var, raising=False)
    for var, value in overrides.items():
        monkeypatch.setenv(var, value)
    from social_service.config import Settings, get_settings
    get_settings.cache_clear()
    return Settings()


class TestJWTSecretValidation:
    def test_default_secret_in_production_raises(self, monkeypatch):
        with pytest.raises(ValueError, match="default"):
            _build_settings(
                monkeypatch,
                ENVIRONMENT="production",
                SOCIAL_JWT_SECRET_KEY="change-this-secret-key-in-production",
            )

    def test_short_secret_in_production_raises(self, monkeypatch):
        with pytest.raises(ValueError, match="32"):
            _build_settings(
                monkeypatch,
                ENVIRONMENT="production",
                SOCIAL_JWT_SECRET_KEY="x" * 20,
            )

    def test_valid_long_secret_in_production_ok(self, monkeypatch):
        s = _build_settings(
            monkeypatch,
            ENVIRONMENT="production",
            SOCIAL_JWT_SECRET_KEY="a" * 32 + "-real-prod-secret",
            INTERNAL_API_SECRET="__REDACTADO_INTERNAL_API_SECRET__",
        )
        assert s.environment == "production"
        assert len(s.jwt_secret_key) >= 32

    def test_short_secret_in_dev_ok(self, monkeypatch):
        s = _build_settings(
            monkeypatch,
            ENVIRONMENT="development",
            SOCIAL_JWT_SECRET_KEY="dev-short-secret",
        )
        assert s.environment == "development"


class TestJWTAlgorithmValidation:
    @pytest.mark.parametrize("algo", ["HS256", "HS384", "HS512"])
    def test_valid_hs_algorithm_accepted(self, monkeypatch, algo):
        s = _build_settings(
            monkeypatch,
            ENVIRONMENT="development",
            SOCIAL_JWT_SECRET_KEY="dev-secret-long-enough-for-this-test",
            SOCIAL_JWT_ALGORITHM=algo,
        )
        assert s.jwt_algorithm == algo

    @pytest.mark.parametrize("algo", ["none", "RS256", "ES256", "HS128", ""])
    def test_invalid_algorithm_rejected(self, monkeypatch, algo):
        with pytest.raises(ValueError, match="HS256"):
            _build_settings(
                monkeypatch,
                ENVIRONMENT="development",
                SOCIAL_JWT_SECRET_KEY="dev-secret-long-enough-for-this-test",
                SOCIAL_JWT_ALGORITHM=algo,
            )


class TestInternalAPISecretValidation:
    def test_empty_secret_in_production_raises(self, monkeypatch):
        with pytest.raises(ValueError, match="INTERNAL_API_SECRET"):
            _build_settings(
                monkeypatch,
                ENVIRONMENT="production",
                SOCIAL_JWT_SECRET_KEY="a" * 32 + "-prod-secret",
            )

    def test_short_secret_in_production_raises(self, monkeypatch):
        with pytest.raises(ValueError, match="INTERNAL_API_SECRET"):
            _build_settings(
                monkeypatch,
                ENVIRONMENT="production",
                SOCIAL_JWT_SECRET_KEY="a" * 32 + "-prod-secret",
                INTERNAL_API_SECRET="__REDACTADO_INTERNAL_API_SECRET__",
            )

    def test_valid_secret_in_production_ok(self, monkeypatch):
        s = _build_settings(
            monkeypatch,
            ENVIRONMENT="production",
            SOCIAL_JWT_SECRET_KEY="a" * 32 + "-prod-secret",
            INTERNAL_API_SECRET="__REDACTADO_INTERNAL_API_SECRET__",
        )
        assert s.internal_api_secret == "__REDACTADO_INTERNAL_API_SECRET__"

    def test_empty_secret_in_dev_ok(self, monkeypatch):
        s = _build_settings(
            monkeypatch,
            ENVIRONMENT="development",
            SOCIAL_JWT_SECRET_KEY="dev-secret-long-enough",
        )
        assert s.internal_api_secret == ""
