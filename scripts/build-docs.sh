#!/usr/bin/env bash
# Genera la documentazione mkdocs in locale.
# Uso: scripts/build-docs.sh [cartella di uscita]   (di serie /dati/luca/testing/pachimud-site)
#      scripts/build-docs.sh --serve                 (anteprima su http://127.0.0.1:8000, si aggiorna da sola)
set -euo pipefail

OUT_DEFAULT="/dati/luca/testing/pachimud-site"

# Va nella radice del repository, qualunque sia la cartella da cui si lancia.
go_to_root() {
    cd "$(dirname "${BASH_SOURCE[0]}")/.."
}

# Costruisce il sito; --strict fa fallire il comando su link o anchor rotti, come in CI.
build() {
    local out="$1"
    export NO_MKDOCS_2_WARNING=1
    uv run --group docs mkdocs build --strict --clean -d "$out"
    echo "Documentazione in: $out/index.html"
}

# Anteprima locale con ricarica automatica.
serve() {
    export NO_MKDOCS_2_WARNING=1
    uv run --group docs mkdocs serve -a 127.0.0.1:8000
}

main() {
    go_to_root
    case "${1:-}" in
        --serve) serve ;;
        *) build "${1:-$OUT_DEFAULT}" ;;
    esac
}

main "$@"
