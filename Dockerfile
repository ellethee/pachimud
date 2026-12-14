# PachiMud (server di gioco). Build: `docker compose build pachimud`.
# Immagine base: Python 3.14 come pachimudeditor, cosi' i due servizi usano lo stesso interprete (il gioco richiede >=3.12).
ARG PYTHON_VERSION=3.14

FROM python:${PYTHON_VERSION}-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
# Prima le sole dipendenze (cache dei livelli), poi il progetto installato come pacchetto (non editabile).
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project --no-editable
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:${PYTHON_VERSION}-slim AS runtime
# La versione viene da pyproject.toml: `--build-arg PACHIMUD_VERSION=$(uv version --short)` (docs/rilascio.md); senza, "dev".
ARG PACHIMUD_VERSION=dev
LABEL org.opencontainers.image.title="PachiMud" \
      org.opencontainers.image.version="${PACHIMUD_VERSION}" \
      org.opencontainers.image.source="https://github.com/ellethee/pachimud" \
      org.opencontainers.image.licenses="MIT"
ENV PATH="/app/.venv/bin:${PATH}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Stesso uid dell'editor: il socket livectl e' leggibile solo dal proprietario (umask 0177).
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin pachimud \
    && mkdir -p /data/definitions /run/pachimud /content \
    && chown -R pachimud /data /run/pachimud
# Il server scrive `app.log` nella cartella corrente: una cartella dell'utente, con il file su /dev/null (i log sono su stdout, `docker logs`).
RUN mkdir -p /var/log/pachimud && ln -s /dev/null /var/log/pachimud/app.log && chown -R pachimud /var/log/pachimud
WORKDIR /var/log/pachimud
COPY --from=builder /app/.venv /app/.venv
# Contenuti del mondo (zone): al primo avvio vengono copiati nel volume /data/definitions, che l'editor puo' modificare.
COPY definitions /app/definitions
COPY docker/pachimud.yaml.template docker/entrypoint.sh /app/docker/
RUN chmod +x /app/docker/entrypoint.sh
USER pachimud
EXPOSE 6001
# Sano se il gioco risponde: la connessione la accetta il kernel anche col loop bloccato, il primo byte (negoziazione telnet) lo manda
# il gioco. Dettagli: docs/osservabilita.md.
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD ["python", "-c", "import socket, sys; s = socket.create_connection(('127.0.0.1', 6001), 3); s.settimeout(3); sys.exit(not s.recv(1))"]
ENTRYPOINT ["/app/docker/entrypoint.sh"]
