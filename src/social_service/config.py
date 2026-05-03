"""Configuración del Social Service."""

import os
from functools import lru_cache

from mtcg_common.config import BaseServiceSettings
from mtcg_common.security.config_validator import is_insecure_default
from pydantic import Field, field_validator
from pydantic_settings import SettingsConfigDict

_VALID_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}
_PROD_ENVIRONMENTS = {"production", "staging"}
_MIN_JWT_SECRET_LENGTH_PROD = 32
_MIN_INTERNAL_SECRET_LENGTH_PROD = 16


class Settings(BaseServiceSettings):
    """Social Service settings."""

    model_config = SettingsConfigDict(
        env_prefix="SOCIAL_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database
    database_url: str = Field(
        default_factory=lambda: os.environ.get(
            "SOCIAL_DATABASE_URL",
            os.environ.get(
                "DATABASE_URL",
                "postgresql+asyncpg://__REDACTADO_URL_CON_CREDENCIAL_DE_MICROSERVICES_SEAR__@localhost:5432/mtcg",
            ),
        ),
        description="PostgreSQL connection URL with async driver",
    )

    # HTTP API
    api_port: int = Field(
        default_factory=lambda: int(os.environ.get("SOCIAL_API_PORT", "8009")),
        description="Social service API port",
    )

    # Service
    service_name: str = "social-service"

    # Logging
    log_level: str = Field(
        default_factory=lambda: os.environ.get("SOCIAL_LOG_LEVEL", "INFO"),
        description="Log level",
    )
    environment: str = Field(
        default_factory=lambda: os.environ.get("ENVIRONMENT", "development"),
        description="Environment (development, staging, production)",
    )

    # JWT (validación local — mismo secreto que auth)
    jwt_secret_key: str = Field(
        default_factory=lambda: os.environ.get(
            "SOCIAL_JWT_SECRET_KEY",
            os.environ.get(
                "AUTH_JWT_SECRET_KEY",
                os.environ.get("BFF_JWT_SECRET_KEY", "change-this-secret-key-in-production"),
            ),
        ),
        description="Secret key para validar JWT. Debe coincidir con AUTH_JWT_SECRET_KEY.",
        min_length=16,
    )
    jwt_algorithm: str = Field(
        default_factory=lambda: os.environ.get("SOCIAL_JWT_ALGORITHM", "HS256"),
        description="JWT signing algorithm",
    )

    # Invite codes
    invite_code_prefix: str = "VIT-"
    invite_code_length: int = 6

    # CORS — lista de origins permitidos (CSV). En prod debe ser explícita.
    cors_allowed_origins: str = Field(
        default_factory=lambda: os.environ.get(
            "SOCIAL_CORS_ALLOWED_ORIGINS",
            "http://localhost:5173,http://localhost:8080,http://localhost:3000",
        ),
        description="CSV de origins permitidos por CORS. Vacío = sin CORS.",
    )

    @property
    def cors_allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    # Override del campo heredado de BaseServiceSettings.
    # Social usa env_prefix="SOCIAL_" pero la convención del proyecto es inyectar
    # el shared secret como INTERNAL_API_SECRET (sin prefix) — ver docker-compose.services.yml.
    internal_api_secret: str = Field(
        default_factory=lambda: os.environ.get("INTERNAL_API_SECRET", ""),
        description="Shared secret para auth inter-servicio (BFF → Social). Vacío = skip (dev).",
    )

    @field_validator("jwt_secret_key")
    @classmethod
    def _validate_jwt_secret(cls, v: str) -> str:
        env = os.environ.get("ENVIRONMENT", "development")
        if env in _PROD_ENVIRONMENTS:
            if is_insecure_default(v):
                raise ValueError(
                    "SOCIAL_JWT_SECRET_KEY no puede usar el valor default en producción"
                )
            if len(v) < _MIN_JWT_SECRET_LENGTH_PROD:
                raise ValueError(
                    f"SOCIAL_JWT_SECRET_KEY debe tener al menos "
                    f"{_MIN_JWT_SECRET_LENGTH_PROD} caracteres en producción (actual: {len(v)})"
                )
        return v

    @field_validator("jwt_algorithm")
    @classmethod
    def _validate_jwt_algorithm(cls, v: str) -> str:
        if v not in _VALID_JWT_ALGORITHMS:
            raise ValueError(
                f"jwt_algorithm debe ser uno de {sorted(_VALID_JWT_ALGORITHMS)}, recibido: {v!r}"
            )
        return v

    @field_validator("internal_api_secret")
    @classmethod
    def _validate_internal_api_secret(cls, v: str) -> str:
        env = os.environ.get("ENVIRONMENT", "development")
        if env in _PROD_ENVIRONMENTS:
            if not v or is_insecure_default(v):
                raise ValueError(
                    "INTERNAL_API_SECRET es obligatorio en producción"
                )
            if len(v) < _MIN_INTERNAL_SECRET_LENGTH_PROD:
                raise ValueError(
                    f"INTERNAL_API_SECRET debe tener al menos "
                    f"{_MIN_INTERNAL_SECRET_LENGTH_PROD} caracteres en producción (actual: {len(v)})"
                )
        return v


@lru_cache
def get_settings() -> Settings:
    """Obtener instancia cacheada de settings."""
    return Settings()
