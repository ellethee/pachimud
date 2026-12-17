---
type: Module
title: Struttura dell'estensione favor
description: "Codice dell'estensione favor (divinita', favore, altare, trigger); src/pachimud/extras/favor/."
tags: [extra, favor, struttura]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/favor
---
# Struttura dell'estensione favor

Funzionamento e regole d'uso: `/features/favor.md` e `docs/favori.md`. Qui solo la mappa del codice (`src/pachimud/extras/favor/`). Attivazione: `extensions: [pachimud.extras.favor]`.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: importa commands/triggers, `character_state("favor", FavorState)`, `model_module`, `setup()` | `register` |
| `schema.py` | formato `deities*.yaml` (Pydantic, `extra="forbid"`) | `Gift` (`favor`!=0, `affect` SCREAMING_SNAKE, `duration`=24, `mods`), `Deity` (`id` minuscolo `\w+`, `alignment` good/neutral/evil, `enemies`, `allies`, `liked`, `gifts`, `min_alignment`, `max_alignment`, `drift`=5), `DeityFile` |
| `service.py` | regole | `deities` (catalogo in `zone_manager.rooms.ext["favor"]`), `deity_of`, `favor_of`, `change`, `allowed`, `choose`, `offer_value`, `wait_left`, `gifts_for`, `invoke`, `kill_delta`, `on_kill`, `hour`; costanti `LIMIT=1000`, `OFFER_WAIT=600`, `OFFER_MAX=20`, `KILL_ENEMY=2`, `KILL_ALLY=-5`, `ALIGN_BAND=350` |
| `commands.py` | `devote` (`devoto`), `tribute` (`tributo`,`sacrifica`), `invoke` (`invoca`,`prega`) | `_at_altar` (spec di stanza `altare`), `_deity` |
| `definitions/tables/specs.yaml` | la spec di stanza `altare`, solo marcatore (`implemented: true`, niente Python) | `altare` |
| `triggers.py` | `@trigger_condition("isfavorpc")` (confronto con `trigger.engine.compare`), `@trigger_condition("isfavorprofile")`, `@trigger_action("mpfavor")` | |
| `check.py` | controlli `validate` | `check_deities`; codici `deity-duplicate`, `deity-mob-missing`, `deity-type-unknown`, `deity-gift-duplicate`; `object_types()` |
| `setup.py` | agganci | `@zone_loader load_zone_deities` (legge `deities*.yaml` con `rglob`), `zone_file("deities", DeityFile, check_deities)`, `on_event("kill", on_kill)`, `on_event("hour", hour)` |
| `models.py` | persistenza | `FavorState` |

## Flussi e invarianti
- Catalogo divinita' in memoria, ricostruito a ogni caricamento zona; non e' nel DB.
- `on_kill`: `fight.responsible.responsible(killer)`; conta solo se la vittima e' un mob (`is_mob`) e il responsabile ha una divinita'. `kill_delta`: alleato (vnum in `allies` o stessa fascia di allineamento) -> -5; nemico (`enemies` o fascia opposta) -> +2; fasce a +-350. Poi sposta l'allineamento del giocatore di `side * drift` (solo divinita' non neutral).
- `change` senza divinita' non fa nulla e ritorna 0; favore clampato a +-1000. `hour` riporta di 1 verso 0 il favore dei collegati (`srv.pcs`).
- `gifts_for`: dono con `favor>0` se `favor >= soglia`; maledizione con `favor<0` se `favor <= soglia`. `invoke` applica con `api.apply_affect(ch, affect, duration, mods)`.
- `devote` scelta solo all'altare e con `allowed` (allineamento); `choose` azzera il favore. `tribute` rimuove l'oggetto dall'inventario, imposta `offered_at = time.time()`.
- `pray`/`offer`/`sacrifice` sono di altri sistemi (per questo `tribute`, `invoke`).

## Persistenza
Tabella `ext_favor` (`FavorState`): `deity` String(40) default "", `favor` int, `offered_at` float (secondi). Accesso `ch.ext["favor"]`.

## Test
`tests/test_extra_favor.py` (schema, devote, limiti, offerta, invoke, uccisioni, decadimento orario, trigger, validate, vincolo di allineamento).

## Collegamenti
`/features/favor.md`, `/features/triggers.md`, `/modules/fight.md`, `/modules/trigger.md`; `docs/favori.md`, `docs/estensioni-opzionali.md`.

[^src]: letti tutti i `.py` di `extras/favor/`.
