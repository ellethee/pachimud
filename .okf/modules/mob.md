---
type: Module
title: Mob e comportamento dei mob vivi
description: "Prototipi LoaderMob, istanza Mob (Creature), giro dei mob vivi (vagare, inseguire, raccogliere, aiutare, aggressione); in src/pachimud/mob/"
tags: [mob, ai, behavior]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/mob/behavior.py
---
# Mob e comportamento dei mob vivi

**Scopo**: `mob/` carica i prototipi dei mob da `mob*.yaml`, crea le istanze (`Mob`, sottoclasse di `Creature`) e fa "vivere" i mob a ogni giro (`behavior.py`). Il combattimento e' in `fight/`, le procedure speciali in `spec/`, i trigger in `trigger/`.[^src]

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `mob/schema/loader_mob.py` | schema YAML | `LoaderMob`, `LoaderMobsFile`, `MobNoise` (`near`/`far`/`chance`); extra ammessi solo se registrati in `MOB_FIELDS` (validatore `after`) |
| `mob/schema/extra_fields.py` | campi YAML delle estensioni | `MOB_FIELDS`, `mob_field(name, model)`, `unregister_mob_field` |
| `mob/mob.py` | istanza | `Mob(Creature)`, `Mob.from_proto` (tira i PF dal `hp_dice`, copia le liste, `permanent_affects`, `ext` dai campi registrati) |
| `mob/manager.py` | registro | `MobManager` (`mobs`, `mobs_protos`, `load_zone_mobs`, `get_new_instance`, `get_next_instance_id`) |
| `mob/extract.py` | uscita senza morte | `extract_mob` (cavalcatura rimandata, mercenario congedato) |
| `mob/behavior.py` | il giro dei mob | `alive_steps`/`alive_tick`, `_live`, `wander`, `home_return`, `chase`/`start_hunt`/`stop_hunt`, `scavenge`, `assist`, `guardian`, `better_weapon`, `noise`, `aggression_targets`, `is_free`, `is_fixture`, `has`, `settings` |

## Flussi e invarianti
- **Creazione**: `MobManager.get_new_instance(vnum)` -> `Mob.from_proto` -> se `race_id` non esiste piu' ripiega su `human` (o la prima) con warning -> `ensure_body(razza, classi)` -> id istanza -> `mobs[instance_id]`. Torna `None` se il prototipo non c'e' (diverso da `ObjectManager.get_new_instance`, che solleva).
- **Dati del prototipo copiati sull'istanza**: `shop`/`stable` (deep copy), `triggers`, `quest_ids`, `is_banker`/`postmaster`/`receptionist`, `teaches_*`, `spec`, `breath` (se vuoto, derivato da `spec` via `BREATH_ALIASES`), resistenze `immunity/resistance/vulnerability`, `weapon_immunity`. Dopo `reload_zone`, `ZoneManager.refresh_triggers` ricopia i `triggers` dai prototipi.
- **`Mob.home_vnum`** = stanza del reset; un `SENTINEL` spostato ci torna (`home_return`). `Mob.zone_id` e `Mob.fired_triggers` (indici `hitprcnt` scattati nel combattimento, azzerati a fine combattimento in `_live`).
- **Chi chiama il giro**: `Ticker.mobiles` (pulse `pulse_mobile`) -> `fight/combat.py::mobile_activity_async` -> `alive_steps(srv)` (generatore, cede ogni `YIELD_EVERY=500` mob) piu' aggressione (`aggression_targets`, con `AGGRESSION_SPARES` delle estensioni).
- **`alive_steps`** per pulse: `engine.new_pulse`, `engine.world_random` (trigger `random` di stanze/oggetti), `engine.run_delayed` (`mpdelay`), `spec.pulse` (spec di stanze/oggetti), poi per ogni mob `_live` (eccezioni loggate, non fermano gli altri).
- **`_live`** nell'ordine: in combattimento -> `_flee_in_fear` (AFRAID, `afraid_levels`), `spec.run("mob", mob, "fight")`, `better_weapon`. Se libero (`is_free`: sveglio, non combatte, non `switch`ato, non in sella/cavalcato, non `CHARM`, non `charging`): paura/`chase`, `noise`, trigger `random`, `spec.run(..., "pulse")`, `guardian`/`assist`, (se `sleep_empty_zones` e zona senza giocatori: stop), `home_return` dopo inseguimento, `scavenge`, `wander`, `home_return`.
- **Scelte volute** (docstring del modulo): i mob fissi (`is_fixture`: negozianti, banchieri, postini, locandieri, maestri, `GUILDMASTER`) non vagano mai anche senza `SENTINEL`; nessun mob attraversa porte chiuse; `SCAVENGER` non frugano nei cadaveri e non raccolgono in stanze `PEACEFUL`.
- **Inseguimento**: `start_hunt` imposta `quarry`/`hunt_steps`/`hunt_rounds`; `chase` usa `zone.pathfinding.find_path` (profondita' `balance.mobs.home_search_depth` (1000)); `mobs.hunting` in `off|flag|aggressive|all`.
- **Flag canonici**: `_canonical` (lru_cache) risolve alias da `content.flags.ALIASES`; la cache si svuota quando si ricarica il catalogo.
- **Config** (`MobsConfig`, sezione `mobs:` di `pachimud.yaml`, interruttori): `alive`, `wander`, `home_return`, `scavenge`, `assist`, `better_weapon`, `hunting`, `hunt_distance`, `hunt_ticks`, `afraid_levels`, `sleep_empty_zones`. Un test usa `settings(srv)` che torna il default se il server non ha config.

## Punti di estensione
`mob_field` (campi YAML aggiuntivi, finiscono in `Mob.ext`), `@aggression_spare` (`hooks.AGGRESSION_SPARES`), `spec` (`/modules/spec.md`), trigger del mob (`/modules/trigger.md`), flag mob in `definitions/tables/flags.yaml`.

## Persistenza
Nessuna per i mob normali (si ricreano dai reset). Cavalcature/mercenari: `/modules/mount.md`, `/features/mercenaries.md`.

## Test
`tests/test_mob_alive.py`, `test_extended_mobs.py`, `command_behavior_snapshot.py`, `test_reset_counts.py`, `test_trigger.py`.

## Collegamenti
`/modules/zone.md`, `/modules/trigger.md`, `/modules/shop.md`, `/modules/mount.md`, `/modules/fight.md`, `/modules/spec.md`, `/modules/character.md`; `docs/mob-vivi.md`, `docs/contenuti.md`.

[^src]: mob/mob.py, manager.py, extract.py, behavior.py, schema/loader_mob.py, schema/extra_fields.py, config/schema/pachimud.py::MobsConfig, fight/combat.py (chiamante), server/tick.py
