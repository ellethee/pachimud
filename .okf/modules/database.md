---
type: Module
title: "Database: engine, migrazioni, backup, copia"
description: "Engine asincrono SQLAlchemy (SQLite/PostgreSQL), Base, registro dei modelli, Syncable, alembic, db init/upgrade/copy/backup/promote; in src/pachimud/database/."
tags: [database, sqlalchemy, alembic]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/database/
---
# Database: engine, migrazioni, backup, copia

## Scopo
Strato SQLAlchemy asincrono. Il database di lavoro e' PostgreSQL (`asyncpg`); SQLite serve per test/backup (`docs/backup.md`, `docs/test.md`). Persiste **stato** (account, personaggi, bacheche/posta, oggetti a terra delle stanze `SAVE_ROOM`, stati delle estensioni); i **contenuti** del mondo sono YAML (`/architecture/overview.md`).

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `database/database.py` | engine e sessioni | `create_engine(url, echo, command_timeout)`, `create_session_factory` (`expire_on_commit=False`), `get_session`; per SQLite: `busy_timeout` 30 s, WAL, `foreign_keys=ON` |
| `database/base.py` | base dichiarativa unica | `Base` |
| `database/__init__.py` | importa i moduli dei modelli del nucleo (effetto collaterale, per le relazioni a stringa) | account, character, messages, zone.room models |
| `database/registry.py` | caricamento modelli | `CORE_MODEL_MODULES`, `load_models`, `extension_tables` |
| `database/sa_helpers.py` | tipi colonna | `int_enum_column` (IntEnum come SMALLINT), `json_str_list_column`, `json_int_dict_column`, `json_dict_list_column`, `UTCDateTime` (UTC con fuso; in SQLite UTC senza fuso) |
| `database/syncable_class.py` | dataclass di dominio <-> riga ORM | `Syncable` (`db_model`, `field_converters`, `field_unconverters`, `eager_load`, `load_from_db_and_create`, `write_row`, `save_to_db`) |
| `database/ext_state.py` | stato per personaggio delle estensioni | `CharacterExt` (mixin: PK `character_id` -> `player_character.id`, `ondelete=CASCADE`; ogni colonna deve avere un `default`) |
| `database/migrate.py` | creazione/aggiornamento | `init`, `upgrade`, `alembic_config`, `MIGRATIONS_DIR` |
| `database/transfer.py` | copia fra database | `copy`, `copy_database`, `normalize_source` |
| `database/backup.py` | copia datata | `backup` |
| `database/promote.py` | primo immortale | `promote` |
| `migrations/` | alembic (49 versioni), `env.py`, `alembic.ini` nella radice | |

## Flussi
- **Sessioni**: `PachimudServer.get_session()` (stesso scopo di `database.get_session`); i repository non fanno commit, lo fa chi chiama. `performance.save_timeout` e' il `command_timeout` di asyncpg.
- **`db init`** (`migrate.init`): solo su DB senza tabelle (altrimenti `RuntimeError`): `Base.metadata.create_all` dopo `load_models()` poi `alembic stamp head`. Percorso giusto per un DB nuovo: la catena di migrazioni parte da schemi vecchi.
- **`db upgrade`** (`migrate.upgrade`): `alembic upgrade head`, poi crea le tabelle `ext_*` e quelle dei `model_module` delle estensioni caricate che mancano (`_create_extension_tables`, `checkfirst`). Le estensioni di terzi sono caricate da `pachimud.__init__::_run_db` prima dell'azione.
- **`db copy SOURCE`**: `normalize_source` (file SQLite -> URL `sqlite+aiosqlite`), destinazione con tabelle e vuota (o `--replace`), tutto in una transazione, `id` conservati, colonne mancanti = default del modello, tabella con dati non nota ai modelli = errore (accendere l'estensione), poi `_reset_sequences` (PostgreSQL).
- **`db backup`**: PostgreSQL `pg_dump --format=custom` (password in `PGPASSWORD`, mai negli argomenti), SQLite con l'API di backup; se fallisce non resta un file a meta'.
- **`db promote NAME LEVEL`**: scrive `level`, `class_levels`, `experience` su `player_character` (livello da 1 a `balance.levels.max_immortal`, non abbassa).
- **Estensioni**: tabelle `ext_<nome>` con `CharacterExt` (stato in `ch.ext[nome]`, API `character_state`); modelli propri con `model_module` + `character_deleter`; i loro nomi arrivano da `hooks.MODEL_MODULES`.

## Trappole
- Una tabella nuova deve stare in un modulo dei `CORE_MODEL_MODULES` (o essere dichiarata da un'estensione) e avere una migrazione alembic: `db init` non la dichiara a mano.
- `Syncable._from_row` scrive un `log.info("Setting field ...")` per ogni campo: rumoroso se usato nel percorso caldo (lo usano `character/character.py` e `character/creature.py`).
- Il datetime va sempre con `UTCDateTime`: asyncpg rifiuta datetime con fuso su colonne senza.

## Test
`tests/test_database.py` (anche copy, backup, promote), `test_db_migrations.py`, `test_ext_migrations.py`, `test_save_room.py`.

## Collegamenti
`/modules/cli.md`, `/modules/server.md`, `/modules/character.md`, `/modules/config.md`; `docs/backup.md`, `docs/test.md`, `docs/gestione-server.md`.

[^src]: letti: tutto `database/`, `migrations/env.py`, elenco `migrations/versions`.
