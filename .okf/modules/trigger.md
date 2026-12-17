---
type: Module
title: Motore dei trigger (struttura del codice)
description: "Schema, motore, condizioni, comandi MP, programmi e registro di estensione dei trigger di mob, oggetti e stanze; in src/pachimud/trigger/"
tags: [trigger, scripting, mp, engine]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/trigger/engine.py
---
# Motore dei trigger (struttura del codice)

Cosa fanno i trigger, variabili persistenti, `mpcall`, `mpdelay`, comandi MP: `/features/triggers.md` e `docs/trigger.md`. Qui la mappa del codice.[^src]

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `trigger/schema.py` | modelli YAML e cataloghi di nomi | `Trigger` (id, type, argument, block, chance, actions), `IfBlock` (`if`/`then`/`else`), `Condition` (`extra="allow"`: le chiavi non di serie vanno alle condizioni di estensione), `Program`, `ProgramsFile`, `TriggerType`, `OWNER_TYPES` (tipi ammessi per mob/object/room), `TRIGGER_TYPES`, `VARIABLES`, `ROOM_VERBS`, `MP_VERBS`, `MOB_ONLY_MP`, `CONDITION_KEYS`, `MAX_IF_DEPTH=25`, `if_depth` |
| `trigger/engine.py` | esecuzione | `Ctx` (owner, actor, text, item, room, srv, victim, item2, holder, consumed, kind), `fire`, `fire_block`, `check`, `expand`, `execute`, `_run`, `_do`, `schedule`/`run_delayed` (`mpdelay`), `new_pulse`, `state_vars`/`set_var`, `say`/`listen`/`greet`/`leave`/`command`, `world_random`, `world_hour`, `zone_event`, `settings` |
| `trigger/functions.py` | verifiche degli `if` | `world_checks` (mondo: `mobexists`, `ovnumhere`, `pcinroom`, `isweather`, ...), `who_checks` (creatura: `ovnuminv`, `ismounted`, `hasquest`, `quest`, `pvar`, `lastcmd`, `stat`...), catalogo `WHO_KEYS`, `COUNT_KEYS` |
| `trigger/mpcommands.py` | comandi MP veri | `parse(name, args)` (sintassi condivisa con `pachimud validate`), `run(name, args, ctx, cap)`, `USAGE`, tabelle `_PARSERS` e `_HANDLERS`, `normalize` (`GRUPPO <chi>` -> `group:<chi>`) |
| `trigger/programs.py` | programmi di zona `program*.yaml` | `load_programs`, `get_programs` (cache `srv.trigger_programs`), `invalidate` |
| `trigger/registry.py` | condizioni/azioni di estensione | `CONDITIONS`, `ACTIONS`, `@trigger_condition(name)`, `@trigger_action(name)`, `unregister_*`, `check_extra` |
| `trigger/__init__.py` | riesporta lo schema (`OWNER_TYPES`, `TRIGGER_TYPES`, `VARIABLES`, `IfBlock`, `Trigger`) | |

## Flussi e invarianti
- **Chi possiede**: mob (`Mob.triggers`, copiati dal prototipo), stanza (`Room.triggers`), oggetto (`proto.scripts`, campo YAML `scripts`, non `triggers`). `triggers_of(owner)` li cerca in quest'ordine. Un tipo valido per un possessore e' in `OWNER_TYPES`.
- **`fire(owner, type_, actor, text, item, room, ...)`**: esce subito se non ci sono trigger di quel tipo, se `triggers.enabled` e' falso o se `_depth >= max_depth` (anti-loop). Per ogni trigger: `matches(argument)`, `chance`, `hitprcnt` una volta per combattimento (`Mob.fired_triggers`); `_run(actions)`. Per `bribe`, `fight`, `hitprcnt`, `init`, `reset` (`_FIRST_ONLY`) scatta solo il primo. Ritorna se ne e' scattato uno. `consumed` raccoglie i `block` (annulla il comando in corso).
- **Azioni**: ogni riga e' espansa (`expand`: variabili `$n $i $t $o...`, `${nome}` = variabile di stato) poi `execute`: nell'ordine `ROOM_VERBS` (echo) -> azione di estensione (`registry.ACTIONS`) -> comando MP (`mpcommands.run`; i `MOB_ONLY_MP` solo se possessore e' un mob) -> comando normale del mob (`command.registry.execute_command`) -> altrimenti warning. `mpdelay` e `mpechoat/around` hanno gestione speciale in `_do`. Un errore in un'azione e' loggato e non ferma il resto; `mppurge self` fa ritornare falso.
- **Limiti** (`TriggersConfig`, sezione `triggers:` del config): `enabled`, `max_depth=3`, `max_actions_per_pulse=30` (budget per possessore e tipo, azzerato da `new_pulse` ad ogni giro dei mob), `max_spawned=20`, `max_give_exp`, `max_give_money`, `max_call_depth=5`, `max_delay_seconds=60`, `max_delayed=10`.
- **Condizioni**: `check(cond, ctx)` = `_basic_checks` + `functions.world_checks` + test su "chi" (`who: n` = attore, `i` = possessore, `any` = il primo giocatore visibile per cui regge, `engine._anyone`: in `_run` diventa l'attore del `then`) + `functions.who_checks` + (dentro `_basic_checks`/estensioni) `registry.check_extra` per le chiavi non di serie. Una chiave sconosciuta e' falsa a runtime (`validate` la segnala). `CONDITION_KEYS` in `schema.py` deve restare allineato a cio' che `engine/functions` leggono.
- **Chi scatta**: `engine.say/listen/greet/leave/command/act` sono chiamate dai comandi e dal movimento (`command/*`, `character/creature.py` per entrata/uscita, `fight/combat.py` per `fight`/`hitprcnt`/`death`, `mob/behavior.py::_live` per `random`); `engine.world_random` e `run_delayed` a ogni giro dei mob (`behavior.alive_steps`); `engine.world_hour` da `Ticker.mud_hour`; `engine.zone_event(srv, zone, "init"|"reset")` da `ZoneManager.reset_zone`.
- **Stato**: variabili di mob/oggetti/stanze in memoria (`trigger_vars`, limiti `MAX_VARS=50`, `MAX_VALUE=200`); variabili dei giocatori nella colonna JSON `trigger_vars` di `PlayerCharacter` (`mpsetvar/mpaddvar/mpunsetvar`, condizione `pvar`, mappate su `mpset/mpadd/mpunset` da `PVAR_BASE`). Coda `mpdelay` (`engine._delayed`) solo in memoria.
- **Programmi**: `mpcall <id>` cerca prima nei trigger con `id:` dello stesso possessore, poi in `get_programs`; profondita' `max_call_depth`. `ZoneManager.reload_zone` chiama `programs.invalidate` e `refresh_triggers`.
- **Dipendenze**: `mpcommands.py` importa `quest.state`, `fight.combat`, `fight.immunity`, `command.wiz`: attenzione ai cicli di import (molti import in funzione).

- **Trigger delle spec**: un mob con `spec:` riceve in coda i `triggers:` della voce in `tables/specs.yaml` (`spec.catalog.mob_triggers`, anche in `refresh_triggers`); `mpmessage` manda chiavi dei cataloghi delle lingue.

## Punti di estensione
`@trigger_condition` / `@trigger_action` (nomi minuscoli, non coincidenti con quelli di serie: `ValueError`), usati da `extras/clan/triggers.py`, `extras/favor/triggers.py`, `extras/maze/actions.py`; programmi `program*.yaml`; `Condition` accetta chiavi extra.

## Persistenza
`characters.trigger_vars` (JSON). Il resto e' in memoria.

## Test
`tests/test_trigger.py`, `test_trigger_extras.py`, `test_trigger_world.py`, `test_quest_trigger.py`; `content/validate.py` controlla trigger e comandi MP (`mpcommands.parse`).

## Collegamenti
`/features/triggers.md`, `/modules/mob.md`, `/modules/object.md`, `/modules/zone.md`, `/modules/quest.md`, `/modules/fight.md`, `/modules/weather.md`; `docs/trigger.md`, `docs/estendere.md`.

[^src]: trigger/schema.py, engine.py, functions.py, mpcommands.py, programs.py, registry.py, __init__.py (lettura mirata); config/schema/pachimud.py::TriggersConfig
