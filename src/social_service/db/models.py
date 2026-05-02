"""Modelos SQLAlchemy para Social Service.

Usa la Base compartida de mtcg_common para que Alembic gestione
todas las tablas desde infra/alembic en un solo lugar.

No hay FK ORM hacia user_id (cross-service decoupling).
La FK referencial existe solo en el SQL de la migración Alembic.
"""

import uuid
from datetime import datetime

from mtcg_common.db.models import Base, OutboxEvent, ProcessedEvent  # noqa: F401
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

FriendshipStatus = Enum(
    "pending",
    "accepted",
    "blocked",
    name="friendship_status",
    create_type=False,
)


class Friendship(Base):
    """Relación de amistad entre dos usuarios.

    user_id_1 < user_id_2 siempre (orden lexicográfico de UUID como str).
    action_user_id indica quién realizó la última acción (sender, blocker, etc.).
    """

    __tablename__ = "social_friendship"

    user_id_1: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id_2: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
    )
    action_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "user_id_1::text < user_id_2::text",
            name="ck_friendship_canonical_order",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'blocked')",
            name="ck_friendship_status_valid",
        ),
    )


class InviteCode(Base):
    """Código de invitación personal por usuario (formato VIT-XXXXXX).

    Cada usuario tiene a lo sumo un código activo a la vez.
    """

    __tablename__ = "social_invite_code"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(12), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("user_id", name="uq_invite_code_user_id"),
        UniqueConstraint("code", name="uq_invite_code_code"),
    )


class UserProfileCache(Base):
    """Caché local del perfil público de un usuario.

    Se sincroniza desde Auth Service para evitar llamadas HTTP en cada
    consulta de amistad o perfil social.
    """

    __tablename__ = "social_user_profile_cache"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    full_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    avatar_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    total_cards: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_decks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    primary_game: Mapped[str | None] = mapped_column(String(50), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_user_profile_cache_updated_at", "updated_at"),
    )
