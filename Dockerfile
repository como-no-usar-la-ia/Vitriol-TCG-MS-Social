# Multi-stage build for Social Service
FROM python:3.12-slim

# Defaults: docker-compose (context: project root). CI: --build-arg SVC=. --build-arg PKGS=vendor
ARG SVC=microservices/social
ARG PKGS=packages

WORKDIR /app

# Build tools: gcc por si alguna dependencia resuelve a sdist sin wheel
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Paquetes compartidos: pyproject + README + src.
# Las deps (con sus extras, ej: sqlalchemy[asyncio]) se resuelven desde el
# pyproject de cada paquete, no de una lista manual.
COPY ${PKGS}/mtcg-common/pyproject.toml ${PKGS}/mtcg-common/README.md /deps/mtcg-common/
COPY ${PKGS}/mtcg-common/src/ /deps/mtcg-common/src/
COPY ${PKGS}/mtcg-common-security/pyproject.toml ${PKGS}/mtcg-common-security/README.md /deps/mtcg-common-security/
COPY ${PKGS}/mtcg-common-security/src/ /deps/mtcg-common-security/src/
COPY ${PKGS}/events/pyproject.toml ${PKGS}/events/README.md /deps/events/
COPY ${PKGS}/events/src/ /deps/events/src/
COPY ${PKGS}/mtcg-nats-common/pyproject.toml ${PKGS}/mtcg-nats-common/README.md /deps/mtcg-nats-common/
COPY ${PKGS}/mtcg-nats-common/src/ /deps/mtcg-nats-common/src/

# Servicio: instalación no-editable; las deps externas salen de SU pyproject
# (lección VIT-63: la lista manual de pip divergía del pyproject y crasheaba prod)
COPY ${SVC}/pyproject.toml /deps/social-service/
COPY ${SVC}/src/ /deps/social-service/src/

RUN pip install --no-cache-dir \
    /deps/mtcg-common \
    /deps/mtcg-common-security \
    /deps/events \
    /deps/mtcg-nats-common \
    /deps/social-service

# PYTHONPATH=/app se mantiene para compatibilidad con mounts de desarrollo
ENV PYTHONPATH=/app

# Create non-root user
RUN useradd -m -u 1000 social && \
    chown -R social:social /app

USER social

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8009/health')"

# Default command
CMD ["python", "-m", "social_service.main", "serve"]
