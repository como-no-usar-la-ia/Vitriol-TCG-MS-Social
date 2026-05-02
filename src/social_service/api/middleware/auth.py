"""JWT authentication middleware para Social Service.

Valida Bearer tokens y propaga user_id al scope ASGI.
Rutas públicas (/health, /docs, /internal/*) se skippean.
"""

from mtcg_common_security import InvalidTokenError, JWTService
from starlette.types import ASGIApp, Receive, Scope, Send

from social_service.config import get_settings

_PUBLIC_PATHS = (
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
    # /internal/* protegido por verify_internal_token via X-Internal-Token,
    # no por JWT de usuario.
)


def _build_jwt_service() -> JWTService:
    s = get_settings()
    return JWTService(
        secret_key=s.jwt_secret_key,
        algorithm=s.jwt_algorithm,
    )


class JWTAuthMiddleware:
    """Middleware JWT ASGI para Social Service.

    Setea scope["state"]["user_id"] si el token es válido.
    No rechaza — los dependencies manejan el 401.

    El JWTService se instancia lazy en el primer request, evitando
    capturar settings al import (lo que rompía tests que mutan env vars).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._jwt_service: JWTService | None = None

    def _get_jwt_service(self) -> JWTService:
        if self._jwt_service is None:
            self._jwt_service = _build_jwt_service()
        return self._jwt_service

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        if path == "/" or any(path.startswith(p) for p in _PUBLIC_PATHS):
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        auth_header = headers.get(b"authorization", b"").decode()
        if auth_header.startswith("Bearer "):
            token = auth_header.removeprefix("Bearer ").strip()
            if token:
                try:
                    payload = self._get_jwt_service().validate_access_token(token)
                    if "state" not in scope:
                        scope["state"] = {}
                    scope["state"]["user_id"] = payload.sub
                except InvalidTokenError:
                    pass  # Los dependencies retornan 401

        await self.app(scope, receive, send)
