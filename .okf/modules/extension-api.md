---
type: Module
title: API per le estensioni, hook e registri
description: "pachimud.api, hooks.py, extensions.py, registries.py, common/registry.py: punti di estensione Python e loro ciclo di vita"
tags: [extensions, api, registry, hooks]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/api.py
---
# API per le estensioni, hook e registri

## Scopo
Un'estensione Python e' un modulo/pacchetto che, importato, si registra con i decoratori di `pachimud.api` (facciata stabile: il resto del motore puo' cambiare).
Elenco in `extensions:` di `pachimud.yaml` (`modulo` o `percorso:modulo`) e/o entry point `pachimud.extensions`. `src/pachimud/legacy/` e' vuota (solo `__pycache__`): niente codice.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `api.py` | ri-esporta decoratori/helper e i tipi (`Creature`, `Character`, `Mob`, `Object`, `Room`, `LoaderSkill`); `__all__` e' il contratto; il pacchetto e' tipizzato (`py.typed`) e `examples/` e' controllato da pyright | `tell`, `echo_room`, `heal`, `gmcp_package` (registra anche la route `<name>.Get`), `isolated_registries` |
| `hooks.py` | registri e regole generiche del nucleo per le estensioni | vedi tabella registri, `ZoneFile`, `pvp_error`, `death_no_hole`, `death_saved`, `quit_block` |
| `extensions.py` | caricamento/ricarica | `load_extensions`, `definitions_paths`, `reload_extensions`, `module_names`, `ENTRY_POINT_GROUP="pachimud.extensions"` |
| `registries.py` | operazioni su tutti i registri | `snapshot`, `restore`, `unregister_module`, `isolated` |
| `common/registry.py` | classe base | `Registry[K,V]` (dict), `REGISTRIES`, `key_of`, `module_of`, `in_module` |

## Registri (nome in `REGISTRIES`, chiave, dove)
| registro | decoratore/API | file |
|---|---|---|
| `command` (`COMMANDS`), `command_interceptor` | `@command`, `@async_command`, `command_interceptor`; sottoclasse con alias e gruppi | `command/registry.py` |
| `spell_handler`, `object_handler` | `@spell_handler(id)`, `@object_handler` | `skill/handlers.py` |
| `breath_weapon` | `breath_weapon` | `fight/breath.py` |
| `shop_handler` | `shop_handler` | `shop/handlers.py` |
| `mob_special`, `object_special`, `room_special` (3 registri) | `@mob_special(nome)`... | `spec/registry.py` |
| `event` (ascoltatori per evento) | `on_event` = `weather.events.subscribe` (`startup`, `second`, `hour`, `week`, `kill`, `death`, `login`...) | `weather/events.py` |
| `trigger_condition`, `trigger_action` | `trigger_condition`, `trigger_action` | `trigger/registry.py` |
| `mob_field`, `object_field` | campo YAML in piu' (`Mob.ext`, `proto.ext`), `unregister_*_field` | `mob/schema/extra_fields.py`, `object/schema/extra_fields.py` |
| `pvp_allowed`, `death_rule`, `death_save`, `quit_blocker`, `spell_blocker`, `aggression_spare`, `take_refusal` | regole `fn(...)->bool/chiave`, chiave = `modulo.nome` (`Registry.add`) | `hooks.py` |
| `prompt_token(letter)`, `vitals_field`, `gmcp_package(name)` | lettere del prompt, campi di `Char.Vitals`, pacchetti GMCP (solo client italiano) | `hooks.py` |
| `zone_file(prefix, model, check, schema_name, provides_rooms)`, `zone_loader`, `room_view`, `area_info` | file di zona in piu', lettura al caricamento, righe nella stanza, risposta di `area info` | `hooks.py` |
| `character_state(name, model)`, `model_module(name)`, `character_deleter` | stato per personaggio in `ext_<name>` (`ch.ext[name]`, `CharacterExt`, `ext_of`), moduli con tabelle proprie, pulizia alla cancellazione | `hooks.py`, `database/ext_state.py`, `character/ext_state.py` |
Helper non-registro in `api`: `find_item`, `find_character`, `group_mates`, `IMPLEMENTOR`, `get_character_target`, `roll`, `saves_spell`, `damage`, `apply_affect`/`revert_affect`, `responsible`, `vanish`, `requires_level`.

## Flussi e invarianti
- Un `Registry` si iscrive da se' in `REGISTRIES` alla creazione; stessa chiave = sostituzione (la ricarica non duplica). `add(fn)` usa chiave `modulo.qualname`.
- `registries.py` importa i moduli con registro **in un ordine fisso** (non cambiarlo: l'ordine dei registri e' pinnato dagli snapshot). Nuovo registro: basta `Registry("nome")`, nessuna modifica li'.
- `snapshot()` fa prima `_load_builtin()` (`discover_commands`, `load_builtin_handlers`); `isolated()` (test): a fine blocco toglie le voci nuove di codice non `pachimud.*` e rimette quelle sostituite.
- `unregister_module(prefix)` toglie le voci il cui `__module__` (o `__name__` per i moduli) sta sotto `prefix`; `ZoneFile.__post_init__` imposta `__module__` per questo scopo.
- `_CharacterStates.remove` toglie anche la tabella da `Base.metadata`; `character_state` esige `__tablename__ == "ext_<name>"` (ValueError).
- **Caricamento**: `load_extensions` importa e chiama `register()` se esiste (anche l'entry point puo' essere una funzione); import fallito = eccezione (meglio non partire). `definitions_paths` raccoglie `definitions_path` (cartella, lista o funzione) dei moduli: entrano in `PachimudConfig.definition_roots` dopo il pacchetto e prima di `definition_path`/`extra_definition_paths`.
- **Ricarica a caldo** `reload_extensions`: snapshot, `unregister_module`, rimozione da `sys.modules`, reimport; su errore `restore` + ripristino moduli. Non ricarica `MODEL_MODULES` ne' i moduli di PachiMud; i personaggi vivi tengono le vecchie classi.
- Regole `hooks`: `pvp_error` (PKILL vietato salvo stanze `ARENA` o regola `pvp_allowed`; chiave `fight.pvp.no_pkill`), `death_no_hole` (regole poi arena), `death_saved` (solo `Character` con `player`), `quit_block`. Tutte iterano su `list(REGISTRY.values())`.
- `api.tell` avvisa una sola volta (`_WARNED`) se la skill non ha il messaggio; `validate` fa lo stesso su chiavi fisse (`handler-message-missing`).
- Confine: il nucleo non importa `pachimud.extras` (test `test_core_extras_boundary.py`). Le estensioni di serie sono in `src/pachimud/extras/` (elencate in `pachimud.yaml.example`): `/modules/extras-overview.md`.

## Persistenza
`MODEL_MODULES` e `CHARACTER_STATES` alimentano `db init|upgrade|copy` e alembic (`database/registry.py`, `database/migrate.py`).

## Test
`tests/test_registries.py` (unregister, isolated), `test_registry_equivalence.py` + `registry_snapshot.py` + `tests/data/registries_core.json.gz`/`registries_all.json.gz`, `test_extensions.py`, `test_ext_state.py` (integration), `test_core_extras_boundary.py`, `test_example_pack.py`.

## Collegamenti
`/modules/extras-overview.md`, `/modules/content.md`, `/modules/migrations.md`, `/modules/command-core.md`, `/features/gmcp-italian.md`, `/features/triggers.md`; `docs/estendere.md`, `docs/estensioni-opzionali.md`.

[^src]: letti `api.py`, `hooks.py`, `extensions.py`, `registries.py`, `common/registry.py`, `config/schema/pachimud.py::definition_roots`, grep dei `Registry("...")`.
