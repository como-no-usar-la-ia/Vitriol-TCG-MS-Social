"""Repositorio outbox para Social Service.

Reusa la tabla unificada `outbox_event_unified` filtrada por `service_name='social'`.
"""

from mtcg_nats_common import BaseOutboxRepository

SERVICE_NAME = "social"


class SocialOutboxRepository(BaseOutboxRepository):
    """Outbox del Social Service. Hereda toda la lógica de BaseOutboxRepository."""

    @property
    def service_name(self) -> str:
        return SERVICE_NAME
