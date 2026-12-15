---
type: Module
title: Struttura dell'estensione maze
description: "Codice dei labirinti a runtime (build, istanze, azioni trigger mpgenerate/mpdestroy/mpclean); src/pachimud/extras/maze/."
tags: [extra, maze, trigger, struttura]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-15T12:00:00Z"
sources:
  - id: src
    resource: /src/pachimud/extras/maze
---
# Struttura dell'estensione maze

Funzionamento: `/features/mazes.md`, `docs/labirinti.md`. Qui la mappa del codice (`src/pachimud/extras/maze/`). Nessuna tabella, nessun comando: solo file di zona e azioni dei trigger.

## File chiave
| file | ruolo | simboli |
|---|---|---|
| `__init__.py` | `register()`: importa `actions`, `setup()` | |
| `schema.py` | `mazes*.yaml` | `MAX_SIDE=50`, `MazePlace` (`vnum`, `count`), `LoaderMaze` (`id`, `name`, `description`, `width`/`height` 2..50, `sector_type`, `flags`, `mobs`, `objects`, `exit_vnum`, `empty_minutes`=10, `max_instances`=5), `LoaderMazeFile` (`mazes`) |
| `build.py` | geometria | `STEPS`, `carve(width, height, rng)` (labirinto perfetto), `farthest(passages, start)` |
| `service.py` | istanze | `BASE=900_000_000`, `SPAN=10_000`, `CHECK_EVERY=60`; `Instance`, `MazeState`; `state`, `of_model`, `generate`, `_populate`, `enter`, `occupied`, `destroy`, `instance_at`, `clean`, `update` |
| `actions.py` | `@trigger_action`: `mpgenerate`, `mpdestroy`, `mpclean` | |
| `setup.py` | agganci | `zone_file("mazes", LoaderMazeFile, check_maze)`, `@zone_loader load_zone_mazes`, `on_event("second", service.update)` |
| `check.py` | `validate` | `check_maze`; codici `maze-duplicate`, `maze-flag-unknown`, `maze-mob-missing`, `maze-object-missing`, `maze-exit-missing`, `maze-big` (warning, >1000 celle) |

## Flussi e invarianti
- Stato in `ZoneManager.rooms.ext["maze"]` (`MazeState`: `models` id -> (modello, zona), `instances`, `counter`, `checked`). Le istanze non sopravvivono al riavvio; i modelli si ricaricano a ogni caricamento zona.
- `generate(srv, model_id, origin)`: `None` se il modello manca o si e' al tetto `max_instances`. Vnum cella = `BASE + n*SPAN + y*100 + x`; ingresso a `(0, height-1)` con uscita SOUTH verso `origin`; cella finale = la piu' lontana (`farthest`) con un'uscita libera verso `exit_vnum` o `origin`. Stanze `Room(..., zone=zone, manager=manager)` inserite in `manager.rooms`. Mob/oggetti in celle a caso, mai l'ingresso.
- `destroy`: i giocatori tornano a `instance.back` col messaggio `maze.collapse`, i mob spariscono (`api.vanish`), le stanze sono tolte da `manager.rooms`.
- `update` (secondo): ogni 60 s; istanza vuota da `empty_minutes` -> `destroy`; con un giocatore dentro `empty_since` si azzera.
- `mpgenerate <modello> [<chi>]` porta il gruppo (`fight.combat.group_members`) presente nella stanza del trigger; `mpdestroy [<modello>]` e `mpclean` (solo istanze senza giocatori); le ultime due ritornano `_alive(ctx)` (falso se il mob del trigger e' sparito con l'istanza).
- `instance_at(vnum)` risale all'istanza da `(vnum - BASE) // SPAN`.

## Test
`tests/test_extra_maze.py` (griglia perfetta, schema, generazione/uscita, tetto, popolamento, distruzione, pulizia, crollo, azioni trigger, validate).

## Collegamenti
`/features/mazes.md`, `/features/triggers.md`, `/modules/trigger.md`, `/modules/zone.md`; `docs/labirinti.md`.

[^src]: letti tutti i `.py` di `extras/maze/`.
