"""CLI y FastAPI app para Social Service."""

import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import click
import structlog
import uvicorn
from mtcg_common.security.url_redaction import redact_url

from social_service.config import get_settings


def _configure_structlog() -> None:
    """Configura structlog + stdlib logging para el servicio.

    Idempotente: re-ejecutar con el mismo log_level no produce side effects."""
    log_level = get_settings().log_level.upper()
    logging.basicConfig(
        level=log_level,
        format="%(message)s",
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, log_level, logging.INFO),
        ),
        cache_logger_on_first_use=True,
    )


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

    url = f"http://localhost:{get_settings().api_port}/health"
    try:
        response = httpx.get(url, timeout=5)
        click.echo(response.json())
    except Exception as e:
        click.echo(f"Health check falló: {e}", err=True)
        raise click.Abort() from e


@cli.command("outbox-relay")
def outbox_relay():
    """Worker que publica los eventos sociales pendientes a NATS JetStream."""
    import asyncio
    import logging
    import signal
    import sys

    from nats import connect

    from social_service.database import init_db
    from social_service.nats.publisher import SocialOutboxRelay

    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger("social.outbox-relay")

    async def run() -> None:
        init_db()
        nc = await connect(settings.nats_url)
        js = nc.jetstream()
        relay = SocialOutboxRelay(js=js)

        def _shutdown(_sig, _frame):
            logger.info("Shutdown signal recibido")
            sys.exit(0)

        signal.signal(signal.SIGINT, _shutdown)
        signal.signal(signal.SIGTERM, _shutdown)

        logger.info("Iniciando social outbox-relay (nats=%s)", redact_url(settings.nats_url))
        try:
            await relay.start()
            while True:
                await asyncio.sleep(60)
        except KeyboardInterrupt:
            logger.info("Interrupción recibida, deteniendo...")
        finally:
            await relay.stop()
            await nc.close()

    asyncio.run(run())


@cli.command("user-profile-consumer")
def user_profile_consumer():
    """Worker que consume evt.auth.user_updated.v1 y actualiza UserProfileCache."""
    import asyncio
    import logging
    import signal
    import sys

    from nats import connect

    from social_service.database import init_db
    from social_service.nats.consumer import UserProfileConsumer

    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger("social.user-profile-consumer")

    async def run() -> None:
        init_db()
        nc = await connect(settings.nats_url)
        js = nc.jetstream()
        consumer = UserProfileConsumer(js=js)

        def _shutdown(_sig, _frame):
            logger.info("Shutdown signal recibido")
            sys.exit(0)

        signal.signal(signal.SIGINT, _shutdown)
        signal.signal(signal.SIGTERM, _shutdown)

        logger.info(
            "Iniciando social user-profile-consumer (nats=%s)",
            redact_url(settings.nats_url),
        )
        try:
            await consumer.start()
            while True:
                await asyncio.sleep(60)
        except KeyboardInterrupt:
            logger.info("Interrupción recibida, deteniendo...")
        finally:
            await consumer.stop()
            await nc.close()

    asyncio.run(run())


@asynccontextmanager
async def lifespan(app):
    """Gestionar ciclo de vida de la aplicación."""
    from social_service.database import close_db, init_db

    _configure_structlog()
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
        allow_origins=get_settings().cors_allowed_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_middleware(JWTAuthMiddleware)

    @app.get("/health")
    async def health_check():
        return {"status": "healthy", "service": "social-service"}

    @app.get("/metrics")
    async def metrics():
        from mtcg_common.metrics import metrics_endpoint
        return await metrics_endpoint()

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
