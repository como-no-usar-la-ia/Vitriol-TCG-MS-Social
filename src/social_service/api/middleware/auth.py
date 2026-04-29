"""JWT authentication middleware para Social Service.

Valida Bearer tokens y propaga user_id al scope ASGI.
Rutas públicas (/health, /docs, /internal/*) se skippean.
"""

import jwt
from starlette.types import ASGIApp, Receive, Scope, Send

from social_service.config import get_settings

_settings = get_settings()

_PUBLIC_PATHS = (
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
    # /internal/* protegido por verify_internal_token via X-Internal-Token,
    # no por JWT de usuario.
)


class JWTAuthMiddleware:
    """Middleware JWT ASGI para Social Service.

    Setea scope["state"]["user_id"] si el token es válido.
    No rechaza — los dependencies manejan el 401.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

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
                    payload = jwt.decode(
                        token,
                        _settings.jwt_secret_key,
                        algorithms=[_settings.jwt_algorithm],
                    )
                    if "state" not in scope:
                        scope["state"] = {}
                    scope["state"]["user_id"] = payload.get("sub")
                except Exception:
                    pass  # Los dependencies retornan 401

        await self.app(scope, receive, send)
