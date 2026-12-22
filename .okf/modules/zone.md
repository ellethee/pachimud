---
type: Module
title: Zone, stanze e reset
description: "Caricamento pigro di zone e stanze da YAML, reset periodici, correnti/teletrasporti, SAVE_ROOM, editor redit; in src/pachimud/zone/"
tags: [zone, room, reset, world]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/zone/manager.py
---
# Zone, stanze e reset

**Scopo**: `zone/` tiene il mondo: legge `zone.yaml`, `room*.yaml`, `reset*.yaml` da ogni radice in `cfg.definition_roots` (sotto `zones/`), crea `Zone` e `Room`, le ripopola ogni tanto. Le zone si caricano **a richiesta** (alla prima richiesta di una stanza del loro intervallo di vnum).[^src]

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `zone/manager.py` | tutto il ciclo di vita del mondo | `ZoneManager` (BaseManager), `repop_roll`, `reset_zone`, `reload_zone`, `update_steps` |
| `zone/zone.py` | dati della zona (dataclass frozen/slots) | `Zone`, `ZoneReset`, `ZoneResetMob/Object/ObjectInventory/Door/Content` |
| `zone/schema/loader_zone.py` | schema Pydantic di `zone.yaml` e `reset*.yaml` | `LoaderZone`, `LoaderResetFile`, `LoaderResetMob`... |
| `zone/room/room.py` | stanza viva | `Room` (`load_from_proto`, `show`, `show_exits`, `echo`, `enter`, `leave`), `Exit`, `can_see`, `seen_as`, `is_outside`, `VOID_ROOM`, `VOID_ROOM_ID=-1` |
| `zone/room/schema/loader_room.py` | schema delle stanze | `RoomProto`, `RoomExitProto`, `RoomCurrent`, `RoomTeleport`, `LoaderRoomsFile` |
| `zone/room/enums.py`, `flag_helpers.py` | `SectorType`, `Direction` (`opposite`), `DoorFlag`; `room_has_flag`, `canonical_flag` | |
| `zone/room/saved.py`, `models.py` | stanze `SAVE_ROOM` | `RoomObjectStore` (`load/snapshot/restore/save`, `balance.objects.max_saved_per_room` (50)), `RoomObjects` |
| `zone/flow.py` | correnti d'acqua e teletrasporti | `flow_tick`, `push_current`, `teleport` |
| `zone/lazy_rooms.py` | dict di stanze con fornitori | `LazyRooms` (`providers`, `ext`) |
| `zone/pathfinding.py` | BFS fra stanze | `find_path` (usato da `command/track.py`) |
| `zone/editor.py` | scrittura YAML di `redit` | `edit_room`, `create_room`, `free_vnum`, `save`, `EditError` |
| `zone/enums.py` | `ZoneResetMode` (NEVER/EMPTY/ALWAYS) | |
| `zone/room/manager.py` | `RoomManager` e' solo un segnaposto: usare `ZoneManager` | |

## Flussi e invarianti
- **Accesso**: `ZoneManager.get(vnum)` -> se la stanza non e' in `rooms` chiama `load_zone_by_room` -> cerca la zona con `bottom_vnum <= vnum <= top_vnum` (non `prototypes_only`) -> `load_zone`. Se non esiste torna `VOID_ROOM` con warning. Un errore di caricamento svuota la zona e si riprova al prossimo accesso.
- **Uscite**: `Exit.target_room` carica la zona di arrivo solo se nella stanza di partenza c'e' un giocatore (uscite visibili, `max_level`, terreno); per mob, pathfinding e simili una zona non caricata resta `None`.
- **`load_zones`** (all'avvio): legge tutti i `zone.yaml`; `enabled: false` in uno strato successivo toglie la zona; `extends_zone: N` aggiunge la cartella a `Zone.extra_paths` (stanze/prototipi con stesso vnum sostituiscono, reset si sommano). `Zone.files(pattern)` elenca i file di una zona e delle sue estensioni. Poi `load_prototypes` per tutte (mob/oggetti senza stanze, servono agli inventari salvati).
- **`load_zone`**: stanze (+ `ZONE_LOADERS` delle estensioni) -> oggetti -> mob -> reset -> `_restore_saved_rooms` -> `reset_zone(first=True)`.
- **`count`** nei reset (mob, oggetti, inventario, `contains`): `load_zone_resets` e `_contents` ripetono la voce `count` volte, ogni copia con gli stessi tetti; `check_reset_limits` somma i `count`.
- **`reset_zone`** aggiunge solo cio' che manca (mai toglie): `_count_objects` una volta, poi `_reset_objects`, `_reset_mobs` (con inventario/`wear_slot`), `_reset_doors`; infine `engine.zone_event(... "init")` solo la prima volta e `"reset"`. Tetti: `max_existing` (mondo), `room_limit` (stanza), `repop_percent` (lista: probabilita' per la 1a, 2a... copia, l'ultima vale per le successive; vedi `repop_roll`). Contenitori annidati via `contains` (`_fill`).
- **Invecchiamento**: `Ticker.update_zones` (pulse `cfg.pulse_zone`) -> `update_steps` (generatore: cede dopo ogni reset). Eta' iniziali sfalsate (`vnum % lifespan_minutes`); tetto `performance.max_zone_resets_per_minute` (default 10, 0 = nessuno); `EMPTY` aspetta se c'e' un giocatore (non mob) nella zona.
- **`reload_zone`** (ricarica a caldo): rilegge YAML, ripristina lo stato precedente se un file e' invalido, ricopia i giocatori nelle nuove stanze, `refresh_triggers`, poi invalida cache di `quests`, `programs`, `transports` ed emette `zone_reload` (`weather.events.emit`).
- `Room.zone_id` e' il vnum della zona (impostato in `load_zone_rooms`: serve a `STAY_ZONE`, `scan`, `track`).
- **Flow**: `Ticker.flow` ogni pulse chiama `flow_tick`: stanze con `current` (spinta ogni `speed` pulse nella `direction`, salta chi vola/combatte/e' in sella/immortale; muove anche gli oggetti) o `teleport` (`time`, `random_time`, `countdown` ogni `balance.zone.countdown_step` (15) pulse, `no_mob`, `no_objects`, `look`). Una stanza che lancia un'eccezione non ferma le altre.
- **SAVE_ROOM**: `RoomObjectStore` (`srv.room_store`, caricato in `pachimud_server` prima delle zone, salvato nel salvataggio periodico) tiene `cache[vnum]` = `Object.to_json` (max 50); `restore` prima del reset.
- `Room.show` chiama le funzioni `ROOM_VIEWS` (le estensioni, es. la mappa wild, aggiungono righe dopo il nome); `Room.ext["wild"]` e `LazyRooms.providers` sono i ganci della wild.
- Flag stanza: `IMPLIES` di `tables/flags.yaml` aggiunge i flag impliciti in `load_from_proto`.
- `redit`: `zone/editor.py` modifica i YAML con ruamel in round-trip, valida con `LoaderRoomsFile`, lascia `<file>.bak`; il chiamante poi fa `reload_zone`. File nuovo: `NEW_FILE = "rooms.yaml"`. Dettagli utente in `/features/room-editor.md`.

## Punti di estensione
`@zone_loader` (`hooks.ZONE_LOADERS`: `fn(zone, manager)`), `@room_view` (`ROOM_VIEWS`), `LazyRooms.providers`, `Room.ext`, `extends_zone`/`enabled` nei `zone.yaml`, trigger di stanza (`Room.triggers`, `trigger_vars`), `Room.spec`.

## Persistenza
Tabella `room_objects` (`RoomObjects`: `room_vnum` PK, `objects` JSON list). Zone/stanze/reset: solo YAML.

## Test
`tests/test_reset_counts.py`, `test_repop.py`, `test_reset_schema.py`, `test_zone_params.py`, `test_flow.py`, `test_save_room.py`, `test_redit.py`, `test_zonecheck.py`, `test_layers.py`, `test_room_listing.py`, `test_room_message_composition.py`, `test_tick.py`, `test_track.py`.

## Collegamenti
`/modules/object.md`, `/modules/mob.md`, `/modules/trigger.md`, `/modules/weather.md`, `/modules/server.md` (Ticker), `/features/room-editor.md`, `/features/mazes.md`; `docs/contenuti.md`, `docs/editor-stanze.md`, `docs/wild.md`, `docs/prestazioni.md`.

[^src]: zone/manager.py, zone/zone.py, zone/flow.py, zone/lazy_rooms.py, zone/editor.py, zone/pathfinding.py, zone/room/{room,saved,models,manager,enums}.py, zone/schema/loader_zone.py, zone/room/schema/loader_room.py (lettura mirata), server/tick.py
