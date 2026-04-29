"""Configuración del Social Service."""

import os
from functools import lru_cache

from mtcg_common.config import BaseServiceSettings
from pydantic import Field
from pydantic_settings import SettingsConfigDict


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

    # Override del campo heredado de BaseServiceSettings.
    # Social usa env_prefix="SOCIAL_" pero la convención del proyecto es inyectar
    # el shared secret como INTERNAL_API_SECRET (sin prefix) — ver docker-compose.services.yml.
    internal_api_secret: str = Field(
        default_factory=lambda: os.environ.get("INTERNAL_API_SECRET", ""),
        description="Shared secret para auth inter-servicio (BFF → Social). Vacío = skip (dev).",
    )


@lru_cache
def get_settings() -> Settings:
    """Obtener instancia cacheada de settings."""
    return Settings()
