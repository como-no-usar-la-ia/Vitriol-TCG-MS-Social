"""Consumer NATS para sincronizar UserProfileCache desde Auth Service.

Suscribe a `evt.auth.user_updated.v1` y hace UPSERT en `social_user_profile_cache`
con `full_name` y `avatar_id` que vienen del payload. Los campos agregados
(total_cards, total_decks, primary_game) NO se tocan acá: pertenecen a otros
servicios y se sincronizan por su lado.
"""

import json
import logging

from mtcg_nats_common import BaseConsumer
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from social_service.database import get_session
from social_service.db.models import UserProfileCache

logger = logging.getLogger(__name__)

CONSUMER_NAME = "social-user-profile-consumer"
STREAM = "S_EVT"
SUBJECT = "evt.auth.user_updated.v1"


class UserProfileConsumer(BaseConsumer):
    """Consumer JetStream para evt.auth.user_updated.v1 → UserProfileCache."""

    @property
    def consumer_name(self) -> str:
        return CONSUMER_NAME

    @property
    def stream(self) -> str:
        return STREAM

    @property
    def subject(self) -> str:
        return SUBJECT

    async def process_message(self, msg) -> None:
        """Decodifica el envelope y upserta en UserProfileCache.

        El envelope viene como JSON con `payload` que contiene los datos del usuario.
        """
        try:
            envelope = json.loads(msg.data.decode("utf-8"))
            payload = envelope["payload"]
            async with get_session() as session:
                await upsert_profile_cache(
                    session,
                    user_id=payload["user_id"],
                    full_name=payload.get("full_name"),
                    avatar_id=payload.get("avatar_id"),
                )
                await session.commit()
            await msg.ack()
            self._messages_processed += 1
        except Exception:
            logger.exception("Error procesando evt.auth.user_updated.v1")
            await msg.nak()
            self._messages_failed += 1


async def upsert_profile_cache(
    session: AsyncSession,
    *,
    user_id: str,
    full_name: str | None,
    avatar_id: str | None,
) -> None:
    """UPSERT en social_user_profile_cache. Solo toca full_name/avatar_id;
    el resto de los campos los actualiza el dueño correspondiente.

    El commit queda al caller (mismo patrón que el repository del servicio)."""
    stmt = pg_insert(UserProfileCache).values(
        user_id=user_id,
        full_name=full_name,
        avatar_id=avatar_id,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[UserProfileCache.user_id],
        set_={
            "full_name": stmt.excluded.full_name,
            "avatar_id": stmt.excluded.avatar_id,
        },
    )
    await session.execute(stmt)
