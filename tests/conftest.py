"""Fixtures para Social Service tests.

Tests contra PostgreSQL real (mismo DB que el resto de servicios en dev/test).
"""

import os
from collections.abc import AsyncGenerator
from uuid import UUID, uuid4

os.environ["TESTING"] = "true"
os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault(
    "SOCIAL_DATABASE_URL",
    "postgresql+asyncpg://__REDACTADO_URL_CON_CREDENCIAL_DE_MICROSERVICES_SEAR__@localhost:5432/mtcg_test",
)

# isort: split
import pytest_asyncio  # noqa: E402

# Importar Base compartida y registrar modelos social en metadata
from mtcg_common.db.models import Base  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool  # noqa: E402

from social_service.db.models import Friendship, InviteCode, UserProfileCache  # noqa: F401, E402

TEST_DATABASE_URL = os.environ.get(
    "SOCIAL_DATABASE_URL",
    "postgresql+asyncpg://__REDACTADO_URL_CON_CREDENCIAL_DE_MICROSERVICES_SEAR__@localhost:5432/mtcg_test",
)

# VIT-52: los tests NUNCA operan sobre la DB dev "mtcg" (patrón VIT-49 bff).
from sqlalchemy.engine import make_url  # noqa: E402

if make_url(TEST_DATABASE_URL).database == "mtcg":
    raise RuntimeError(
        f"SOCIAL_DATABASE_URL apunta a la DB de desarrollo "
        f"({TEST_DATABASE_URL!r}). Usar mtcg_test. "
        "Abortando para no escribir en dev (VIT-52)."
    )

_engine = None
_session_factory = None


def _ensure_engine():
    global _engine, _session_factory
    if _engine is None:
        _engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)
        _session_factory = async_sessionmaker(
            _engine, class_=AsyncSession, expire_on_commit=False,
        )
    return _engine, _session_factory


@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_schema():
    """Crea extensiones y tablas una vez por sesión."""
    engine, _ = _ensure_engine()
    async with engine.begin() as conn:
        await conn.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"'))
        await conn.run_sync(Base.metadata.create_all)


@pytest_asyncio.fixture(autouse=True)
async def _isolate_social_tables() -> AsyncGenerator[None, None]:
    """Aísla cada test: borra todo lo escrito en las tablas sociales y los eventos
    del outbox emitidos por social. Corre POST test para no requerir setup previo."""
    yield
    _, session_factory = _ensure_engine()
    async with session_factory() as session:
        await session.execute(
            text(
                "TRUNCATE social_friendship, social_invite_code, "
                "social_user_profile_cache RESTART IDENTITY CASCADE"
            )
        )
        await session.execute(
            text("DELETE FROM outbox_event_unified WHERE service_name = 'social'")
        )
        # VIT-52: los usuarios @test.dev y el tenant test-social-* que
        # make_user_id crea para satisfacer las FKs también son basura de
        # esta suite; limpiarlos en cada teardown.
        await session.execute(
            text("DELETE FROM auth_user WHERE email LIKE '%@test.dev'")
        )
        await session.execute(
            text("DELETE FROM tenant WHERE code LIKE 'test-social-%'")
        )
        await session.commit()


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Sesión de DB para tests contra PostgreSQL real."""
    _, session_factory = _ensure_engine()
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def invite_service(db_session: AsyncSession):
    """InviteService con sesión de test."""
    from social_service.db.repository import SocialRepository
    from social_service.services.invite_service import InviteService

    repo = SocialRepository(db_session)
    return InviteService(repo)


@pytest_asyncio.fixture
async def friend_service(db_session: AsyncSession):
    """FriendService con sesión de test (outbox real)."""
    from social_service.db.outbox import SocialOutboxRepository
    from social_service.db.repository import SocialRepository
    from social_service.services.friend_service import FriendService

    repo = SocialRepository(db_session)
    outbox = SocialOutboxRepository(db_session)
    return FriendService(repo, outbox)


def make_user_id() -> UUID:
    """Genera un UUID que representa un usuario de test.

    VIT-52: mtcg_test tiene FKs sociales -> auth_user (schema canónico vía
    Alembic; la DB dev estaba stale y sin ellas, por lo que la suite pasaba
    sin crear usuarios). Para que la suite corra contra mtcg_test, cada
    usuario de test referenciado por friendships/invites/profile-cache debe
    existir en auth_user: se inserta aquí (ON CONFLICT DO NOTHING) en un
    thread con event loop propio, porque make_user_id es sync y se llama
    desde tests async.
    """
    uid = uuid4()
    _ensure_social_test_user(uid)
    return uid


_SOCIAL_TENANT_ID = uuid4()  # un tenant compartido para todos los usuarios de la suite


def _ensure_social_test_user(uid: UUID) -> None:
    """Insertar auth_user (+tenant) para el uid en la DB de test."""
    import threading

    def _worker() -> None:
        import asyncio

        async def _insert() -> None:
            engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
            try:
                async with engine.begin() as conn:
                    await conn.execute(
                        text("""
                            INSERT INTO tenant (id, code, name, is_active)
                            VALUES (:tid, :code, 'Social Test Tenant', true)
                            ON CONFLICT (id) DO NOTHING
                        """),
                        {"tid": str(_SOCIAL_TENANT_ID), "code": f"test-social-{_SOCIAL_TENANT_ID.hex[:8]}"},
                    )
                    await conn.execute(
                        text("""
                            INSERT INTO auth_user (id, tenant_id, user_id, email,
                                                   password_hash, role, is_active, is_verified,
                                                   created_at, updated_at)
                            VALUES (:id, :tid, :uid, :email, 'test-hash', 'user', true, false,
                                    NOW(), NOW())
                            ON CONFLICT (id) DO NOTHING
                        """),
                        {
                            "id": str(uid),
                            "tid": str(_SOCIAL_TENANT_ID),
                            "uid": str(uid),
                            "email": f"{uid}@test.dev",
                        },
                    )
            finally:
                await engine.dispose()

        asyncio.run(_insert())

    t = threading.Thread(target=_worker)
    t.start()
    t.join()


def auth_headers(user_id: UUID) -> dict[str, str]:
    """Genera Authorization header con JWT firmado con el secret de settings.

    El middleware lee settings lazy (no cachea al import), así que basta
    con firmar usando el JWTService configurado contra get_settings().
    """
    from mtcg_common_security import JWTService

    from social_service.config import get_settings

    s = get_settings()
    svc = JWTService(secret_key=s.jwt_secret_key, algorithm=s.jwt_algorithm)
    token = svc.create_access_token(
        user_id=user_id,
        tenant_id=user_id,  # social no usa tenant_id, reciclamos user_id
        email=f"{user_id}@test.dev",
        role="user",
    )
    return {"Authorization": f"Bearer {token}"}


TEST_INTERNAL_SECRET = "test-internal-secret"


@pytest_asyncio.fixture
def app_client(monkeypatch):
    """TestClient con secret interno seteado — para tests de routes."""
    monkeypatch.setenv("INTERNAL_API_SECRET", TEST_INTERNAL_SECRET)
    from social_service.config import get_settings
    get_settings.cache_clear()

    from fastapi.testclient import TestClient

    from social_service.main import create_app

    with TestClient(create_app()) as client:
        yield client
    get_settings.cache_clear()
