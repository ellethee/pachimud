---
type: Module
title: "Comandi: mondo (movimento, oggetti, negozi, banca)"
description: "Comandi di movimento, esplorazione, porte e contenitori, oggetti, equipaggiamento, negozio, banca, taverna, trasporti e cavalcature; src/pachimud/command."
tags: [command, world, movement, items, shop]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/command/
---
# Comandi: mondo

**Scopo**: i comandi con cui il giocatore si muove e agisce sul mondo fisico [^src]. Sono sottili: le regole stanno in pacchetti di dominio (`character/`, `shop/`, `transport/`, `mount/`, `object/`, `zone/`). Meccanismo comune in [command-core](/modules/command-core.md).

## File chiave

| file (GROUP) | ruolo | simboli |
|---|---|---|
| `movement.py` (movement) | passi, entrata/uscita, seguire, montare | `move`, `movement_cost`, `terrain_error`, `zone_access_error`, `cloud_fall`, `board`, `enter`, `exits`, `follow`, `unfollow`, `mount`, `unmount` |
| `position.py` (position) | `wake` (sit/stand/rest/sleep sono `type: position` in YAML) | `wake_cmd` |
| `explore.py` (explore) | `look`, `read`, `examine` | `look_inside`, `look_at`; target via `Thing`/`MaybeThing` |
| `explore_skills.py` (skills) | abilita' di esplorazione | `scan` (`spot`), `first aid`, `find food/water`, `spy`, `clear_path` |
| `area.py`, `weather.py`, `consider.py`, `track.py` (explore) | zone, `time`/`weather`, `consider`, `track` | `area`, `time_cmd`, `weather_cmd`, `consider_cmd`, `track_cmd`, `hunt_distance`, `follow_trace` (chiamata dal `look`) |
| `exits.py` (exits) | uscite speciali | `pull push lift turn twist dig cut` (`open_exit`), `climb` (`EX_CLIMB`) |
| `actions_doors_containers.py` (actions) | porte e contenitori | `open close lock unlock pick`, `get_door_target`, `has_key` (anche in `HOLD`); aprire cambia anche il lato opposto |
| `actions_objects.py` (actions) | oggetti | `take put drop give inventory` (`MultipleItem`, `MultipleCarried`, `MultiPutCarries`) |
| `equipment.py` (actions) | indossare, mangiare, bere | `wear wield hold remove equipment eat drink sip taste pour fill`, `gain_condition` (sazieta'/sete/ubriachezza 0-24), `show_equipment`, `_find` (importata da `mounts.py`) |
| `shop.py` (shop) | negozi | `buy sell list value`, interceptor `keeper_intercepts` (il negoziante rifiuta attacchi e magie); logica in `shop/keeper.py` |
| `bank.py` (bank) | banca, async | `deposit withdraw balance credit safebox statement` + `pay` (sync); `bank_cap`, `cannot_hold_wealth` (classi con `poverty_below`); stanze flag `BANK`; logica in `character/banking.py` |
| `tavern.py` (tavern) | taverna (flag `TAVERN`) | `menu meal treat`: il piatto del giorno e' un `FOOD` che `produces` il negoziante, prezzo `shop.buy_price` |
| `transport.py` (transport) | `route` a bordo | regole in `transport/service.py`; salire = `enter` (`movement.board`), scendere = `leave` (misc) |
| `mounts.py` (mounts) | cavalcature personali | `steed` (lista/chiamo/congedo/nome/colore/statistiche) e `tie`; regole in `mount/personal.py`, config `MountsConfig` |
| `reception.py` (reception) | locanda | `offer rent forcerent`, `receptionist_in_room` (mob con `receptionist: true`); conti in `character/rent.py` |

## Flussi e invarianti

- **`movement.move(character, direction)`** e' l'unico punto di movimento: i comandi direzionali sono `type: move` in `definitions/commands/movement.yaml` e importano `movement` in funzione (non in testa, per non alterare l'ordine di registrazione). Controlla uscita/porta, `terrain_error` (acqua profonda: barca/volo/branchie; aria: volo), `zone_access_error` (livello massimo della zona), costo (`movement_cost`), trappole (`object.trap.check_move`), seguaci, settore NUVOLA (`cloud_fall`: 3d6).
- `enter` prova in ordine: portale magico (`portal`), mezzo pubblico (`board`), uscita per direzione/parola (`Door`).
- `shop`, `tavern`, `mail`, `reception`, `bank` richiedono un mob/flag nella stanza: ogni modulo ha un `*_in_room`; senza, messaggio di errore da catalogo.
- Gli oggetti multipli (`take all`, `drop 3.spada`) passano da `TakeTarget`/`DropGold` (`common/helpers/target.py`): `drop all` da' un solo messaggio.
- `look` consulta prima `board_commands` (interceptor in boards) davanti a una bacheca; `look` chiama anche `track.follow_trace`.
- Banca: tetto 40000 monete per livello fino al 39; i monaci sotto il 40 non possono avere ricchezze (`cannot_hold_wealth`). `pay` paga un mob e fa scattare il trigger `bribe` (`engine.fire`), come `give monete`.
- Trappola: i comandi `async` (bank, mail) usano il DB; non chiamarli da codice sync.

## Punti di estensione
YAML `commands/movement.yaml|position.yaml|exits.yaml|shop.yaml|bank.yaml|tavern.yaml|transport.yaml|mounts.yaml|reception.yaml|actions.yaml` (alias, livelli, comandi dichiarati); `aliases.it.yaml` per i verbi italiani; flag stanza `BANK`/`TAVERN`; mob `receptionist`/`postmaster`; config `mounts`.

## Persistenza
Banca e cassetta di sicurezza: `character/banking.py` su `PlayerCharacter` (`character/models.py`); locanda: `character/rent.py`; cavalcature personali: `mount/` (vedi [mounts](/features/mounts.md)). I moduli di comando non toccano tabelle direttamente salvo `bank.py` (`PlayerCharacter`).

## Test
`test_movement.py`, `test_doors.py`, `test_equipment.py`, `test_shop.py`, `test_values_shop.py`, `test_bank.py`, `test_bank_extended.py`, `test_tavern.py`, `test_rent.py`, `test_mounts.py`, `test_mounts_db.py`, `test_track.py`, `test_explore_skills.py`, `test_extra_wild.py`.

## Collegamenti
[command-core](/modules/command-core.md), [mounts](/features/mounts.md), [mazes](/features/mazes.md), [zone](/modules/zone.md), [object](/modules/object.md), [shop](/modules/shop.md), [transport](/modules/transport.md); `docs/trasporti.md`, `docs/cavalcature.md`.

[^src]: movement.py, position.py, explore.py, explore_skills.py, area.py, weather.py, consider.py, track.py, exits.py, actions_doors_containers.py, actions_objects.py, equipment.py, shop.py, bank.py, tavern.py, transport.py, mounts.py, reception.py (docstring e firme), definitions/commands/movement.yaml.
