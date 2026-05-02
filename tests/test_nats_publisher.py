"""Tests del SocialOutboxRelay (unidad — sin NATS real)."""

from social_service.db.outbox import SocialOutboxRepository
from social_service.nats.publisher import SocialOutboxRelay


class _FakeJetStream:
    """JetStream mock — no necesario para los tests de propiedades."""


def test_service_name_is_social():
    relay = SocialOutboxRelay(js=_FakeJetStream())
    assert relay.service_name == "social"


def test_get_repository_returns_social_outbox_repository(db_session):
    relay = SocialOutboxRelay(js=_FakeJetStream())
    repo = relay.get_repository(db_session)
    assert isinstance(repo, SocialOutboxRepository)
    assert repo.service_name == "social"
