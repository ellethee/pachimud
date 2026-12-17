---
type: Module
title: "Estensione invasion: struttura del codice"
description: "Invasioni di zona: file, calendario, eventi, schema YAML, controlli validate; in src/pachimud/extras/invasion"
tags: [extras,invasion]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/invasion/__init__.py
---
# Estensione invasion (struttura)

**Scopo.** Cosa fa e come si gioca: `/features/invasions.md` e `docs/invasioni.md`. Qui solo il codice. Attivare con `extensions: [pachimud.extras.invasion]`; convenzioni: `/modules/extras-overview.md`.[^src]

## File chiave

| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: `character_state("invasion", InvasionState)`, `model_module`, `setup()` | |
| `setup.py` | agganci | `on_event("second", tick)`, `on_event("kill", on_kill)`, `on_event("zone_reload", invalidate)`, `aggression_spare(spares)`, `zone_file("invasion", LoaderInvasionsFile, check_invasions, schema_name="invasions")`, `gmcp_package("Invasion.Info")` |
| `schema.py` | YAML `invasion*.yaml` | `LoaderInvasionsFile` (`invasions`, `rewards`), `LoaderInvasion` (`id`, `name`, `entry_rooms`, `invaders`, `weight`, `duration_minutes` max `MAX_DURATION`=30, `siege_rooms`, `siege_threshold`), `LoaderInvader`, `LoaderReward` (`id`, `object`, `cost`) |
| `service.py` | calendario e eventi | `load_registry`, `registry(srv)`, `invalidate`, `config(srv)`, `plan_day`, `today`, `start`, `march`, `besieged`, `finish`, `award`, `on_kill`, `spares`, `is_spared`, `tick`, `report`, `gmcp_info`; dataclass `Invasion`, `Event`, `Registry`, `Day`; costanti `MAX_SCALPS`=10000, `KILLER_BONUS`=0.2, `SPARED_CATEGORIES`=("newbie","chump"), `MARCH_EVERY`=4 |
| `smith.py` | mastro fabbro | `quote`, `repair`, `eye_price`, `grant_eye`, `EYE="SMITH_EYE"` |
| `definitions/tables/specs.yaml` | la spec `fabbro`, solo marcatore (`implemented: true`, niente Python) | `fabbro` |
| `commands.py` | `invasions` (`invasioni`) con sottocomandi `info`, `stats`/`statistiche`, `list`/`lista`, `buy`/`compro`; `repair` (`ripara`), `eye` (`occhio`) | `_smith`, `_info`, `_stats`, `_list`, `_buy` |
| `check.py` | `check_invasions` per `pachimud validate` | codici `invasion-duplicate`, `invasion-room-missing`, `invasion-room-zone`, `invasion-mob-missing`, `invasion-reward-duplicate`, `invasion-reward-object-missing` |
| `models.py` | `InvasionState` (`ext_invasion`) | `scalps`, `scalp_fraction`, `scalps_total`, `invasions_joined` |

## Flussi e invarianti
- `tick` (evento `second`) esce subito se `config(srv).enabled` e' falso. Il calendario del giorno e' estratto con seme dato dalla data (`plan_day`, `today`): un riavvio lo ritrova uguale. Fasi di `Event.phase`: `pending` -> `warned` (annuncio `warning_minutes` prima) -> `active` (`start`: invasori in gioco con `ext["invasion"] = (event, scalps)`) -> `done` (`finish`; `lost=True` se l'assedio riesce). Se il server era spento durante l'invasione l'evento va a `done` senza partire.
- `on_kill` (evento `kill`) accredita frazioni a `event.earned[nome]` per chi ha ucciso e il suo gruppo presente; `finish`/`award` le convertono in scalpi interi nello stato `ext_invasion` con tetto `MAX_SCALPS` e resto in `scalp_fraction`.
- Gli invasori non attaccano novizi/campioni (`spares` via `aggression_spare`).
- `zone_file` fa leggere `invasion*.yaml` dalle zone; `invalidate` (evento `zone_reload`) azzera la cache del registro.
- La config e' nel **nucleo**: `config/schema/pachimud.py::InvasionsConfig` (`enabled`, `per_day` 0-4, `warning_minutes`, `repair_cost_percent`, `eye_cost_per_level`, `eye_ticks`); restano nel nucleo anche gli obiettivi `invasion_defences`/`scalps_taken`. Non usa `extension_settings`.
- `service.py` e `smith.py` importano moduli interni del nucleo (`character.character`, `objectives`); gli import ciclici sono in funzione.

## Persistenza
`ext_invasion` (vedi tabella sopra); calendario e invasioni in corso solo in memoria.

## Test
`tests/test_extra_invasion.py`.

## Collegamenti
`/features/invasions.md`, `/modules/extras-overview.md`, `/modules/zone.md`, `docs/invasioni.md`, `docs/estensioni-opzionali.md`.

[^src]: extras/invasion/{__init__,setup,models,specs,check,schema,smith,commands,service}.py, config/schema/pachimud.py (InvasionsConfig)

- **Riforgiatura**: comando `riforgia`/`reforge <oggetto>` (`commands.py`, regole in `smith.py::reforge`): serve il mastro fabbro nella stanza, solo ARMOR/WEAPON con `proto.min_level >= 11`, una volta per oggetto (`state["reforged"]`); costo `reforge_cost_percent` (300% del valore, meno lo sconto Carisma), bonus `reforge_armor_bonus` (+2 CA) e `reforge_weapon_bonus` (+1 faccia al dado) in `InvasionsConfig`. Obiettivo `assistente_fabbro` (`oggetti_riforgiati`, target 5) in `command/actions_objects.py::_move_taken`. Test: `tests/test_reforge.py`.
