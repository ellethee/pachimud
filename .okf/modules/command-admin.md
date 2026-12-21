---
type: Module
title: "Comandi: immortali e amministrazione"
description: "Comandi degli immortali (wiz, wiz_god), amministrazione/ricarica, editor stanze redit, trigger dei mob; src/pachimud/command."
tags: [command, admin, wiz, immortals, redit]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/command/
---
# Comandi: immortali e amministrazione

**Scopo**: gli strumenti degli dei e dell'amministratore: spostarsi, creare, forzare, spiare, ricaricare codice/zone/cataloghi, modificare stanze [^src]. Meccanismo comune in [command-core](/modules/command-core.md).

## File chiave

| file (GROUP) | ruolo | simboli |
|---|---|---|
| `wiz.py` (wiz) | immortali di base | `goto at transfer force purge restore slay mload oload users disconnect stealth bamfin bamfout wizhelp invisible freeze beep`, `shutdow`/`shutdown` (conto alla rovescia, `cancel`), interceptor `frozen`; `balance.levels.low_immortal` = `max_mortal + 1` |
| `wiz_god.py` (wiz) | immortali avanzati | `advance snoop unsnoop switch string` (async) `show silence wizlock`; ogni uso lascia una riga di log (mai password/dati di login) |
| `admin.py` (admin) | amministrazione | `reloadlocale reloadcode reloadzone resetzone racewar eclipse`, `reload_commands`, `FIRST`, `KEEP` |
| `redit.py` (admin) | editor stanze in gioco | `redit` (alias `edstanza`): scrive nei `rooms*.yaml` della zona con ruamel.yaml (`zone/editor.py`) e ricarica la zona; vedi [room-editor](/features/room-editor.md) |
| `trigger_command.py` | aggancio trigger | interceptor `mob_command_triggers`: i trigger `command` dei mob in stanza vedono ogni comando; `block: true` lo consuma; vedi [triggers](/features/triggers.md) |

## Flussi e invarianti

- **Livello**: i comandi immortali hanno `min_level` nei YAML (`commands/wiz.yaml`, `admin.yaml`), applicato da `_allowed` (core). `wizhelp` elenca i comandi con `balance.levels.max_mortal < min_level <= livello`. Le azioni su altri controllano il livello relativo (`max_level(ch)` vs vittima: non si agisce su pari o superiori; certe azioni solo da `balance.levels.implementor`).
- `at` e `force` rientrano nel parser (`parse(line, max_level(ch))`); `force` e `at` non aggirano le guardie (stesso `_allowed`).
- `freeze` e' un interceptor: blocca tutto per il giocatore. `snoop`/`switch` usano `Player.snoop_by`/`Player.puppet` (il dispatcher usa `puppet or character`).
- `reloadcode`: `reload_commands()` ricarica i moduli `pachimud.command.*` tranne `KEEP`, in ordine `FIRST` (injection, args), poi `discover_commands()` + `apply_command_definitions(layers.current_roots())`. Se un modulo fallisce si ripristina il vecchio `COMMANDS`. Limite: classi con istanze vive (`Character`, `Creature`) non si ricaricano.
- `reloadlocale` -> `server.reload_locales()` (YAML rotto: restano i vecchi cataloghi); `reloadzone`/`resetzone` rifanno le zone senza riavvio.
- `eclipse`, `racewar` (flag `RACE_WAR`) e gli interruttori server (`nokill`, ecc.: `type: toggle` con `scope: server` in `admin.yaml`) sono impostazioni runtime.
- `shutdow` esiste solo per prendere le abbreviazioni `shut...`: `shutdown` va scritto per intero.

## Punti di estensione
`@command` con `min_level` nel YAML; altri toggle server in `commands/admin.yaml`; interceptor per politiche trasversali.

## Persistenza
Nessuna diretta, tranne `redit` (file YAML di zona) e `advance`/`string`/`restore` che modificano il personaggio.

## Test
`test_wiz_commands.py`, `test_wiz_god.py`, `test_redit.py`, `test_livectl.py`, `test_injection.py` (ricarica), `test_command_definitions.py`.

## Collegamenti
[command-core](/modules/command-core.md), [server](/modules/server.md), [zone](/modules/zone.md), [room-editor](/features/room-editor.md), [triggers](/features/triggers.md); `docs/gestione-server.md`.

[^src]: wiz.py, wiz_god.py, admin.py, redit.py, trigger_command.py, definitions/commands/admin.yaml, wiz.yaml.
