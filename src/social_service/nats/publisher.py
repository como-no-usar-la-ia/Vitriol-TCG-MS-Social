"""Outbox relay para Social Service.

Publica eventos sociales en NATS JetStream desde la tabla unificada
`outbox_event_unified`. Usa BaseOutboxRelay del package mtcg-nats-common.
"""

from mtcg_nats_common import BaseOutboxRelay, BaseOutboxRepository
from sqlalchemy.ext.asyncio import AsyncSession

from social_service.database import get_session
from social_service.db.outbox import SERVICE_NAME, SocialOutboxRepository


class SocialOutboxRelay(BaseOutboxRelay):
    """Relay del outbox social → NATS JetStream."""

    @property
    def service_name(self) -> str:
        return SERVICE_NAME

    def create_session(self) -> AsyncSession:
        return get_session()

    def get_repository(self, session: AsyncSession) -> BaseOutboxRepository:
        return SocialOutboxRepository(session)
