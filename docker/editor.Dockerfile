# pachimudeditor + adapter pachimud. Contesto di build: la cartella `docker/` (vedi compose.yaml).
#   EDITOR_SOURCE=pypi  (di serie) installa da PyPI; EDITOR_VERSION / ADAPTER_VERSION fissano la versione
#                       (es. "==0.1.2"; vuoto = l'ultima).
#   EDITOR_SOURCE=local installa dalla cartella sorella indicata da EDITOR_SRC_DIR (contesto `editor_src`): il frontend
#                       deve essere gia' buildato in src/pachimudeditor/static (`pachimudeditor build-frontend`).
ARG PYTHON_VERSION=3.14

FROM python:${PYTHON_VERSION}-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ARG EDITOR_SOURCE=pypi
ARG EDITOR_VERSION=
ARG ADAPTER_VERSION=
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
# Solo cio' che serve per installare, NON tutta la cartella (.venv, .git, .env, database e node_modules la farebbero pesare
# centinaia di MB e finirebbero in un layer). I `[x]` rendono i pattern validi anche col contesto vuoto (EDITOR_SOURCE=pypi).
COPY --from=editor_src pyproject.tom[l] README.m[d] LICENS[E] /src/
COPY --from=editor_src sr[c] /src/src/
COPY --from=editor_src adapter[s] /src/adapters/
# asyncpg: il driver PostgreSQL (account e personaggi) non e' fra le dipendenze dell'adapter.
# Il blocco LOCAL-DEV del pyproject (sorgenti `path` della macchina di sviluppo, che `uv pip install` rispetta) non esiste nel
# container: viene tolto. Si installano le wheel: una cartella che e' un membro del workspace uv verrebbe installata in modo
# editabile (un .pth verso /src, che nell'immagine finale non c'e').
RUN uv venv /opt/editor \
    && if [ "${EDITOR_SOURCE}" = "local" ]; then \
         sed -i '/# >>> LOCAL-DEV/,/# <<< LOCAL-DEV/d' /src/pyproject.toml; \
         uv build --wheel --out-dir /wheels /src \
         && uv build --wheel --out-dir /wheels /src/adapters/pachimud \
         && uv pip install --python /opt/editor/bin/python /wheels/*.whl asyncpg; \
       else \
         uv pip install --python /opt/editor/bin/python \
           "pachimudeditor${EDITOR_VERSION}" "pachimudeditor-adapter-pachimud${ADAPTER_VERSION}" asyncpg; \
       fi

FROM python:${PYTHON_VERSION}-slim AS runtime
ENV PATH="/opt/editor/bin:${PATH}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Stesso uid del gioco: scrive i YAML nel volume dei contenuti e apre il socket livectl (permessi 0600).
RUN useradd --system --uid 10001 --home-dir /work --shell /usr/sbin/nologin pachimud \
    && mkdir -p /work /data/definitions /run/pachimud \
    && chown -R pachimud /work /data /run/pachimud
COPY --from=builder /opt/editor /opt/editor
COPY editor.yaml.template /opt/editor/pachimudeditor.yaml.template
COPY editor-entrypoint.sh /opt/editor/entrypoint.sh
RUN chmod +x /opt/editor/entrypoint.sh
WORKDIR /work
USER pachimud
EXPOSE 8123
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1', 8123), 3).close()"]
ENTRYPOINT ["/opt/editor/entrypoint.sh"]
