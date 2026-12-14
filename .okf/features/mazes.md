---
type: Feature
title: Labirinti a runtime
description: "Estensione maze: griglie di stanze generate da un modello mazes*.yaml, create e distrutte dai trigger"
tags: [maze,trigger,estensione]
status: stable
generated:
  by: claude-code/sonnet-5.5
  at: "2026-12-14T21:00:00Z"
sources:
  - id: src
    resource: /docs/labirinti.md
---

# Labirinti a runtime

Estensione `pachimud.extras.maze`: `build.py` scava un labirinto perfetto, `service.py` crea le stanze (vnum da 900.000.000, nella zona del modello) e le distrugge, `actions.py` registra `mpgenerate`, `mpdestroy`, `mpclean` come `trigger_action`.[^src]

- Modelli in `mazes*.yaml` (`zone_file`): dimensioni, aspetto, mob/oggetti, `exit_vnum`, `empty_minutes`, `max_instances`.
- Istanze in `ZoneManager.rooms.ext["maze"]`; l'evento `second` distrugge quelle vuote da `empty_minutes`.
- Niente persistenza: un riavvio cancella le istanze.

[^src]: docs/labirinti.md
