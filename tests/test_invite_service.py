"""Tests TDD para InviteService.

Cubre sección 12 de SOCIAL_SERVICE_SPEC.md:
- Generación de código: formato correcto, unicidad
- get_or_create: segunda llamada devuelve el mismo código
- regenerate: desactiva el anterior, crea uno nuevo
"""

import re
import secrets

import pytest

from tests.conftest import make_user_id

CODE_PATTERN = re.compile(r"^VIT-[A-Z0-9]{6}$")


class TestCodeGeneration:
    """Generación del código de invitación."""

    @pytest.mark.asyncio
    async def test_get_or_create_returns_code_with_correct_format(self, invite_service):
        user_id = make_user_id()
        invite = await invite_service.get_or_create_code(user_id)
        assert CODE_PATTERN.match(invite.code), f"Código inválido: {invite.code!r}"

    @pytest.mark.asyncio
    async def test_get_or_create_code_is_unique_per_user(self, invite_service):
        user_a = make_user_id()
        user_b = make_user_id()
        invite_a = await invite_service.get_or_create_code(user_a)
        invite_b = await invite_service.get_or_create_code(user_b)
        assert invite_a.code != invite_b.code

    @pytest.mark.asyncio
    async def test_get_or_create_idempotent(self, invite_service):
        """Segunda llamada devuelve el mismo código activo."""
        user_id = make_user_id()
        first = await invite_service.get_or_create_code(user_id)
        second = await invite_service.get_or_create_code(user_id)
        assert first.code == second.code
        assert second.is_active is True

    @pytest.mark.asyncio
    async def test_code_is_active_on_creation(self, invite_service):
        user_id = make_user_id()
        invite = await invite_service.get_or_create_code(user_id)
        assert invite.is_active is True


class TestRegenerateCode:
    """Regeneración de código de invitación."""

    @pytest.mark.asyncio
    async def test_regenerate_returns_new_code(self, invite_service):
        user_id = make_user_id()
        original = await invite_service.get_or_create_code(user_id)
        regenerated = await invite_service.regenerate_code(user_id)
        assert regenerated.code != original.code
        assert CODE_PATTERN.match(regenerated.code)

    @pytest.mark.asyncio
    async def test_regenerate_new_code_is_active(self, invite_service):
        user_id = make_user_id()
        await invite_service.get_or_create_code(user_id)
        new_invite = await invite_service.regenerate_code(user_id)
        assert new_invite.is_active is True

    @pytest.mark.asyncio
    async def test_regenerate_without_prior_code_creates_one(self, invite_service):
        """regenerate funciona aunque no exista código previo."""
        user_id = make_user_id()
        invite = await invite_service.regenerate_code(user_id)
        assert CODE_PATTERN.match(invite.code)
        assert invite.is_active is True

    @pytest.mark.asyncio
    async def test_get_or_create_after_regenerate_returns_new_code(self, invite_service):
        """Después de regenerar, get_or_create devuelve el nuevo código."""
        user_id = make_user_id()
        original = await invite_service.get_or_create_code(user_id)
        regenerated = await invite_service.regenerate_code(user_id)
        current = await invite_service.get_or_create_code(user_id)
        assert current.code == regenerated.code
        assert current.code != original.code


class TestUniqueCodeRetry:
    """Reintento de generación ante colisiones contra el constraint UNIQUE."""

    @pytest.mark.asyncio
    async def test_unique_code_retries_on_collision(
        self, invite_service, monkeypatch,
    ):
        """Si _generate_code produce un código ya existente, debe reintentar."""
        user_a = make_user_id()
        user_b = make_user_id()
        first = await invite_service.get_or_create_code(user_a)

        fresh_code = f"VIT-{secrets.token_hex(3).upper()}"
        codes_iter = iter([first.code, fresh_code])
        monkeypatch.setattr(
            "social_service.services.invite_service._generate_code",
            lambda: next(codes_iter),
        )

        invite_b = await invite_service.get_or_create_code(user_b)
        assert invite_b.code == fresh_code

    @pytest.mark.asyncio
    async def test_unique_code_raises_after_exhausting_retries(
        self, invite_service, monkeypatch,
    ):
        """Si todas las generaciones colisionan, lanza RuntimeError."""
        user_a = make_user_id()
        first = await invite_service.get_or_create_code(user_a)

        monkeypatch.setattr(
            "social_service.services.invite_service._generate_code",
            lambda: first.code,
        )

        user_b = make_user_id()
        with pytest.raises(RuntimeError, match="código único"):
            await invite_service.get_or_create_code(user_b)
