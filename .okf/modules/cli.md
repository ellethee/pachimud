---
type: Module
title: "CLI pachimud (typer)"
description: "Punto d'ingresso src/pachimud/__init__.py: comandi serve, db *, json-schema, validate, doctor, new, locale *; avvio/arresto del server e codici d'uscita."
tags: [cli, typer, entrypoint]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/__init__.py
---
# CLI "pachimud" (typer)

## Scopo
`pyproject.toml` -> `[project.scripts] pachimud = "pachimud:cli"`. Tutto il CLI sta in `src/pachimud/__init__.py` (app `typer.Typer`, `no_args_is_help=True`); il sotto-gruppo `locale` e' in `i18n/cli.py`. Si lancia con `uv run pachimud ...`; `--version` mostra la versione del pacchetto. L'import del modulo applica `LOGGING_CONFIG` (`config/logging.py`).

## Comandi
| comando | cosa fa | implementazione |
|---|---|---|
| `serve [CFG_PATH]` (default `pachimud.yaml`) | avvia il server; esce 0 / 1 / 75; prima di caricare il mondo controlla il database (`doctor.schema_problem`): file SQLite che non c'e' (non lo crea), vuoto o con uno schema di un'altra versione fermano l'avvio con una riga e l'uscita 1, come una `start_room` la cui zona non si carica (`ConfigError`) | `run_server`, `serve` |
| `db init` | crea le tabelle su DB vuoto e lo segna `head` | `database/migrate.py::init` |
| `db upgrade` | alembic `upgrade head` + tabelle `ext_*` mancanti | `migrate.upgrade` |
| `db copy SOURCE [--replace]` | copia account/personaggi da SQLite/URL al DB di cfg | `database/transfer.py::copy` |
| `db backup [--out-dir backup]` | `pg_dump` o copia SQLite datata | `database/backup.py::backup` |
| `db names` | elenca personaggi con nome ora vietato da `tables/names.yaml` (solo lettura) | `character.creation.forbidden_name` |
| `db promote NAME LEVEL` | porta il personaggio a LEVEL (1..`balance.levels.max_immortal`) in tutte le classi (primo immortale) | `database/promote.py::promote` |
| `json-schema [-o DIR] [--cfg-path]` | rigenera i JSON Schema dai modelli Pydantic; con cfg include i campi delle estensioni | `config/json_schema.py::export_json_schemas` |
| `validate [--cfg-path] [--json] [--strict] [--report]` | valida tutti i contenuti come li carica il server, senza avviarlo ne' toccare il DB; esce 1 se errori (con `--strict` anche avvisi, flag inerti `flag-inert`, uscite fra zone) | `content.validate_content`, `content.summary.format_summary` |
| `doctor [--cfg-path]` | controlli d'ambiente prima dell'avvio, in sola lettura: configurazione (e chiavi sconosciute), contenuti, database raggiungibile e schema all'ultima versione, porta, log e cartella segnalazioni scrivibili, `pg_dump`; righe `OK`/`AVVISO`/`ERRORE`, esce 1 se c'e' un errore | `doctor.py::run` |
| `new KIND [IDENT] [--into --zone --vnum --bottom --top --name --type --force --dry-run]` | crea YAML modello (world = tre stanze alla `start_room` e `pachimud.yaml` se manca; zone, race, class, skill, object, mob, room, shop, command) rifiutando id/vnum gia' usati in qualunque strato, poi li valida; `shop` stampa il blocco da incollare | `content/scaffold.py::plan_new/apply_plan` |
| `locale check/show/find/new/format/clean/equalize` | strumenti per i cataloghi | `/modules/i18n.md` |
Tutti i comandi con `cfg_path` accettano `--cfg-path` (la maggior parte lo ha come opzione/argomento con default `pachimud.yaml`; il reale `pachimud.yaml` e' ignorato da git, copiare `pachimud.yaml.example`).

## `run_server(cfg_path) -> int`
Sequenza: handler `SIGTERM`/`SIGINT` (accendono `stop`, anche durante l'avvio; un secondo segnale non interrompe l'arresto) -> `get_server(cfg)` -> `stop_event` -> `apply_logging_config` -> `room_store.load()` -> evento `startup` (anche async: un errore e' loggato) -> zona di `start_room` o `RuntimeError` -> `gc.collect(); gc.freeze()` (`performance.gc_freeze`) -> `telnetlib3.create_server` (`protocol_factory` = `proxied_server(...)` se `protocols.proxy_protocol_from`, altrimenti `TelnetServerMccp2`) -> `Ticker` -> riga `Metriche:` (`logging.metrics_interval`, default 300 s, 0 = spenta) -> `LivectlServer` se `livectl.enabled` -> `await stop.wait()` -> watchdog -> `server.shutdown` -> ferma livectl, `engine.dispose()`, `gc.unfreeze()` -> ultima riga di metriche.
Codice d'uscita: `1` se qualcosa non e' stato salvato, `REBOOT_EXIT_CODE`=75 dopo `shutdown reboot` (Docker `restart: on-failure`, systemd `RestartForceExitStatus=75`), altrimenti `0`. Dettagli in `/modules/server.md`.

## Errori di configurazione
`ConfigError` (`config/loader.py`: file mancante, YAML rotto con riga e colonna, valori non validi) sale fino a `cli()`, che stampa `Errore: ...` e esce con 1, senza traceback; `_run_db` la lascia passare. `validate` avvisa anche delle chiavi sconosciute di `pachimud.yaml` (`unknown-key`). `_unwrap_help` toglie gli a capo scritti a mano dai docstring usati come aiuto.

## `_run_db` (comuni ai `db *`)
Carica le estensioni di terzi (`roots_from_config(cfg)[1]["extensions"]`, perche' le loro tabelle `ext_*` nascano all'import), esegue l'azione con `database_url` e riduce ogni errore a una riga **senza password** con exit 1 (suggerisce `PGPASSWORD`, `~/.pgpass` o `${VARIABILE}` se l'errore parla di password).

## Trappole
- `db promote`: il personaggio deve essere fuori dal gioco, altrimenti il prossimo salvataggio rimette i valori vecchi.
- `db init` rifiuta un DB con tabelle (usare `db upgrade`); `db copy` vuole destinazione con tabelle e vuota.
- `validate` e `new` importano `pachimud.content` in cima al modulo; `_run_db`/`json-schema` importano `pachimud.extensions` in funzione per rompere un ciclo.
- Prima di un commit: `uv run pachimud validate --strict`, `uv run pachimud locale check`, `uv run pachimud json-schema` se cambiano gli schemi (CLAUDE.md, `/workflows/checks.md`).

## Test
`tests/test_database.py` (db copy/backup/promote), `test_content.py` e `test_command_definitions.py` (validate/new, errori di configurazione), `test_doctor.py` (doctor), `test_locale_tools.py`, `test_wiz_commands.py` (shutdown), `test_docker.py`.

## Collegamenti
`/modules/server.md`, `/modules/config.md`, `/modules/database.md`, `/modules/i18n.md`, `/modules/content.md`, `/workflows/checks.md`; `docs/gestione-server.md`, `docs/docker.md`, `docs/backup.md`.

[^src]: letti: `src/pachimud/__init__.py`, `i18n/cli.py`, `database/{migrate,transfer,backup,promote}.py`, `pyproject.toml` (`project.scripts`).
