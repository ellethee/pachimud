---
type: Module
title: "Estensione wild"
description: "Wilderness: blocchi di celle create su richiesta da wild*.yaml, mappa, GMCP Wild.Info; in src/pachimud/extras/wild"
tags: [extras,wild,zone]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/wild/__init__.py
---
# Estensione wild

**Scopo.** Wilderness a griglia (manuale 1.3.2, 14.2, 5.17): blocchi di celle descritti in `wild*.yaml` dentro una zona; le celle diventano stanze solo quando qualcuno le richiede, con mappa a caratteri nella stanza, mob casuali per terreno e comandi di orientamento. Attivare con `extensions: [pachimud.extras.wild]`; convenzioni: `/modules/extras-overview.md`. Guida contenuti: `docs/wild.md`. Nessuna tabella e nessun `extension_settings`.[^src]

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: importa `commands`, chiama `setup()` | |
| `setup.py` | agganci | `@zone_loader load_zone_wild`, `@room_view wild_map`, `@area_info wild_area_info`, `zone_file("wild", LoaderWildFile, check_wild, provides_rooms=True)`, `gmcp_package("Wild.Info")`, `on_event("hour", spawn_wild)` |
| `schema.py` | YAML | `LoaderWildFile` (`blocks`), `LoaderWildBlock` (`block` numero, `name`, `terrains` {simbolo: `WildTerrain`}, `rows`, `links`, `neighbors` N/E/S/O), `WildTerrain` (`name`, `description`, `sector_type`, `flags`, `spawns`), `WildSpawn` (`mob`, `max`), `WildLink` (`x`,`y`,`direction`,`target_vnum`); costanti `BLOCK_SIZE`=100000, `MAX_SIDE`=50, `RESERVED`="@X " |
| `blocks.py` | runtime | `WildBlock` (`vnum`, `cell`, `locate`, `symbol`, `render`, `info`, `areas_near`, `links`), `WildCells` (fornitore di `LazyRooms`, in `manager.rooms.ext["wild"]`), `cells_of(rooms)`, `STEPS`, `DIAGONALS`, `SECTOR_SIDE`=10, `VIEW_RADIUS`=(6,3), `VIEW_RADIUS_WIDE`=(12,6) |
| `query.py` | domande per comandi/mappa/GMCP | `block_of(room)`, `view_radius(ch)`, `neighbours`, `gmcp_info` |
| `spawn.py` | mob casuali | `spawn_block`, `spawn_wild`, chiave `Mob.ext["wild_block"]` |
| `commands.py` | `location` (`posizione`), `surroundings` (`dintorni`), `wildlink` (`ingressowild`, livello 53 da YAML) | `_wild_file` |
| `check.py` | `check_wild` per `validate` | `wild-duplicate`, `wild-range`, `wild-vnum-collision`, `wild-flag-unknown`, `wild-link-target-missing`, `wild-neighbor-missing`, `wild-spawn-mob-missing`, `wild-neighbor-one-way`, `wild-link-no-return`, `wild-no-links` |
| `definitions/commands/wild.yaml` | `wildlink: {min_level: 53}` e le quattro diagonali `northeast/northwest/southeast/southwest` (`type: move`, gruppo `wild`, alias `ne`,`nw`/`no`,`se`,`sw`/`so`) | |

## Flussi e invarianti
- **Vnum di cella**: `BLOCK_SIZE` per blocco; `WildBlock.vnum(x, y)` e `cell(vnum)` convertono; `check_wild` segnala celle fuori dai vnum della zona o in collisione con stanze normali. `provides_rooms=True` dice a `validate` che le celle sono stanze valide.
- **Caricamento**: `load_zone_wild` legge tutti i `wild*.yaml` (`rglob`) dei percorsi della zona, crea un `WildBlock` per blocco e chiede subito solo le celle d'ingresso (`block.links`): cosi' la zona risulta caricata; le altre nascono al primo accesso.
- **Stanza di wild**: `room.ext["wild"] = (numero, x, y)`; `block_of` la ritrova. Le diagonali sono `Room.extra_exits` solo fra celle; i quattro comandi diagonali sono mossa solo in wilderness.
- **Mappa**: `wild_map` ritorna `block.render(x, y, view_radius(ch))`; con la preferenza `senzagrafica` (`is_on`) al suo posto testo con posizione e dintorni e avviso di entrata/uscita (`critter._in_wild`). Visuale ampliata se l'account ha l'obiettivo di profilo `avventuriero` (`objectives.service`).
- **Spawn**: ogni ora-mud `spawn_wild` riporta ogni terreno a `spawn.max` mob (contati per `(blocco, vnum)`), in celle a caso del terreno, mai sugli ingressi; il mob ha `home_vnum` = la cella.
- `WildTerrain.sector_type` e `flags` si validano contro gli enum del nucleo; nel nucleo restano razza `wild_elf`, flag mob `STAY_SECTOR`, settore `ROAD`. Esempio: `examples/wild/`.
- GMCP `Wild.Info`: `{in_wild, sector?, cell?}` (solo `in_wild: false` fuori dalla wild).

## Test
`tests/test_extra_wild.py`.

## Collegamenti
`/modules/zone.md`, `/modules/extras-overview.md`, `/modules/server-gmcp.md`, `docs/wild.md`.

[^src]: extras/wild/{__init__,setup,schema,blocks,query,spawn,commands,check}.py, definitions/commands/wild.yaml
