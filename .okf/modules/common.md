---
type: Module
title: "Common: Registry e helper condivisi"
description: "Registry (base di ogni punto di estensione) e helper (target, dadi, task, aree, testi, numeri); in src/pachimud/common/."
tags: [common, registry, helpers]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/common/
---
# Common: Registry e helper condivisi

## Scopo
`common/` non importa il resto del gioco (salvo `target.py`): contiene il `Registry` su cui poggiano **tutti** i punti di estensione e piccoli helper.

## Registry (`common/registry.py`)
- `Registry[K, V](dict)`: `chiave -> voce`, nell'ordine di registrazione; la stessa chiave **sostituisce** (la ricarica di un'estensione non duplica). Alla creazione si iscrive in `REGISTRIES[name]`; un modulo ricaricato rimpiazza il suo registro allo stesso posto.
- Metodi: `register(key, value)`, `add(fn)` (decoratore: chiave `modulo.qualname` via `key_of`, per i registri di regole), `unregister(key)`, `remove(key)` (le sottoclassi tolgono anche cio' che dipende dalla voce), `snapshot()`/`restore(saved)`, `unregister_module(prefix)`, `revert(saved)`.
- Funzioni: `key_of`, `module_of` (modulo di funzione/classe; per un modulo registrato con `model_module` il suo nome), `in_module`.
- `pachimud.registries` (`snapshot`, `restore`, `unregister_module`, contesto `isolated` -> `isolated_registries()` nell'API) lavora su `REGISTRIES` senza conoscere i singoli registri: **un registro nuovo non richiede modifiche** li'. `isolated` a fine blocco toglie le voci di codice non `pachimud` e rimette quelle sostituite; gli handler di serie restano.
- Sottoclassi di `Registry` (comandi con alias/gruppi, stati per personaggio, ascoltatori) sovrascrivono `remove`/`snapshot`/`restore` dove serve.
- Esempi di registri: `vitals_field`, `gmcp_package` (`hooks.py`), comandi, spec, handler di magie; elenco e uso in `docs/estendere.md` e `pachimud/api.py` (superficie pubblica per le estensioni).

## Helper (`common/helpers/`)
| file | simboli |
|---|---|
| `tasks.py` | `spawn(coro)`: task fire-and-forget con riferimento forte (set `_tasks`) e log dell'eccezione; usato dal GMCP in ingresso |
| `target.py` | risoluzione dei bersagli per i comandi: `get_character_target`, `get_object_target`, `get_carried_target`, `get_take_target/get_drop_target/get_put_target`, `get_exit_target`, `get_look_target`, `get_equipped_target`, `get_object_extra`, `get_room_extra`, `get_param`, tuple `TakeTarget`, `DropGold`, `LookMissing`, `LookInside` |
| `numbers.py` | `is_int`, `is_uint` |
| `online.py` | `online_characters(srv)`, `find_online(srv, nome, prefix=)`: i giocatori collegati (anche per i finti dei test: basta `srv.pcs`) |
| `online.py` (cont.) | `clan_of`, `members_online(srv, tag)`, `send_to_room(ch, vnum)`: il clan, i suoi membri connessi, lo spostamento fuori dal combattimento |
| `dice.py` | `parse_dice`, `roll` |
| `enum_helpers.py` | `get_orred_flag`, `validate_enum_name` |
| `stats_helper.py` | `generate_stats` (tiro dei punteggi) |
| `area.py` | `AreaName`, `area_from_filename`, `filename_for_area` (`rooms_<area>.yaml`) |
| `texts.py` | `read_text(roots, name, lang, default)`: `texts/<nome>.<lingua>.txt`, poi lingua predefinita, poi `<nome>.txt`; lo strato piu' in fondo vince |

## Test
`tests/test_registries.py`, `test_registry_equivalence.py`, `registry_snapshot.py` (fotografia di confronto), `test_extensions.py`.

## Collegamenti
`/modules/server.md`, `/modules/command-core.md`, `/modules/skill.md`; `docs/estendere.md`.

[^src]: letti: `common/registry.py`, `common/helpers/*.py` (firme), `registries.py` (intestazione), `hooks.py` (registri), `api.py` (intestazione).
