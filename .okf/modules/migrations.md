---
type: Module
title: Migrazioni alembic
description: "Catena delle 52 revisioni alembic e come vengono applicate: src/pachimud/migrations/ e database/migrate.py"
tags: [database, alembic, migrations]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/migrations/versions
---
# Migrazioni alembic

## Scopo
`src/pachimud/migrations/` viaggia col pacchetto (nessun `alembic.ini`): `database/migrate.py::alembic_config` imposta `script_location` su questa cartella.
La catena parte da schemi vecchi; un DB nuovo NON la percorre: `pachimud db init` fa `Base.metadata.create_all` e `stamp head` (`migrate.init`, rifiuta un DB con tabelle).
`pachimud db upgrade` -> `migrate.upgrade` = `alembic upgrade head` + `_create_extension_tables` (crea `ext_*` e le tabelle dei `model_module` mancanti, es. clan se l'estensione e' stata accesa dopo).

## File chiave
| file | ruolo |
|---|---|
| `migrations/env.py` | async (`async_engine_from_config`), `render_as_batch=True` (SQLite), importa `account/character/messages/zone.room` models + `database.registry.load_models()`; `target_metadata = Base.metadata` |
| `migrations/versions/*.py` | le revisioni; nome file `<id>_<slug>.py` |
| `database/migrate.py` | `alembic_config`, `upgrade`, `init` |
| `database/registry.py` | `CORE_MODEL_MODULES`, `load_models`, `extension_tables` |
| `hooks.py` (`MODEL_MODULES`, `CHARACTER_STATES`) | tabelle delle estensioni visibili ad alembic |

## Catena (da `down_revision`, dalla piu' vecchia; testa = n. 50)
| n | revisione | cosa fa |
|---|---|---|
| 1 | 64f2026e1334 | create all table (schema iniziale: account, zone, mob_prototype...) |
| 2 | f8c896cb5dd8 | livelli di zona; room heal_rate/mana_rate/clan_id/owner |
| 3 | 848330e8786f | `zone_reset_command.arg_str` |
| 4 | 9d4aa2f29079 | `mob_prototype.race_id`, `class_id` |
| 5 | 2c458b1b4355 | foreign key verso `room.vnum` |
| 6 | 1d51263b0036 | rimuove `mob_instance` e `object_instance` |
| 7 | 37151e482628 | `player_character.inventory` JSON |
| 8 | f608a52c9ecf | colonna `area` (+ indice) su mob/object prototype e room |
| 9 | a3c7d1e95b20 | statistiche dei mob (forza, destrezza... ) |
| 10 | c4d8e2b1f6a7 | `account.language` |
| 11 | d2f5a8c1e3b9 | rimuove `strength_percentile` |
| 12 | 62dcb871813e | rimuove le tabelle dei contenuti del mondo (ora YAML in `definitions/zones`) |
| 13 | e5a1c9d37b42 | descrizione del personaggio |
| 14 | a7b2d94c1e60 | punti movimento, altezza, peso, tempo giocato |
| 15 | b8c3e05d2f71 | `class_levels` JSON (multiclasse) |
| 16 | a9e3c4d7f152 | `affects` JSON (effetti temporanei) |
| 17 | c4d8e1a7b930 | `poison_strength` |
| 18 | d1a5b9c3e7f2 | `speaks` (lingua parlata) |
| 19 | e3b7c1d5a902 | istanti con fuso (TIMESTAMP WITH TIME ZONE, solo PostgreSQL) |
| 20 | f6a2c8d4e1b7 | `position` come enum `position_type` in PostgreSQL |
| 21 | a7d1e5c9b3f4 | `affect_mods` JSON |
| 22 | b8e2d4f6a1c3 | `spellbook` JSON (stregone) |
| 23 | c9f3a5b7d2e4 | `aliases` JSON e `prompt` |
| 24 | d1a4b6c8e2f5 | `bank` |
| 25 | e2b5c7d9f1a3 | unisce `bank` in `bank_gold` (UPDATE + drop `bank`) |
| 26 | f3c6d8e0a2b4 | tabelle `board_message`, `mail_message` |
| 27 | a4f7c1d9b3e6 | pensione: `rented_at`, `rent_cost` |
| 28 | b5d9f1a3c7e8 | tabella `room_objects` (stanze SAVE_ROOM) |
| 29 | b5d9e1f3a7c2 | `hometown` |
| 30 | c7e2a9d4b1f8 | `transfer_day`, `transfer_count` (accrediti bancari) |
| 31 | d8f3b0e5c2a9 | `safe_box` JSON (cassetta di sicurezza) |
| 32 | a1c4e7b2d935 | tabelle `clan`, `clan_member`, `clan_diary` |
| 33 | d4e7a1c9b358 | `quests`, `missions` JSON |
| 34 | e6b1c3a9d7f2 | `market` JSON |
| 35 | f2a8c5d1b7e4 | `runes` |
| 36 | e6b2c8d4f1a9 | `personal_mounts` JSON |
| 37 | e1b0a7c3d291 | `bounty` JSON (taglie) |
| 38 | e2c9b8d4f302 | `duel` JSON (sfide) |
| 39 | e3d0c1a5b413 | `account.objectives` JSON |
| 40 | e7d3a9c5b126 | `souls` (necromante) |
| 41 | f4a8c2d6e1b9 | `scalps`, `scalp_fraction`, `scalps_total`, `invasions_joined` |
| 42 | a1c5e7b3d902 | crea le tabelle `ext_*` (stato per personaggio) e vi copia i dati delle colonne |
| 43 | b7d2f4a8c613 | toglie da `player_character` le colonne ora in `ext_*` |
| 44 | c4e8a1f6b3d7 | `created_at` di bacheche/posta con fuso (PostgreSQL) |
| 45 | d3f7a1c9e5b2 | tabella `ext_favor` |
| 46 | e4b8c2d6f1a3 | tabella `clan_war` (+ indici host/guest/state) |
| 47 | f1a5c9e3b7d2 | `trigger_vars` JSON |
| 48 | a7d3e9c1b5f0 | `layout` JSON (client italiano) |
| 49 | b8e4f0a2c6d1 | `player_character.rejuvenated_seconds` (ringiovanimento) |
| 50 | c9f5a1b3d7e2 | tabella `ext_dragonlore` |
| 51 | d1a6b2c4e8f3 | tabella `ext_casino` (montepremi) |
| 52 | e2b7c3d5f9a4 | colonna `clan_war.kills` |
| 53 | f3c8d4e6a0b5 | toglie `player_character.layout` (set GMCP italiano tolto) — HEAD |

## Flussi e invarianti
- Spartiacque 42-43: da li' lo stato delle estensioni sta in tabelle `ext_<nome>` (`hooks.character_state`, `database/ext_state.py::CharacterExt`), non in colonne di `player_character`; la 42 copia solo righe con valori non di default.
- Le tabelle di estensioni create dopo (`ext_*`, `clan*`, `clan_war`) possono anche nascere da `_create_extension_tables`: spente le estensioni il nucleo non le tocca; `db copy` rifiuta una sorgente con dati in tabelle sconosciute.
- Nuova migrazione: non c'e' `alembic.ini`: generare con la config di `migrate.alembic_config` (`script_location` = questa cartella); ogni revisione deve avere `downgrade` (i test fanno andata e ritorno) e dare lo stesso schema di `db init`.
- Convenzione: istanti con `UTCDateTime` (PostgreSQL con fuso); JSON con `server_default` (`'{}'`/`'[]'`); `batch_alter_table` per SQLite.
- Anomalia da verificare: le revisioni 29, 30, 31 usano `down_revision = "..."` (virgolette doppie, senza annotazione di tipo) invece dello stile generato.

## Persistenza
Tabella alembic standard `alembic_version`. Modelli: `account/models.py`, `character/models.py`, `messages/models.py`, `zone/room/models.py`, piu' `model_module` delle estensioni.

## Test
`tests/test_db_migrations.py` (catena completa vs `db init`, SQLite o PostgreSQL), `test_ext_migrations.py` (42/43), `test_database.py`, `test_core_extras_boundary.py`, helper `tests/testdb.py`.

## Collegamenti
`/modules/extension-api.md`, `/modules/tests.md`, `docs/backup.md`, `docs/test.md`, `docs/gestione-server.md`.

[^src]: letti `migrations/env.py`, `migrations/versions/*.py` (intestazioni, op.*), `database/migrate.py`, `database/registry.py`.
