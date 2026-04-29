"""CLI y FastAPI app para Social Service."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime

import click
import uvicorn

from social_service.config import get_settings

settings = get_settings()


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """Social Service — Amistades, códigos de invitación y visibilidad para Vitriol TCG."""
    pass


@cli.command()
@click.option("--host", default="0.0.0.0", help="Host to bind to")
@click.option("--port", default=8009, type=int, help="Port to bind to")
@click.option("--reload", is_flag=True, help="Enable auto-reload")
def serve(host: str, port: int, reload: bool):
    """Iniciar servidor HTTP."""
    uvicorn.run(
        "social_service.main:app",
        host=host,
        port=port,
        reload=reload,
    )


@cli.command()
def health():
    """Verificar salud del servicio."""
    import httpx

    url = f"http://localhost:{settings.api_port}/health"
    try:
        response = httpx.get(url, timeout=5)
        click.echo(response.json())
    except Exception as e:
        click.echo(f"Health check falló: {e}", err=True)
        raise click.Abort() from e


@asynccontextmanager
async def lifespan(app):
    """Gestionar ciclo de vida de la aplicación."""
    from social_service.database import close_db, init_db

    init_db()
    yield
    await close_db()


def create_app():
    """Crear aplicación FastAPI."""
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    from social_service.api.middleware.auth import JWTAuthMiddleware
    from social_service.api.routes.friends import router as friends_router
    from social_service.api.routes.internal import router as internal_router
    from social_service.api.routes.invite import router as invite_router
    from social_service.api.routes.requests import router as requests_router

    app = FastAPI(
        title="Social Service",
        description="Amistades, códigos de invitación y visibilidad de contenido",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_middleware(JWTAuthMiddleware)

    @app.get("/health")
    async def health_check():
        return {"status": "healthy", "service": "social-service"}

    @app.get("/")
    async def root():
        return {
            "service": "social-service",
            "version": "0.1.0",
            "status": "running",
            "timestamp": datetime.now(UTC).isoformat(),
        }

    social_prefix = "/api/v1/social"
    app.include_router(invite_router, prefix=social_prefix)
    app.include_router(requests_router, prefix=social_prefix)
    app.include_router(friends_router, prefix=social_prefix)
    app.include_router(internal_router)

    return app


app = create_app()


if __name__ == "__main__":
    cli()
