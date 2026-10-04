"""Tests del handler del UserProfileConsumer (sin NATS).

Validan que `upsert_profile_cache` crea/actualiza filas en
`social_user_profile_cache` desde un payload simulado.
"""

import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select

from social_service.db.models import UserProfileCache
from social_service.nats import consumer as consumer_module
from social_service.nats.consumer import UserProfileConsumer, upsert_profile_cache
from tests.conftest import make_user_id  # VIT-52: FK auth_user


def _envelope(*, user_id, full_name, avatar_id, created=False) -> bytes:
    return json.dumps({
        "event_id": str(uuid4()),
        "event_type": "evt.auth.user_updated.v1",
        "schema_version": 1,
        "occurred_at": datetime.now(UTC).isoformat(),
        "producer": "auth-service",
        "tenant_id": str(user_id),
        "user_id": str(user_id),
        "correlation_id": f"auth-{uuid4().hex[:12]}",
        "idempotency_key": f"auth-{uuid4().hex}",
        "payload": {
            "user_id": str(user_id),
            "full_name": full_name,
            "avatar_id": avatar_id,
            "created": created,
            "updated_at": datetime.now(UTC).isoformat(),
        },
    }).encode("utf-8")


class TestUpsertProfileCache:
    @pytest.mark.asyncio
    async def test_insert_when_no_existing_row(self, db_session):
        user_id = make_user_id()

        await upsert_profile_cache(
            db_session, user_id=str(user_id), full_name="Juan", avatar_id="avatar-1",
        )
        await db_session.commit()

        row = (await db_session.execute(
            select(UserProfileCache).where(UserProfileCache.user_id == user_id)
        )).scalar_one()
        assert row.full_name == "Juan"
        assert row.avatar_id == "avatar-1"

    @pytest.mark.asyncio
    async def test_update_when_existing_row_preserves_aggregate_fields(self, db_session):
        user_id = make_user_id()
        db_session.add(UserProfileCache(
            user_id=user_id, full_name="Old", avatar_id=None,
            total_cards=15, total_decks=2, primary_game="mtg",
        ))
        await db_session.commit()

        await upsert_profile_cache(
            db_session, user_id=str(user_id), full_name="New", avatar_id="avatar-99",
        )
        await db_session.commit()

        db_session.expire_all()
        row = (await db_session.execute(
            select(UserProfileCache).where(UserProfileCache.user_id == user_id)
        )).scalar_one()
        assert row.full_name == "New"
        assert row.avatar_id == "avatar-99"
        # Los campos agregados no deben modificarse desde el evento de auth
        assert row.total_cards == 15
        assert row.total_decks == 2
        assert row.primary_game == "mtg"

    @pytest.mark.asyncio
    async def test_handles_null_optional_fields(self, db_session):
        user_id = make_user_id()

        await upsert_profile_cache(
            db_session, user_id=str(user_id), full_name=None, avatar_id=None,
        )
        await db_session.commit()

        row = (await db_session.execute(
            select(UserProfileCache).where(UserProfileCache.user_id == user_id)
        )).scalar_one()
        assert row.full_name is None
        assert row.avatar_id is None


class TestProcessMessage:
    """Para `process_message` mockeamos `get_session` para que devuelva
    la sesión del fixture, evitando colisión entre el engine global del
    handler y la sesión de tests."""

    @pytest.mark.asyncio
    async def test_process_message_acks_and_upserts(self, db_session, monkeypatch):
        user_id = make_user_id()

        @asynccontextmanager
        async def fake_get_session():
            yield db_session

        monkeypatch.setattr(consumer_module, "get_session", fake_get_session)

        msg = AsyncMock()
        msg.data = _envelope(user_id=user_id, full_name="Ana", avatar_id="a-1", created=True)

        consumer = UserProfileConsumer(js=None)
        await consumer.process_message(msg)

        msg.ack.assert_awaited_once()
        msg.nak.assert_not_called()

        row = (await db_session.execute(
            select(UserProfileCache).where(UserProfileCache.user_id == user_id)
        )).scalar_one()
        assert row.full_name == "Ana"
        assert row.avatar_id == "a-1"

    @pytest.mark.asyncio
    async def test_process_message_naks_on_invalid_envelope(self):
        msg = AsyncMock()
        msg.data = b"not json"

        consumer = UserProfileConsumer(js=None)
        await consumer.process_message(msg)

        msg.nak.assert_awaited_once()
        msg.ack.assert_not_called()
