#!/usr/bin/env bash
# Entrypoint del container `pachimudeditor`: prepara la cartella di lavoro (prima volta), genera pachimudeditor.yaml
# dall'ambiente e avvia l'editor. Il primo utente si crea a mano: vedi docs/docker.md.
set -euo pipefail

WORKDIR="${WORKDIR:-/work}"
TEMPLATE="${TEMPLATE:-/opt/editor/pachimudeditor.yaml.template}"

set_defaults() {
    : "${SERVER_NAME:=PachiMud}"
    : "${DEFINITION_PATH:=/data/definitions}"
    : "${LIVECTL_SOCKET:=/run/pachimud/pachimud.sock}"
    : "${PGHOST:=postgres}" "${PGPORT:=5432}" "${PGUSER:=pachimud}" "${PGDATABASE:=pachimud}"
    export PGHOST PGPORT PGUSER PGDATABASE
}

# Il blocco `live` (canale verso il gioco acceso) c'e' solo con un token di almeno 32 caratteri, come lato gioco.
# shellcheck disable=SC2034  # LIVE_BLOCK la legge render_config per nome (${!name})
build_live_block() {
    local token="${LIVECTL_TOKEN:-}"
    LIVE_BLOCK=""
    if [[ ${#token} -ge 32 ]]; then
        LIVE_BLOCK="      live:
        socket: \"${LIVECTL_SOCKET}\"
        token_env: LIVECTL_TOKEN
        timeout_ms: 3000"
    fi
}

# L'adapter pachimud non espande `${VAR}` nei parametri del mondo: l'URL del database (con la password codificata) si scrive qui,
# nel file `pachimudeditor.yaml` della cartella di lavoro (permessi 0600, solo l'utente del container).
# shellcheck disable=SC2034  # EDITOR_DATABASE_URL la legge render_config per nome (${!name})
build_database_url() {
    EDITOR_DATABASE_URL="$(python - <<'PY'
import os
from urllib.parse import quote

e = os.environ
print(f"postgresql+asyncpg://{quote(e['PGUSER'], safe='')}:{quote(e['PGPASSWORD'], safe='')}@{e['PGHOST']}:{e['PGPORT']}/{e['PGDATABASE']}")
PY
)"
}

# render_config TEMPLATE OUT: sostituisce i segnaposto `@@NOME@@` con le variabili d'ambiente omonime.
render_config() {
    local template="$1" out="$2" content name value
    content="$(cat "${template}")"
    for name in SERVER_NAME DEFINITION_PATH EDITOR_DATABASE_URL LIVE_BLOCK; do
        value="${!name}"
        content="${content//@@${name}@@/${value}}"
    done
    if grep -q '@@[A-Z_]*@@' <<<"${content}"; then
        echo "Segnaposto non risolti in ${template}" >&2
        return 1
    fi
    # `pachimudeditor init` puo' aver creato gia' il file con permessi piu' larghi: chmod esplicito.
    (umask 077 && printf '%s\n' "${content}" >"${out}")
    chmod 600 "${out}"
}

# init_workdir: `pachimudeditor init` crea .env (secret key) e il database degli utenti; senza utente (si crea dopo, a mano).
init_workdir() {
    mkdir -p "${WORKDIR}"
    if [[ ! -f "${WORKDIR}/.env" ]]; then
        pachimudeditor init --workdir "${WORKDIR}" --no-user
    fi
}

main() {
    set_defaults
    : "${PGPASSWORD:?PGPASSWORD obbligatoria: la password del database}"
    build_live_block
    build_database_url
    init_workdir
    render_config "${TEMPLATE}" "${WORKDIR}/pachimudeditor.yaml"
    if [[ $# -eq 0 ]]; then
        set -- pachimudeditor serve --workdir "${WORKDIR}" --host 0.0.0.0 --port 8123 --no-reload
    fi
    exec "$@"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
