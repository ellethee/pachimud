#!/usr/bin/env bash
# Entrypoint del container `pachimud`: genera pachimud.yaml dalle variabili d'ambiente, attende PostgreSQL,
# crea/aggiorna lo schema, semina i contenuti al primo avvio e avvia il server.
set -euo pipefail

APP_DIR="${APP_DIR:-/app}"
TEMPLATE="${TEMPLATE:-${APP_DIR}/docker/pachimud.yaml.template}"
CONFIG_PATH="${CONFIG_PATH:-/tmp/pachimud.yaml}"
SEED_DIR="${SEED_DIR:-${APP_DIR}/definitions}"

# Valori di serie delle variabili sostituite nel template.
set_defaults() {
    : "${SERVER_NAME:=PachiMud}"
    # (non con `:=`: la `}` del colore chiuderebbe l'espansione)
    if [[ -z "${WELCOME_MESSAGE:-}" ]]; then
        WELCOME_MESSAGE='Welcome to {G}PachiMud!{x}'
    fi
    : "${DEFAULT_LANGUAGE:=en}"
    : "${DEFINITION_PATH:=/data/definitions}"
    : "${START_ROOM:=400001}"
    : "${IDLE_TIMEOUT:=0}"
    : "${PVP:=false}"
    : "${LOG_LEVEL:=INFO}"
    : "${LIVECTL_SOCKET:=/run/pachimud/pachimud.sock}"
    : "${LIVECTL_ALLOW_WRITE:=false}"
    : "${EXTRA_CONTENT_DIR:=/content}"
    : "${PGHOST:=postgres}" "${PGPORT:=5432}" "${PGUSER:=pachimud}" "${PGDATABASE:=pachimud}"
    export PGHOST PGPORT PGUSER PGDATABASE
}

# Il canale livectl si attiva solo con un token di almeno 32 caratteri (come il server); l'elenco dei contenuti extra
# contiene `/content` solo se la cartella ha qualcosa dentro.
# shellcheck disable=SC2034  # le variabili le legge render_config per nome (${!name})
derive_settings() {
    local token="${LIVECTL_TOKEN:-}"
    LIVECTL_ENABLED=false
    if [[ ${#token} -ge 32 ]]; then
        LIVECTL_ENABLED=true
    fi
    EXTRA_DEFINITION_PATHS="[]"
    if [[ -d "${EXTRA_CONTENT_DIR}" && -n "$(find "${EXTRA_CONTENT_DIR}" -mindepth 1 -maxdepth 1 -not -name '.gitkeep' -print -quit 2>/dev/null)" ]]; then
        EXTRA_DEFINITION_PATHS="[\"${EXTRA_CONTENT_DIR}\"]"
    fi
}

# render_config TEMPLATE OUT: sostituisce i segnaposto `@@NOME@@` con le variabili d'ambiente omonime.
render_config() {
    local template="$1" out="$2" content name value
    content="$(cat "${template}")"
    for name in SERVER_NAME WELCOME_MESSAGE DEFAULT_LANGUAGE DEFINITION_PATH EXTRA_DEFINITION_PATHS START_ROOM \
        IDLE_TIMEOUT PVP LIVECTL_ENABLED LIVECTL_SOCKET LIVECTL_ALLOW_WRITE LOG_LEVEL; do
        value="${!name}"
        content="${content//@@${name}@@/${value}}"
    done
    if grep -q '@@[A-Z_]*@@' <<<"${content}"; then
        echo "Segnaposto non risolti in ${template}" >&2
        return 1
    fi
    printf '%s\n' "${content}" >"${out}"
}

# pg_ready: vero se PostgreSQL accetta una connessione con le credenziali dell'ambiente.
pg_ready() {
    python - <<'PY' 2>/dev/null
import asyncio, os, asyncpg

async def main() -> None:
    conn = await asyncpg.connect(
        host=os.environ["PGHOST"], port=int(os.environ["PGPORT"]), user=os.environ["PGUSER"],
        password=os.environ.get("PGPASSWORD"), database=os.environ["PGDATABASE"], timeout=3,
    )
    await conn.close()

asyncio.run(main())
PY
}

# wait_for_postgres: riprova finche' il database risponde (fino a WAIT_SECONDS, 60 di serie).
wait_for_postgres() {
    local tries="${WAIT_SECONDS:-60}" i
    for ((i = 0; i < tries; i++)); do
        if pg_ready; then
            return 0
        fi
        sleep 1
    done
    echo "PostgreSQL non raggiungibile su ${PGHOST}:${PGPORT} dopo ${tries}s" >&2
    return 1
}

# prepare_database: schema nuovo (`db init`) se il database e' vuoto, altrimenti `db upgrade`.
prepare_database() {
    local empty
    empty="$(CONFIG_PATH="${CONFIG_PATH}" python - <<'PY'
import asyncio, os
from pachimud.config.loader import load_pachimud_config
from pachimud.database import migrate

url = load_pachimud_config(os.environ["CONFIG_PATH"]).database_url
print("no" if asyncio.run(migrate._has_tables(url)) else "si")
PY
)"
    if [[ "${empty}" == "si" ]]; then
        pachimud db init --cfg-path "${CONFIG_PATH}"
    else
        pachimud db upgrade --cfg-path "${CONFIG_PATH}"
    fi
}

# seed_definitions: al primo avvio copia i contenuti del mondo nel volume (l'editor scrive nello stesso volume).
seed_definitions() {
    if [[ -d "${SEED_DIR}" && -z "$(find "${DEFINITION_PATH}" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
        mkdir -p "${DEFINITION_PATH}"
        cp -a "${SEED_DIR}/." "${DEFINITION_PATH}/"
        echo "Contenuti iniziali copiati in ${DEFINITION_PATH}"
    fi
}

main() {
    set_defaults
    derive_settings
    : "${PGPASSWORD:?PGPASSWORD obbligatoria: la password del database}"
    render_config "${TEMPLATE}" "${CONFIG_PATH}"
    seed_definitions
    wait_for_postgres
    prepare_database
    if [[ $# -eq 0 ]]; then
        set -- pachimud serve --cfg-path "${CONFIG_PATH}"
    fi
    exec "$@"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
