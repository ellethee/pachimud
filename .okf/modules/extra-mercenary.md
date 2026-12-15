---
type: Module
title: Struttura dell'estensione mercenary
description: "Codice dei mercenari (agenzia, assoldo, paga oraria, campi mob mercenary/agency); src/pachimud/extras/mercenary/."
tags: [extra, mercenary, struttura]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/mercenary
---
# Struttura dell'estensione mercenary

Funzionamento: `/features/mercenaries.md`, `docs/mercenari.md`. Qui la mappa del codice (`src/pachimud/extras/mercenary/`). Nessuna tabella: lo stato e' in `Mob.ext` e un mercenario non sopravvive al riavvio.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: importa commands/specs, `setup()` | |
| `schema.py` | campi del mob | `MercenaryProto` (`cost` > 0 monete/ora), `AgencyProto` (`pool` min 1, `slots`=3, `rotate_hours`=6, `cost_per_level`=2, `level_bonus`=2) |
| `service.py` | regole | costanti `MAX_HOURS=100`, `TAX_HOURS=2`, `MAX_ONLINE=5`, `MAX_LEVEL=70`, chiavi `HIRED`="mercenary_hired", `GENERATED`="mercenary_generated", `AGENCY_HOURS`="agency_hours"; `hire`, `hire_cost`, `dismiss`, `hour`, `rotate`, `hired_by`, `hired_state`, `available`, `agent_in_room`, `max_mercenaries`, `online_same_category`, `top_level`, `list_lines`, `own_lines` |
| `commands.py` | `hire` (`assoldo`, STANDING), `mercenaries` (`mercenari`), `dismiss` (`congedo`) | |
| `specs.py` | `@mob_special("agente_mercenari")`: sul comando `list` stampa i disponibili | `agente_mercenari` |
| `setup.py` | agganci | `mob_field("mercenary", MercenaryProto)`, `mob_field("agency", AgencyProto)`, `on_event("hour", hour)` |

## Flussi e invarianti
- Stato su `Mob.ext`: prototipo `ext["mercenary"]` (`MercenaryProto`), assoldato `ext["mercenary_hired"] = {"owner", "hours", "cost"}`, generato `ext["mercenary_generated"]`, agente `ext["agency"]` + `ext["agency_hours"]`.
- `hire` esiti (chiavi `commands.mercenary.hire.*`): `no_agency`, `too_many_players`, `no_such`, `too_many`, `no_money`, `hired`. Costo immediato `cost * (1 + TAX_HOURS)`. Il mob diventa seguace (`mob.follow`, `apply_affect(mob, "CHARM", 1_000_000, {})`, flag `sentinel`, gruppo). Limite `max_mercenaries`: `ceil(followers/2)` min 2 (1 se un solo seguace), da `skill.followers.tables`.
- `hour` (evento `hour`): ruota le agenzie (`rotate` ogni `rotate_hours`; non ruota senza giocatori online: l'ora non avanza) e fa pagare i mercenari; congedo per padrone assente, `expired` (>= 100 ore) o `no_money`.
- `rotate`: sostituisce i generati non assoldati con `slots` nuovi da `pool` casuale, livello `min(70, top + level_bonus)` (`top_level` = media livelli del piu' forte online, `character.category.average_level`), costo `level * cost_per_level`; toglie flag `AGGRESSIVE`/`SENTINEL` e aggiunge `sentinel`.
- `dismiss` usa `mob.extract.extract_mob`.

## Test
`tests/test_extra_mercenary.py` (elenco, costo di assoldo, limiti, singolo seguace, paga oraria e 100 ore, soldi/padrone assente, congedo, spenta, validate del campo, rotazione, agenzia).

## Collegamenti
`/features/mercenaries.md`, `/modules/extra-bounty.md` (un mercenario che uccide un protetto fa ricadere la taglia sul padrone), `/modules/mob.md`; `docs/mercenari.md`.

[^src]: letti tutti i `.py` di `extras/mercenary/`.
