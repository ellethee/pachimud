# PachiMud

<p align="center"><img src="docs/assets/pachimud.webp" alt="PachiMud: un elefante con elmo vichingo" width="320"></p>

Server MUD in Python nella tradizione di DikuMUD. Contenuti (classi, razze, magie, zone) in YAML, stato dei
giocatori in PostgreSQL, estendibile con contenuti e moduli Python. Guida per lo sviluppo: `CLAUDE.md`.

## Provarlo in pochi minuti

Dal repository, con [uv](https://docs.astral.sh/uv/) e SQLite (niente PostgreSQL), con la zona di prova RavnFjord:

```bash
uv sync
cp pachimud.yaml.example pachimud.yaml
$EDITOR pachimud.yaml    # database_url: sqlite+aiosqlite:///pachimud.db   (di serie c'e' PostgreSQL)
uv run pachimud db init                  # crea il database
uv run pachimud doctor                   # controlla configurazione, contenuti, database e porta
uv run pachimud serve                    # ascolta sulla porta `port` del file
telnet localhost 6001                    # (o un client MUD): crea account e personaggio
```

Se un comando si lamenta della configurazione dice quale file e quale riga. Il primo immortale, PostgreSQL vero e gli aggiornamenti: `docs/gestione-server.md`.

## Documentazione

Sito MkDocs in `docs/`: `uv run --group docs mkdocs serve`.

## Gestire un server

Installazione (uv o Docker), configurazione, primo avvio, primo immortale, backup, aggiornamenti e sicurezza in rete, in un solo
percorso: `docs/gestione-server.md`. Le novita' di ogni versione e la politica di versione: `CHANGELOG.md`; come si fa un rilascio:
`docs/rilascio.md`.

## Contenuti

`uv run pachimud validate` controlla tutti i contenuti (schema, riferimenti, collisioni di vnum, traduzioni) con file e riga, senza avviare il
server; `uv run pachimud new zone|race|class|skill|object|mob|room <id|vnum>` crea i file modello (`new world`: un mondo di tre stanze per cominciare da zero). Dettagli: `docs/contenuti.md`.

## Docker

`compose.yaml` avvia PostgreSQL, il server di gioco e l'editor web [pachimudeditor](https://github.com/ellethee/pachimudeditor):

```bash
cp .env.example .env && $EDITOR .env      # almeno POSTGRES_PASSWORD
docker compose up -d --build              # telnet su :6001, editor su http://127.0.0.1:8123
```

Dettagli (primo immortale, volumi, backup, sicurezza): `docs/docker.md`.
