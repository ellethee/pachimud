---
type: Module
title: Persistenza del personaggio
description: "PlayerCharacter, salvataggio dirty/atomico, link_for_save, stati delle estensioni (Character.ext) in character/models.py, character.py, ext_state.py"
tags: [character, persistence, database]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/character/
---
# Persistenza del personaggio

**Scopo.** Come un `Character` (dataclass in memoria) diventa una riga `player_character` e torna indietro, e come si salva senza perdere o duplicare
oggetti/monete. DB di lavoro PostgreSQL (SQLite solo backup/test): `docs/backup.md`, `docs/test.md`.

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `character/models.py` | modello ORM `PlayerCharacter` (`player_character`) con classmethod di accesso | `PlayerCharacter.get_by_name/name_taken/delete_by_name/get_by_account_id/create` |
| `character/character.py` | mapping riga <-> dominio, salvataggio | `Character.load_from_db_and_create`, `save_to_db`, `save_if_dirty`, `link_for_save`, `inventory_to_json`, `load_inventory`, `safe_box_to_json`, `load_safe_box`, `_PERSISTED_COLLECTIONS` |
| `database/syncable_class.py` | base `Syncable`: `_from_row`/`_to_row`, `fetch_row`/`fill_row`/`write_row`, `field_converters`/`field_unconverters` | `Syncable` |
| `character/ext_state.py` | stato per personaggio delle estensioni | `ExtStates` (dict nome -> riga), `ext_of` |
| `hooks.py` | registrazione degli stati e dei cancellatori | `character_state(name, model)`, `CHARACTER_STATES`, `character_deleter`, `CHARACTER_DELETERS` |

## Colonne di `player_character` (per gruppo)
- Identita': `id`, `account_id` (FK `account.id`), `name` (unico, indice), `sex` (int enum), `class_id`, `race_id`, `class_levels` (JSON `{classe: livello}`), `level`, `experience`.
- Punti e corpo: `hit_points_*`, `mana_*`, `move_*`, sei statistiche, `height`, `weight`, `alignment`, `position`, `hunger`, `thirst`, `drunk`, `played_seconds`.
- Abilita': `known_skill_ids`, `skill_percentages`, `practices`, `spellbook`, `speaks`, `preferences`, `aliases`, `prompt`, `title`, `description`, `layout` (Config.Layout GMCP).
- Effetti: `affects`, `affect_mods`, `poison_ticks`, `poison_strength`, `wimpy_level`, `is_player_killer`.
- Inventario: `inventory` (JSON: oggetti trasportati + indossati con chiave `worn` = nome `ObjectWearPosition`), `safe_box` (JSON nullable, cassetta di banca),
  `gold`, `bank_gold`, `transfer_day`, `transfer_count`, `rented_at`, `rent_cost`.
- Quest/obiettivi/estensioni: `active_quest_ids`, `completed_quest_ids`, `quest_progress`, `quest_points`, `quests`, `missions`, `trigger_vars`, `personal_mounts`, `hometown`.
- Tempi: `created_at`, `last_played_at`.
- Non persistiti: `current_stats`, `clan_id`/`clan_social`/`clan_military`/`clan_title`/`clan_captain` (verita' nella tabella `clan_member`, caricati all'ingresso in gioco),
  `active_mount`, `hunting`, `afk`, `hidden`, `last_teller`, `hated`, `cooldowns`.

## Flussi e invarianti
- **Caricamento**: `Character.load_from_db_and_create(cond)` -> `_from_row` -> hook: `load_inventory` + `load_safe_box` (le voci con vnum sconosciuto o `worn` non valido vanno in `kept_items`
  e si risalvano: mai scartate) -> `reset_for_login` (in piedi, via `SLEEP`) -> `ext.load`. Gli oggetti nascono da `object_manager.objects_protos` con `instance_id` nuovo, fuori dal registro dei reset.
- **Dirty tracking**: `__setattr__` imposta `dirty` a ogni assegnazione; le modifiche in place a liste/dict di `_PERSISTED_COLLECTIONS` (e a inventario/cassetta) si vedono confrontando `_collections_state()`
  (deepcopy) con `_saved_collections`. **Una nuova colonna JSON mutabile va aggiunta a `_PERSISTED_COLLECTIONS`**, altrimenti `save_if_dirty` non vede i cambi in place.
- **`save_if_dirty`** (chiamata da `server/tick.py` periodico con timeout `perf.save_timeout`, dal logout e dall'arresto): azzera `dirty` *prima* di scrivere (un cambio durante l'attesa non si perde) e lo rimette `True` se fallisce;
  se non e' sporco salva solo le tabelle `ext_*` cambiate (`ExtStates.save`).
- **`save_to_db`**: un salvataggio alla volta per personaggio (`_save_lock`); riga e stati delle estensioni cambiati vanno in **una sola transazione** (`write_row(on_copied=ext.capture)`: copia
  riga e stati nello stesso istante, senza `await`). Aggiorna `METRICS.saves/save_failures/last_save`.
- **`link_for_save(other)`**: chiamata da chi muove oggetti/monete fra due giocatori (`command/actions_objects.py` give, `extras/market/service.py`, `extras/challenge/service.py`).
  Finche' non sono salvati insieme ogni salvataggio dell'uno scrive anche l'altro (`_save_group` chiusura transitiva, lock presi in ordine fisso `sorted(key=id)`, `_save_linked` una transazione): oro/oggetto sono in un posto solo anche dopo un crash.
  Se la scrittura fallisce i legami tornano. Test: `tests/integration/test_transfer_atomic.py`.
- **Tetto contatori**: `gold`, `bank_gold`, `experience`, `quest_points` limitati a `0..2**31-1` da `Character.__setattr__` (`cap_counter` logga il taglio).
- **Stato delle estensioni**: `ch.ext["nome"]` = riga del modello registrato con `hooks.character_state(name, model)` (tabella obbligatoria `ext_<name>`, colonna `character_id`).
  Se manca la riga nasce coi default (`__missing__`) e si salva solo se diversa dallo snapshot (`changed`/`capture`); `KeyError` se l'estensione e' spenta; `ext_of(ch, name)` ritorna `None` per i mob.
  Gli snapshot sono copie profonde: i JSON modificati in place si notano.
- **Cancellazione**: `PlayerCharacter.delete_by_name` cancella la riga, chiama ogni `CHARACTER_DELETERS` (stessa sessione, nome minuscolo) e cancella le `mail_message` del nome.
- Account e personaggi: `PlayerCharacter.account` <-> `Account.characters` ([/modules/account.md](/modules/account.md)).

## Punti di estensione
`hooks.character_state`, `hooks.character_deleter`, `hooks.model_module` (tabelle proprie dell'estensione per `db init|upgrade|copy`), `Character.field_converters/field_unconverters` per colonne con forma diversa dal dominio.
Migrazioni: `src/pachimud/migrations` (alembic); test in `tests/test_db_migrations.py`, `tests/test_ext_migrations.py`.

## Test
`tests/test_database.py`, `test_db_migrations.py`, `test_ext_migrations.py`, `test_example_pack.py` (`ExtStates`), `tests/integration/test_transfer_atomic.py`, `test_save_room.py`, `test_login.py`, `test_metrics.py`.

## Collegamenti
[/modules/character.md](/modules/character.md), [/modules/account.md](/modules/account.md), [/modules/messages.md](/modules/messages.md), [/modules/database.md](/modules/database.md), [/modules/server.md](/modules/server.md).
Docs: `docs/backup.md`, `docs/test.md`, `docs/estendere.md`.

[^src]: character/models.py, character/character.py, character/ext_state.py, database/syncable_class.py (firme), hooks.py (stati e cancellatori), server/tick.py (salvataggio periodico).
