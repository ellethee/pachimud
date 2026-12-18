---
type: Module
title: Quest di zona e missioni (codice)
description: "Schema YAML, registro per server, stato per personaggio delle quest e missioni degli assegnatari; in src/pachimud/quest/"
tags: [quest, mission, character]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/quest/state.py
---
# Quest di zona e missioni (struttura del codice)

Regole di gioco e comandi: `/features/quests.md`, `docs/quest.md`. Qui solo dove sta il codice. Due sistemi distinti nello stesso pacchetto: le **quest di zona** (`state.py`, date da trigger `mpquest`) e le **missioni degli assegnatari** (`missions.py`, punti missione).[^src]

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `quest/schema.py` | schema `quest*.yaml` (cartella di zona) | `LoaderQuestsFile`, `LoaderQuest`, `QuestObjective` (`kill|bring|talk|deliver|visit`), `QuestRewards`, `QuestRequires`, `LoaderMissionGiver`, `MissionReward`, `GeneratedTarget`, `ID_PATTERN` |
| `quest/registry.py` | registro per server | `QuestBook` (`quests` per id, `givers` per vnum del mob, `legend_ids`), `load_book`, `get_book(srv)`, `invalidate(srv)`; cache in `srv.quest_book` |
| `quest/state.py` | stato delle quest di un personaggio | `state_of` (`NONE/ACTIVE/READY/DONE`), `start`, `start_error`, `abandon`, `advance`, `complete`, `objective_done`, `is_ready`, `on_kill`, `on_enter`, `is_target`, `is_legend`, `refresh_legend` |
| `quest/missions.py` | missioni per punti | `ask`, `expire`, `refuse`, `complete`, `buy`, `on_kill`, `spawn_generated`, `despawn_generated`, `giver_here`, `cooldown_left`, `lose_points`, `describe`, `balance.quest.max_points` (20000) |

## Flussi e invarianti
- **Registro**: `get_book` legge tutti i `quest*.yaml` di tutte le cartelle di zona alla prima richiesta (chiama `load_zones` se serve); file errato = log e salto (lo segnala `validate`); id duplicato: vale l'ultimo. `ZoneManager.reload_zone` chiama `invalidate`.
- **Stato quest** in `Character.quests` = `{"active": {id: ...}, "done": {id: ...}}` (colonna JSON `quests`; `_store` crea le chiavi). Gli obiettivi `kill` (incluso il gruppo presente) e `visit` avanzano da soli: `state.on_kill` e `state.on_enter` (importata da `character/creature.py`, chiamata da `fight/combat.py`); `bring` si verifica al completamento (`consume` toglie gli oggetti); `talk` e `deliver` li segna un trigger con `mpquest advance <chi> <quest> <obiettivo>`. `auto_complete` completa appena finiti, altrimenti serve `mpquest complete`. Premi solo la prima volta salvo `repeat_rewards`. `legend: true` conta per lo stato di Leggenda (`is_legend`/`refresh_legend`, obiettivo `legend`).
- **Trigger**: i comandi `mpquest give|complete|fail|advance` stanno in `trigger/mpcommands.py` (`_parse_quest`); la condizione `quest:` (`trigger/functions.py` usa `state_of`) legge gli stati.
- **Missioni** in `Character.missions` (colonna JSON): `points, done, done_mob, done_object, failed, refused, last_done, active` con `active = {giver, kind mob|object, target, started, deadline, killed, group, helpers, generated?}`. Tempi in secondi reali. `Ticker` chiama `missions.expire(character)` per ogni giocatore (la scadenza vale anche se non fa nulla). `on_kill` registra il bersaglio ucciso e chi c'era (divisione del premio); con `generated` il mob nasce da `spawn_generated` (marcato `mob.ext["mission_owner"]`), `despawn_generated` a fine missione.
- `is_target(viewer, mob)`: usata da `character/look.py` per il tag `[OBIETTIVO]`.
- Assegnatari: `LoaderMissionGiver.mob` e' un mob con `quest_ids`/spec; `giver_here` lo cerca nella stanza. Premi acquistabili `MissionReward` (`personal`, `runes` richiede l'estensione `runes`).

## Punti di estensione
Solo dati YAML (`quest*.yaml`), trigger `mpquest`, estensione `runes` per i premi in rune, obiettivi del catalogo `pachimud.objectives`.

## Persistenza
`characters.quests` (JSON), `characters.missions` (JSON), `quest_progress` (JSON int dict, colonna a parte in `character/models.py`).

## Test
`tests/test_quest_schema.py`, `test_quest_state.py`, `test_quest_trigger.py`, `test_quest_commands.py`.

## Collegamenti
`/features/quests.md`, `/modules/trigger.md`, `/modules/character.md`, `/modules/fight.md`, `/modules/zone.md`; `docs/quest.md`, `docs/trigger.md`.

[^src]: quest/schema.py, registry.py, state.py, missions.py (lettura mirata); command/quests.py, trigger/mpcommands.py, server/tick.py (chiamanti)
