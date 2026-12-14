---
type: Feature
title: Trigger (scripting in YAML)
description: "Motore dei trigger di mob, oggetti e stanze: condizioni, comandi MP, variabili persistenti dei giocatori, programmi richiamati e mpdelay"
tags: [trigger,scripting,mp]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T22:00:00Z"
sources:
  - id: src
    resource: /docs/trigger.md
---

# Trigger

`trigger/engine.py` sceglie i trigger che scattano e fa eseguire le azioni (limiti anti-loop in `triggers:` del `pachimud.yaml`); `functions.py` ha le
funzioni di verifica degli `if` (conteggi, tipi, mondo, gruppo, quest); `mpcommands.py` i comandi MP con la sintassi condivisa da `pachimud validate`;
`registry.py` le condizioni e azioni scritte da un'estensione (`trigger_condition`, `trigger_action`).[^src]

- **Variabili persistenti dei giocatori**: colonna JSON `trigger_vars` di `PlayerCharacter`; `mpsetvar`/`mpaddvar`/`mpunsetvar` e condizione `pvar`. Mob, oggetti e stanze
  tengono le loro in memoria (`mpset`, `var`).
- **Programmi richiamati**: `id:` sul trigger e file `program*.yaml` di zona (`trigger/programs.py`, cache in `srv.trigger_programs`, invalidata dalla ricarica
  della zona); `mpcall <id>` con profondita' `max_call_depth`.
- **`mpdelay`**: coda in memoria (`engine._delayed`), eseguita a ogni giro dei mob (`behavior.alive_steps` -> `engine.run_delayed`).
- **Altri comandi MP**: `mplog`, `mpmovecorpse`, `mpobtadvance` (contatori degli obiettivi), `mpbreath` (soffi di `fight/breath.py`), `mphelpclan` (stesso `clan_id`).
- Le condizioni `clan`, `clanlevel`, `milclanlevel` stanno nell'estensione `clan` (`extras/clan/triggers.py`); `favor` e `maze` aggiungono le loro.
- `lastcmd` legge `Creature.last_cmd`, scritto da `engine.command` dopo ogni comando.

[^src]: docs/trigger.md
