# PachiMud

<p align="center"><img src="docs/assets/pachimud.webp" alt="PachiMud: un elefante con elmo vichingo" width="320"></p>

Server MUD in Python nella tradizione di DikuMUD. Contenuti (classi, razze, magie, zone) in YAML, stato dei
giocatori in PostgreSQL, estendibile con contenuti e moduli Python. Guida per lo sviluppo: `CLAUDE.md`.

## Documentazione

Sito MkDocs in `docs/`: `uv run --group docs mkdocs serve`.

## Gestire un server

Installazione (uv o Docker), configurazione, primo avvio, primo immortale, backup, aggiornamenti e sicurezza in rete, in un solo
percorso: `docs/gestione-server.md`. Le novita' di ogni versione e la politica di versione: `CHANGELOG.md`; come si fa un rilascio:
`docs/rilascio.md`.

## Contenuti

`uv run pachimud validate` controlla tutti i contenuti (schema, riferimenti, collisioni di vnum, traduzioni) con file e riga, senza avviare il
server; `uv run pachimud new zone|race|class|skill|object|mob|room <id|vnum>` crea i file modello. Dettagli: `docs/contenuti.md`.

## Docker

`compose.yaml` avvia PostgreSQL, il server di gioco e l'editor web [pachimudeditor](https://github.com/ellethee/pachimudeditor):

```bash
cp .env.example .env && $EDITOR .env      # almeno POSTGRES_PASSWORD
docker compose up -d --build              # telnet su :6001, editor su http://127.0.0.1:8123
```

Dettagli (primo immortale, volumi, backup, sicurezza): `docs/docker.md`.
